"""End-to-end CLI integration tests (offline, zero network required)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from autolabmatch.cli import main


class CliIntegrationTests(unittest.TestCase):
    def test_full_local_pipeline_init_rank_draft_verify_tracker(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "workspace"

            # 1. init
            self.assertEqual(main(["init", "--dir", str(ws)]), 0)
            profile_path = ws / "student_profile.json"
            self.assertTrue(profile_path.is_file())

            # 2. Seed discovered_labs.json (simulating output of `discover`)
            labs_path = ws / "discovered_labs.json"
            labs_path.write_text(
                json.dumps(
                    {
                        "query": "robot manipulation",
                        "sources": ["openalex", "arxiv"],
                        "professors": [
                            {
                                "professor_id": "oa:A100",
                                "name": "Prof. Alan Turing",
                                "institution": "University of Cambridge",
                                "country": "UK",
                                "pi_confidence": 0.91,
                                "research_topics": ["Robot Manipulation", "Reinforcement Learning"],
                                "recent_papers": [
                                    {
                                        "title": "Sim-to-Real Grasp Transfer for Dexterous Robot Manipulation",
                                        "year": 2026,
                                        "venue": "CoRL 2026",
                                        "abstract": "We propose domain-randomized reinforcement learning in MuJoCo for robot manipulation.",
                                        "pdf_url": "https://arxiv.org/pdf/2602.11111.pdf",
                                        "sources": ["openalex", "arxiv"],
                                    }
                                ],
                                "sources": ["openalex", "arxiv"],
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            ranked_path = ws / "ranked_labs.json"
            tracker_path = ws / "outreach_tracker.json"
            drafts_dir = ws / "drafts"

            # 3. rank
            rc = main(
                [
                    "rank",
                    "--labs",
                    str(labs_path),
                    "--profile",
                    str(profile_path),
                    "--out",
                    str(ranked_path),
                    "--tracker",
                    str(tracker_path),
                ]
            )
            self.assertEqual(rc, 0)
            self.assertTrue(ranked_path.is_file())
            self.assertTrue(tracker_path.with_suffix(".xlsx").is_file())

            # 4. draft (offline grounded template)
            rc = main(
                [
                    "draft",
                    "--ranked",
                    str(ranked_path),
                    "--profile",
                    str(profile_path),
                    "--provider",
                    "offline",
                    "--out-dir",
                    str(drafts_dir),
                    "--tracker",
                    str(tracker_path),
                ]
            )
            self.assertEqual(rc, 0)
            md_files = list(drafts_dir.glob("*.md"))
            eml_files = list(drafts_dir.glob("*.eml"))
            self.assertEqual(len(md_files), 1)
            self.assertEqual(len(eml_files), 1)

            # 5. verify
            rc = main(
                [
                    "verify",
                    "--draft",
                    str(md_files[0]),
                    "--ranked",
                    str(ranked_path),
                    "--professor-id",
                    "oa:A100",
                ]
            )
            self.assertEqual(rc, 0)

            # 6. tracker status update + doctor
            rc = main(
                [
                    "tracker",
                    "--file",
                    str(tracker_path),
                    "--mark",
                    "oa:A100",
                    "sent",
                    "--email",
                    "aturing@example.ac.uk",
                ]
            )
            self.assertEqual(rc, 0)
            self.assertEqual(main(["doctor"]), 0)


if __name__ == "__main__":
    unittest.main()
