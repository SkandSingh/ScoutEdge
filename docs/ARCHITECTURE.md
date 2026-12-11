# ScoutEdge — Architecture & Diagrams

This document captures how ScoutEdge is put together: the system components,
the end-to-end ranking pipeline, the database schema, and the frontend
component tree.

## 1. System architecture

```mermaid
flowchart LR
    subgraph Client
        Browser["Browser"]
    end

    subgraph Frontend["Frontend — Next.js (localhost:3000)"]
        Home["/ (upload form)"]
        RolePage["/roles/[roleId] (ranking view)"]
    end

    subgraph Backend["Backend — FastAPI (localhost:8001)"]
        Candidates["candidates router\n/roles/upload"]
        Enrichment["enrichment router\n/roles/{id}/enrich/*"]
        Scoring["scoring router\n/roles/{id}/score"]
        Pipeline["pipeline router\n/roles/{id}/process + /progress"]
        Worker["bounded candidate processor\nasync jobs + semaphores"]
        Ranking["ranking router\n/roles/{id}/ranking"]
    end

    DB[("Neon Postgres\nroles / candidates / links\nenrichments / assessments")]

    subgraph External["External services"]
        GitHub["GitHub API"]
        Codeforces["Codeforces API"]
        Codewars["Codewars API"]
        LeetCode["LeetCode GraphQL\n(unofficial)"]
        Gemini["Gemini API"]
        Groq["Groq API (fallback)"]
    end

    Browser --> Home
    Browser --> RolePage
    Home -- "POST /roles/upload\nPOST /roles/{id}/process" --> Backend
    RolePage -- "poll GET /roles/{id}/ranking\nGET /roles/{id}/candidates/{id}/detail" --> Backend

    Candidates --> DB
    Enrichment --> DB
    Scoring --> DB
    Pipeline --> Worker
    Worker --> Enrichment
    Worker --> Scoring
    Ranking --> DB

    Enrichment --> GitHub
    Enrichment --> Codeforces
    Enrichment --> Codewars
    Enrichment --> LeetCode
    Scoring --> Gemini
    Scoring -. "on Gemini failure" .-> Groq
```

## 2. Resume ranking pipeline (sequence)

This is what happens when a user submits the upload form. Every valid resume
is queued as an independent job, so one slow profile or LLM call does not block
the rest of the batch. The frontend polls durable candidate state — see
[`page.tsx`](../frontend/app/page.tsx) and
[`RoleDashboard.tsx`](../frontend/app/roles/%5BroleId%5D/RoleDashboard.tsx).

```mermaid
sequenceDiagram
    participant U as User
    participant F as Frontend
    participant B as Backend
    participant DB as Postgres
    participant W as Bounded candidate workers
    participant Ext as External APIs (GitHub/Codeforces/Codewars/LeetCode)
    participant LLM as Gemini / Groq

    U->>F: Fill role title + requirements, choose PDFs
    F->>B: POST /roles/upload (multipart PDFs)
    B->>B: extract_text_and_links() per PDF, concurrently bounded (PyMuPDF)
    B->>B: classify_link() per URL (github/codeforces/codewars/...)
    B->>DB: INSERT Role, Candidate(s), Link(s)
    B-->>F: role_id, queued candidates[]
    F->>B: POST /roles/{id}/process
    B->>DB: mark valid candidates queued
    B-->>F: 202 Accepted
    F->>F: route to live ranking view

    par independent candidate jobs (bounded)
        B->>W: start candidate job
        W->>DB: mark enriching
        par profile enrichment (bounded)
            W->>Ext: fetch profile and repository evidence
            Ext-->>W: profile data (or not_found/error)
        end
        W->>DB: upsert current enrichment evidence
        W->>DB: mark scoring
        W->>LLM: score_candidate(role, requirements, resume, enrichments)
        alt Gemini succeeds
            LLM-->>W: overall_score, requirement_scores,\nevidence_flags, hire_recommendation
        else Gemini exhausted / capacity error
            W->>LLM: retry via Groq
            LLM-->>W: same shape, best-effort
        end
        W->>DB: upsert Assessment and mark completed/error
    end

    loop while candidates are active
        F->>B: GET /roles/{id}/ranking
        B->>DB: SELECT candidates and state
        B-->>F: ranked candidates + progress
        F->>U: render live candidate statuses
    end
```

## 3. Database schema (entity relationship)

```mermaid
erDiagram
    ROLE ||--o{ CANDIDATE : has
    CANDIDATE ||--o{ LINK : has
    CANDIDATE ||--o{ ENRICHMENT : has
    CANDIDATE ||--o| ASSESSMENT : has

    ROLE {
        int id PK
        string title
        text requirements
        datetime created_at
    }
    CANDIDATE {
        int id PK
        int role_id FK
        string filename
        text raw_text
        string processing_status
        string processing_stage
        text processing_error
        datetime processing_started_at
        datetime processing_completed_at
        datetime created_at
    }
    LINK {
        int id PK
        int candidate_id FK
        string url
        string platform "unique with candidate_id"
    }
    ENRICHMENT {
        int id PK
        int candidate_id FK
        string platform
        string status
        jsonb data
        datetime fetched_at
    }
    ASSESSMENT {
        int id PK
        int candidate_id FK "unique"
        string status
        int overall_score
        text summary
        jsonb requirement_scores
        jsonb evidence_flags
        string hire_recommendation
        text hire_reason
        text detail
        datetime created_at
    }
```

## 4. Link classification → enrichment support

Not every platform detected in a resume gets verified — `LinkedIn`,
`TopCoder`, and `HackerRank` links are classified and displayed, but only
four platforms actually get live-verified data (see
[`ARCHITECTURE.md#endpoints`](#5-backend-endpoint-map) below and the git
history — TopCoder/HackerRank enrichment was added and then deliberately
removed after their APIs proved unreliable).

```mermaid
flowchart TD
    Link["Link found in resume PDF"] --> Classify{"classify_link()\nby domain"}
    Classify -->|github.com| GH["github"]
    Classify -->|codeforces.com| CF["codeforces"]
    Classify -->|codewars.com| CW["codewars"]
    Classify -->|leetcode.com| LC["leetcode"]
    Classify -->|linkedin.com| LI["linkedin"]
    Classify -->|topcoder.com| TC["topcoder"]
    Classify -->|hackerrank.com| HR["hackerrank"]
    Classify -->|anything else| Other["portfolio_or_other"]

    GH --> Enrich["Enrichment client\nfetches live profile data"]
    CF --> Enrich
    CW --> Enrich
    LC -->|"only if\nENABLE_LEETCODE=true"| Enrich

    LI --> Display["Shown as a badge/link only"]
    TC --> Display
    HR --> Display
    Other --> Display

    Enrich --> Score["Fed into LLM scoring\nas verified ground truth"]
```

## 5. Backend endpoint map

```mermaid
flowchart LR
    subgraph candidates_router["candidates.py"]
        A1["POST /roles/upload"]
        A2["GET /roles/{id}/candidates"]
    end
    subgraph enrichment_router["enrichment.py"]
        B1["POST /roles/{id}/enrich/github"]
        B2["POST /roles/{id}/enrich/codeforces"]
        B3["POST /roles/{id}/enrich/codewars"]
        B4["POST /roles/{id}/enrich/leetcode"]
        B5["GET /roles/{id}/candidates/{cid}/enrichment"]
    end
    subgraph scoring_router["scoring.py"]
        C1["POST /roles/{id}/score"]
        C2["POST /roles/{id}/candidates/{cid}/score"]
        C3["GET /roles/{id}/candidates/{cid}/assessment"]
    end
    subgraph pipeline_router["pipeline.py"]
        D1["POST /roles/{id}/process\n(queues independent candidate jobs)"]
        D2["GET /roles/{id}/progress"]
    end
    subgraph ranking_router["ranking.py"]
        E1["GET /roles/{id}/ranking"]
        E2["GET /roles/{id}/candidates/{cid}/detail"]
    end

    D1 --> Processing["processing.py\nbounded async candidate jobs"]
    Processing --> B1
    Processing --> B2
    Processing --> B3
    Processing --> B4
    Processing --> C1
```

## 6. Frontend component tree

```mermaid
flowchart TD
    Layout["layout.tsx\n(Header + fonts + metadata)"] --> Header["Header.tsx\n(Logo + nav)"]
    Layout --> HomePage["page.tsx\n(upload form + live progress log)"]
    Layout --> RolePage["roles/[roleId]/page.tsx\n(server component, fetches ranking)"]
    RolePage --> Dashboard["RoleDashboard.tsx\n(polls candidate progress)"]
    Dashboard --> CandidateCard["CandidateCard.tsx\n(score ring, summary, recommendation,\nrequirement scores, links)"]
    HomePage -->|"router.push"| RolePage
    CandidateCard -->|"fetchCandidateDetail() on expand"| API["lib/api.ts\n(typed fetch helpers)"]
    Dashboard -->|"poll fetchRanking()"| API
    HomePage -->|"upload + startRoleProcessing()"| API
```
