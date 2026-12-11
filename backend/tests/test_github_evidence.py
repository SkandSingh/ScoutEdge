import unittest

from app.enrichment.github_client import (
    _candidate_repositories,
    _extract_evidence_snippets,
    _is_rag_project,
    _resume_project_names,
    _signal_names,
)


class GitHubEvidenceTests(unittest.TestCase):
    def test_rag_terms_are_detected_from_concrete_implementation_evidence(self):
        signals = _signal_names(
            "A retrieval-augmented generation assistant using LangChain and a Qdrant vector database."
        )

        self.assertIn("retrieval-augmented generation", signals)
        self.assertIn("LangChain", signals)
        self.assertIn("Qdrant", signals)

    def test_negated_term_is_not_treated_as_rag_evidence(self):
        self.assertEqual(_signal_names("This implementation is not using embeddings or LangChain."), [])

    def test_a_lone_embeddings_mention_is_not_enough_to_label_a_rag_project(self):
        self.assertFalse(_is_rag_project(["embeddings"]))
        self.assertTrue(_is_rag_project(["LangChain", "embeddings"]))

    def test_rag_project_is_ranked_ahead_of_unrelated_high_star_project(self):
        repositories = [
            {
                "name": "popular-template",
                "description": "A generic starter template",
                "topics": ["template"],
                "stargazers_count": 1_000,
                "pushed_at": "2026-01-01T00:00:00Z",
                "fork": False,
                "archived": False,
            },
            {
                "name": "ContextHub",
                "description": "RAG document search with embeddings and semantic retrieval",
                "topics": ["rag", "vector-search"],
                "stargazers_count": 0,
                "pushed_at": "2025-01-01T00:00:00Z",
                "fork": False,
                "archived": False,
            },
        ]

        selected = _candidate_repositories(repositories)

        self.assertEqual(selected[0]["name"], "ContextHub")

    def test_evidence_snippets_only_return_lines_with_concrete_signals(self):
        snippets = _extract_evidence_snippets(
            "# ContextHub\nA personal project.\nUses LangChain with a vector database for semantic search."
        )

        self.assertEqual(snippets, ["Uses LangChain with a vector database for semantic search."])

    def test_explicit_resume_repository_link_is_prioritized_for_inspection(self):
        mentioned = _resume_project_names(
            "Project source: https://github.com/skandsingh/ContextHub", "skandsingh"
        )
        selected = _candidate_repositories(
            [
                {
                    "name": "unrelated-project",
                    "description": "A generic demo",
                    "topics": [],
                    "stargazers_count": 100,
                    "pushed_at": "2026-01-01T00:00:00Z",
                    "fork": False,
                    "archived": False,
                },
                {
                    "name": "ContextHub",
                    "description": "Knowledge application",
                    "topics": [],
                    "stargazers_count": 0,
                    "pushed_at": "2025-01-01T00:00:00Z",
                    "fork": False,
                    "archived": False,
                },
            ],
            mentioned,
        )

        self.assertEqual(selected[0]["name"], "ContextHub")

    def test_resume_project_title_is_used_only_to_choose_repository_evidence(self):
        selected = _candidate_repositories(
            [
                {
                    "name": "unrelated-project",
                    "description": "A generic demo",
                    "topics": [],
                    "stargazers_count": 100,
                    "pushed_at": "2026-01-01T00:00:00Z",
                    "fork": False,
                    "archived": False,
                },
                {
                    "name": "ContextHub",
                    "description": "Knowledge application",
                    "topics": [],
                    "stargazers_count": 0,
                    "pushed_at": "2025-01-01T00:00:00Z",
                    "fork": False,
                    "archived": False,
                },
            ],
            resume_text="Built ContextHub to organise project documentation.",
        )

        self.assertEqual(selected[0]["name"], "ContextHub")


if __name__ == "__main__":
    unittest.main()
