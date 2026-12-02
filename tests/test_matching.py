"""Tests for student profile loading and explainable lab fit scoring."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from autolabmatch.matching.profile import load_student_profile
from autolabmatch.matching.scorer import rank_professors
from autolabmatch.models import Paper, Professor, StudentProfile


class MatchingTests(unittest.TestCase):
    def test_load_student_profile_with_cv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            profile_path = tmp_dir / "profile.json"
            cv_path = tmp_dir / "cv.md"
            profile_path.write_text(
                json.dumps(
                    {
                        "name": "Samira Patel",
                        "research_interests": ["robot manipulation", "sim-to-real transfer"],
                        "skills": ["PyTorch", "MuJoCo"],
                    }
                ),
                encoding="utf-8",
            )
            cv_path.write_text("# Samira Patel\nBuilt MuJoCo sim-to-real tactile grasping.", encoding="utf-8")

            profile = load_student_profile(profile_path, cv_path=cv_path)
            self.assertEqual(profile.name, "Samira Patel")
            self.assertIn("tactile grasping", profile.raw_cv_text)

    def test_rank_professors_prefers_relevant_recent_target_lab(self) -> None:
        profile = StudentProfile(
            name="Alex Rivera",
            research_interests=["robot manipulation", "sim-to-real transfer", "tactile sensing"],
            skills=["PyTorch", "MuJoCo"],
            target_institutions=["Stanford University"],
            target_countries=["US"],
        )

        strong_prof = Professor(
            professor_id="oa:A1",
            name="Prof. Strong Fit",
            institution="Stanford University",
            country="US",
            research_topics=["Robot Manipulation", "Sim-to-Real Transfer"],
            pi_confidence=0.9,
            recent_papers=[
                Paper(
                    title="Tactile Sim-to-Real Transfer for Dexterous Robot Manipulation",
                    year=2026,
                    abstract="We train a PyTorch policy in MuJoCo for tactile sensing and robot manipulation.",
                    pdf_url="https://arxiv.org/pdf/2601.00001.pdf",
                )
            ],
        )
        weak_prof = Professor(
            professor_id="oa:A2",
            name="Prof. Unrelated",
            institution="Other University",
            country="DE",
            research_topics=["Medieval History"],
            pi_confidence=0.5,
            recent_papers=[
                Paper(
                    title="Economic Trade Routes in 14th Century Europe",
                    year=2021,
                    abstract="Archival ledger analysis of grain shipping.",
                )
            ],
        )

        ranked = rank_professors([weak_prof, strong_prof], profile, reference_year=2026)
        self.assertEqual(ranked[0].professor.name, "Prof. Strong Fit")
        self.assertGreater(ranked[0].score.total_score, ranked[1].score.total_score + 30.0)
        self.assertIn("robot manipulation", ranked[0].score.matched_terms)
        self.assertTrue(ranked[0].score.reasons)
        self.assertEqual(len(ranked[0].anchor_papers), 1)


if __name__ == "__main__":
    unittest.main()
