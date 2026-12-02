"""Tests for provider-agnostic LLM adapters, draft generation, and citation verification."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from autolabmatch.config import AppConfig
from autolabmatch.drafting.generator import draft_email, save_draft_artifacts
from autolabmatch.drafting.llm import LLMClient
from autolabmatch.drafting.verifier import verify_draft
from autolabmatch.matching.scorer import score_professor
from autolabmatch.models import Paper, Professor, StudentProfile


class FakePostHttp:
    def __init__(self, response: dict[str, Any]) -> None:
        self.response = response
        self.last_url = ""
        self.last_payload: dict[str, Any] = {}
        self.last_headers: dict[str, str] = {}

    def post_json(self, url: str, *, payload: dict[str, Any], headers: dict[str, str] | None = None) -> dict[str, Any]:
        self.last_url = url
        self.last_payload = payload
        self.last_headers = headers or {}
        return self.response


class DraftingAndVerifierTests(unittest.TestCase):
    def setUp(self) -> None:
        self.paper = Paper(
            title="Zero-Shot Tactile Manipulation via Domain Randomization",
            year=2026,
            venue="ICRA 2026",
            abstract="We combine optical tactile embeddings with randomized MuJoCo physics for deformable manipulation.",
            pdf_url="https://arxiv.org/pdf/2601.55555.pdf",
        )
        self.prof = Professor(
            professor_id="oa:A77",
            name="Dr. Grace Hopper",
            institution="MIT",
            country="US",
            email="ghopper@example.edu",
            pi_confidence=0.92,
            recent_papers=[self.paper],
        )
        self.profile = StudentProfile(
            name="Alex Rivera",
            email="alex@example.edu",
            affiliation="State University",
            degree_level="Undergraduate",
            target_role="Summer Research Assistant",
            availability="Summer 2027",
            research_interests=["tactile manipulation", "sim-to-real"],
            skills=["Python", "PyTorch", "MuJoCo"],
            projects=[{"title": "Deformable Grasp PPO", "description": "82% zero-shot grasp success"}],
            links={"GitHub": "https://github.com/alex-example"},
        )
        self.match = score_professor(self.prof, self.profile, reference_year=2026)

    def test_verify_draft_catches_hallucinations_and_cliches(self) -> None:
        bad_body = (
            "Dear Prof. Hopper,\n\n"
            "I hope this email finds you well. I am deeply passionate about your cutting-edge lab. "
            'I loved your paper "Totally Invented Quantum Robotics Framework" (2023). '
            "Please hire me."
        )
        report = verify_draft("Hello", bad_body, [self.paper])
        self.assertFalse(report.passed)
        self.assertTrue(report.unverified_claims)
        self.assertIn("i hope this email finds you well", report.cliches_found)
        self.assertIn("deeply passionate", report.cliches_found)
        self.assertIn("cutting-edge", report.cliches_found)

    def test_offline_draft_and_artifacts_pass_verification(self) -> None:
        draft = draft_email(self.match, self.profile, config=AppConfig(llm_provider="offline"))
        self.assertIsNotNone(draft.verification)
        assert draft.verification is not None
        self.assertTrue(draft.verification.passed, msg=str(draft.verification.to_dict()))
        self.assertIn(self.paper.title, draft.cited_papers)

        with tempfile.TemporaryDirectory() as tmp:
            md_path, eml_path = save_draft_artifacts(draft, self.match, Path(tmp), sender_email="alex@example.edu")
            self.assertTrue(md_path.is_file())
            self.assertTrue(eml_path.is_file())
            eml_text = eml_path.read_text(encoding="utf-8")
            self.assertIn("X-Unsent: 1", eml_text)
            self.assertIn("ghopper@example.edu", eml_text)

    def test_llm_adapters_all_four_providers(self) -> None:
        llm_json = json.dumps(
            {
                "subject": "Summer 2027 Research Inquiry - Tactile Manipulation",
                "body": (
                    "Dear Prof. Hopper,\n\n"
                    "I am an undergraduate at State University interested in tactile manipulation for Summer 2027.\n\n"
                    'I read "Zero-Shot Tactile Manipulation via Domain Randomization" (2026) and noticed your optical '
                    "tactile embedding setup in MuJoCo. I built a deformable grasping PPO policy in PyTorch achieving "
                    "82% zero-shot transfer, and attached my CV and GitHub.\n\n"
                    "Are you taking a summer research assistant for 2027, or would you suggest I speak with a PhD student in your lab?\n\n"
                    "Best regards,\nAlex Rivera"
                ),
                "followup_subject": "Re: Summer 2027 Research Inquiry",
                "followup_body": "Dear Prof. Hopper,\n\nFollowing up briefly on my note last week. Thank you for your time.\n\nBest,\nAlex",
            }
        )

        provider_cases = [
            (
                AppConfig(llm_provider="gemini", gemini_api_key="k1"),
                {"candidates": [{"content": {"parts": [{"text": llm_json}]}}]},
                "generativelanguage.googleapis.com",
            ),
            (
                AppConfig(llm_provider="openai", openai_api_key="k2"),
                {"choices": [{"message": {"content": llm_json}}]},
                "api.openai.com",
            ),
            (
                AppConfig(llm_provider="anthropic", anthropic_api_key="k3"),
                {"content": [{"type": "text", "text": llm_json}]},
                "api.anthropic.com",
            ),
            (
                AppConfig(llm_provider="ollama", ollama_base_url="http://localhost:11434"),
                {"message": {"content": llm_json}},
                "localhost:11434/api/chat",
            ),
        ]

        for cfg, mock_resp, expected_url_part in provider_cases:
            http = FakePostHttp(mock_resp)
            client = LLMClient(cfg, http=http)  # type: ignore[arg-type]
            draft = draft_email(self.match, self.profile, config=cfg, llm_client=client)
            self.assertIn(expected_url_part, http.last_url)
            self.assertEqual(draft.provider, cfg.llm_provider)
            assert draft.verification is not None
            self.assertTrue(draft.verification.passed)


if __name__ == "__main__":
    unittest.main()
