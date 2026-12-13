# ScoutEdge — Resume Classifier

ScoutEdge ranks PDF resumes against a job description. It combines resume
content with verified public engineering signals from linked profiles, then
uses an LLM to produce a ranked shortlist with evidence-backed scores and a
hiring recommendation.

## Highlights

- Upload one or more PDF resumes for a role.
- Extract resume text and links, including embedded PDF links and written URLs.
- Classify links to GitHub, Codeforces, Codewars, LeetCode, LinkedIn, and other
  platforms.
- Enrich GitHub, Codeforces, and Codewars profiles; LeetCode is opt-in because
  it relies on an unofficial endpoint.
- Process each uploaded candidate independently with bounded concurrent PDF
  parsing, profile enrichment, and LLM scoring.
- Inspect relevant GitHub README, topic, language, and dependency evidence so
  implementation details such as RAG projects are not inferred from names.
- Score each candidate against the role requirements with Gemini and optionally
  fall back to Groq when Gemini is unavailable.
- Display an overall score, per-requirement evidence, verification flags, and a
  `Hire`, `Maybe`, or `Do Not Hire` recommendation.

## Architecture

```text
Next.js frontend (localhost:3000)
          |
          v
FastAPI API (localhost:8001) -----> Neon Postgres
          |
          +-----> GitHub / Codeforces / Codewars / optional LeetCode
          |
          +-----> Gemini, with optional Groq fallback
```

For endpoint maps, the data model, and detailed system diagrams, see
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Tech stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS |
| Backend | FastAPI, SQLAlchemy, Pydantic |
| Database | PostgreSQL (Neon compatible) |
| PDF extraction | PyMuPDF |
| Candidate scoring | Google Gemini, optional Groq fallback |
| Profile enrichment | GitHub, Codeforces, Codewars, optional LeetCode |

## Prerequisites

- Python 3.11 or later
- Node.js 20 or later
- A PostgreSQL connection string (Neon works well)
- At least one LLM key: Gemini or Groq

`GITHUB_TOKEN` is optional, but strongly recommended to avoid GitHub API rate
limits during profile enrichment.

## Local setup

### 1. Configure the backend

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Set the required values in `backend/.env`:

```dotenv
DATABASE_URL=postgresql://...
GEMINI_API_KEY=...
GITHUB_TOKEN=...
```

Optional settings:

| Variable | Purpose |
| --- | --- |
| `GEMINI_API_KEY_FALLBACK` | A second Gemini key used after a primary-key failure. |
| `GEMINI_MODEL` | Gemini model name; defaults to `gemini-flash-latest`. |
| `GROQ_API_KEY` | Fallback provider used after configured Gemini keys fail. |
| `GROQ_MODEL` | Groq model name; defaults to `openai/gpt-oss-120b`. |
| `ENABLE_LEETCODE` | Set to `true` to enable best-effort LeetCode enrichment. |
| `CANDIDATE_PROCESSING_CONCURRENCY` | Independent candidate jobs allowed at once; defaults to `3`. |
| `PDF_PARSING_CONCURRENCY` | Simultaneous PDF extraction jobs; defaults to `4`. |
| `ENRICHMENT_CONCURRENCY` | Concurrent external profile lookups; defaults to `6`. |
| `SCORING_CONCURRENCY` | Concurrent Gemini/Groq scoring calls; defaults to `2`. |
| `PROCESSING_LEASE_SECONDS` | Duration of a live worker's database claim before recovery can retry it; defaults to `120`. |
| `PROCESSING_RECOVERY_INTERVAL_SECONDS` | How often stale candidate jobs are checked; defaults to `20`. |
| `MAX_UPLOAD_BYTES` | Maximum PDF size; defaults to `10485760` (10 MB). |

### 2. Configure the frontend

```bash
cd ../frontend
npm install
cp .env.example .env.local
```

The default API URL is already configured for local development:

```dotenv
NEXT_PUBLIC_API_BASE=http://localhost:8001
```

### 3. Run the application

From the repository root:

```bash
./run.sh
```

Open [http://localhost:3000](http://localhost:3000). The FastAPI health check
is available at [http://localhost:8001/health](http://localhost:8001/health).

To run the services separately:

```bash
# Terminal 1
cd backend
.venv/bin/uvicorn app.main:app --reload --port 8001

# Terminal 2
cd frontend
npm run dev
```

## How scoring works

1. Create a role with a title and free-text requirements.
2. Upload PDF resumes.
3. Extract text and profile links from each PDF.
4. Fetch available public profile signals for supported platforms.
5. Score candidates against individual role requirements.
6. Store assessments and render candidates ranked by overall score.

Missing public profiles are not treated as a negative signal. Verification
flags are intended for evidence that contradicts or fails to support a
candidate claim, not for the absence of a profile link.

### Concurrent processing and GitHub evidence

`POST /roles/{role_id}/process` queues each valid candidate independently and
returns `202 Accepted` immediately. The ranking page polls while candidates
move through `queued`, `enriching`, `scoring`, `completed`, or `error` states.
Concurrency is bounded by the backend environment variables above so large
uploads complete faster without overwhelming GitHub or the LLM provider.
Each job holds a database lease that is refreshed while it runs, so a rolling
deploy or a second web worker does not duplicate active enrichment or scoring;
only stale jobs are recovered.

GitHub evidence is selected by technical relevance and recent owned work, not
only stars. For a bounded set of repositories, ScoutEdge reads public topics,
README material, language data, and likely dependency files. It only labels a
project as RAG-related when public evidence contains concrete signals such as
retrieval-augmented generation, embeddings, vector search, LangChain, FAISS,
or a supported vector database.

## API overview

| Endpoint | Description |
| --- | --- |
| `GET /health` | API and database health status. |
| `POST /roles/upload` | Create a role and upload PDF resumes. |
| `POST /roles/{role_id}/enrich/{platform}` | Enrich candidates for a supported platform. |
| `POST /roles/{role_id}/candidates/{candidate_id}/score` | Score one candidate. |
| `POST /roles/{role_id}/process` | Queue independent enrichment and scoring jobs; returns immediately. |
| `GET /roles/{role_id}/progress` | Poll durable per-candidate processing state. |
| `GET /roles/{role_id}/ranking` | Get candidates ranked by overall score. |
| `GET /roles/{role_id}/candidates/{candidate_id}/detail` | Get a detailed assessment and enrichment data. |

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the complete endpoint map.

## Quality checks

```bash
cd frontend
npm run lint
npm run build
```

Backend syntax can be checked with:

```bash
cd backend
.venv/bin/python -m compileall -q app
.venv/bin/python -m unittest discover -s tests -v
```

## Deployment

The recommended low-cost split deployment is Vercel for `frontend` and Render
for `backend`, with Neon for PostgreSQL:

- **Render root directory:** `backend`
- **Render build command:** `pip install -r requirements.txt`
- **Render start command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Vercel root directory:** `frontend`
- **Vercel environment variable:**
  `NEXT_PUBLIC_API_BASE=https://<your-api>.onrender.com`

Before publishing the frontend, configure the backend CORS allowlist with the
deployed Vercel origin in Render. Use a comma-separated value, without a
trailing slash:

```text
ALLOWED_ORIGINS=http://localhost:3000,https://scout-edge-gules.vercel.app
```

Never expose `DATABASE_URL`, GitHub tokens, or LLM API keys to the frontend.

## Security and privacy

Resumes contain sensitive personal data. The API includes a basic configurable
per-instance rate limiter and upload-size limit, but it is not a substitute for
user authentication or a distributed limiter when the service is scaled.
Add authentication and access controls before sharing a public deployment.
Keep all secrets in the hosting provider's encrypted environment-variable
settings; never commit `.env` files.

## License

No license has been specified for this repository.
