"""Tests for OpenAlex, Semantic Scholar, arXiv, and cross-source aggregation."""

from __future__ import annotations

import unittest
from typing import Any

from autolabmatch.config import AppConfig
from autolabmatch.discovery.aggregator import deduplicate_professors, discover_labs
from autolabmatch.discovery.arxiv import ArxivClient, parse_arxiv_atom
from autolabmatch.discovery.http import HttpError
from autolabmatch.discovery.openalex import OpenAlexClient, reconstruct_abstract
from autolabmatch.discovery.semantic_scholar import SemanticScholarClient


SAMPLE_ARXIV_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2601.12345v2</id>
    <published>2026-01-18T12:00:00Z</published>
    <title>Sim-to-Real Tactile Manipulation for Deformable Objects</title>
    <summary>We present a domain-randomized tactile reinforcement learning policy for cloth manipulation.</summary>
    <author><name>Jane Student</name></author>
    <author><name>Ada Lovelace</name></author>
    <category term="cs.RO"/>
    <category term="cs.LG"/>
    <link title="pdf" href="https://arxiv.org/pdf/2601.12345.pdf" rel="related" type="application/pdf"/>
  </entry>
</feed>
"""


class FakeHttpClient:
    """In-memory stub for HttpClient."""

    def __init__(self, json_map: dict[str, Any] | None = None, text_map: dict[str, str] | None = None) -> None:
        self.json_map = json_map or {}
        self.text_map = text_map or {}
        self.calls: list[str] = []

    def get_json(self, url: str, *, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None, use_cache: bool = True) -> dict[str, Any]:
        self.calls.append(url)
        for prefix, payload in self.json_map.items():
            if url.startswith(prefix):
                if isinstance(payload, Exception):
                    raise payload
                return payload
        raise HttpError(f"No mocked JSON for {url}")

    def get_text(self, url: str, *, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None, use_cache: bool = True) -> str:
        self.calls.append(url)
        for prefix, body in self.text_map.items():
            if url.startswith(prefix):
                if isinstance(body, Exception):
                    raise body
                return body
        raise HttpError(f"No mocked text for {url}")


class DiscoveryTests(unittest.TestCase):
    def test_reconstruct_abstract(self) -> None:
        inv = {"Robotic": [0], "manipulation": [1], "via": [2], "tactile": [3], "feedback.": [4]}
        self.assertEqual(reconstruct_abstract(inv), "Robotic manipulation via tactile feedback.")
        self.assertEqual(reconstruct_abstract(None), "")

    def test_parse_arxiv_atom(self) -> None:
        papers = parse_arxiv_atom(SAMPLE_ARXIV_XML, since_year=2025)
        self.assertEqual(len(papers), 1)
        p = papers[0]
        self.assertEqual(p.arxiv_id, "2601.12345")
        self.assertEqual(p.year, 2026)
        self.assertEqual(p.authors[-1], "Ada Lovelace")
        self.assertEqual(p.pdf_url, "https://arxiv.org/pdf/2601.12345.pdf")

    def test_multi_source_discovery_and_deduplication(self) -> None:
        oa_works = {
            "results": [
                {
                    "id": "https://openalex.org/W1",
                    "display_name": "Sim-to-Real Tactile Manipulation for Deformable Objects",
                    "publication_year": 2026,
                    "publication_date": "2026-01-18",
                    "doi": "https://doi.org/10.48550/arXiv.2601.12345",
                    "cited_by_count": 14,
                    "abstract_inverted_index": {"Tactile": [0], "sim-to-real": [1], "policy": [2]},
                    "primary_location": {
                        "landing_page_url": "https://arxiv.org/abs/2601.12345",
                        "pdf_url": "https://arxiv.org/pdf/2601.12345.pdf",
                        "source": {"display_name": "ICRA 2026"},
                    },
                    "topics": [{"display_name": "Robot Manipulation"}],
                    "authorships": [
                        {
                            "author_position": "first",
                            "is_corresponding": False,
                            "author": {"id": "https://openalex.org/A1", "display_name": "Jane Student"},
                            "institutions": [{"display_name": "Stanford University", "country_code": "US"}],
                        },
                        {
                            "author_position": "last",
                            "is_corresponding": True,
                            "author": {
                                "id": "https://openalex.org/A99",
                                "display_name": "Ada Lovelace",
                                "orcid": "https://orcid.org/0000-0001-2345-6789",
                            },
                            "institutions": [{"display_name": "Stanford University", "country_code": "US"}],
                        },
                    ],
                }
            ]
        }
        oa_author = {
            "id": "https://openalex.org/A99",
            "display_name": "Ada Lovelace",
            "works_count": 68,
            "cited_by_count": 4200,
            "summary_stats": {"h_index": 31},
            "last_known_institutions": [{"display_name": "Stanford University", "country_code": "US"}],
            "topics": [{"display_name": "Reinforcement Learning"}],
        }
        s2_search = {
            "data": [
                {
                    "title": "Sim-to-Real Tactile Manipulation for Deformable Objects",
                    "year": 2026,
                    "abstract": "Domain-randomized tactile policy learning on deformable objects.",
                    "venue": "ICRA",
                    "externalIds": {"ArXiv": "2601.12345", "DOI": "10.48550/arXiv.2601.12345"},
                    "url": "https://www.semanticscholar.org/paper/xyz",
                    "openAccessPdf": {"url": "https://arxiv.org/pdf/2601.12345.pdf"},
                    "citationCount": 19,
                    "publicationDate": "2026-01-18",
                    "fieldsOfStudy": ["Computer Science"],
                    "authors": [
                        {"authorId": "s1", "name": "Jane Student", "hIndex": 2, "paperCount": 3},
                        {
                            "authorId": "s99",
                            "name": "Ada Lovelace",
                            "affiliations": ["Stanford University"],
                            "hIndex": 32,
                            "paperCount": 70,
                            "homepage": "https://robotics.stanford.edu/~ada",
                        },
                    ],
                }
            ]
        }

        fake_http = FakeHttpClient(
            json_map={
                "https://api.openalex.org/authors/A99": oa_author,
                "https://api.openalex.org/works": oa_works,
                "https://api.semanticscholar.org/graph/v1/paper/search": s2_search,
            },
            text_map={"https://export.arxiv.org/api/query": SAMPLE_ARXIV_XML},
        )

        res = discover_labs(
            "sim-to-real tactile manipulation",
            config=AppConfig(openalex_email="test@example.edu"),
            since_year=2025,
            limit=10,
            http=fake_http,  # type: ignore[arg-type]
        )

        self.assertEqual(set(res.sources_used), {"openalex", "semantic_scholar", "arxiv"})
        self.assertEqual(len(res.professors), 1)
        prof = res.professors[0]
        self.assertEqual(prof.name, "Ada Lovelace")
        self.assertEqual(prof.institution, "Stanford University")
        self.assertEqual(prof.homepage, "https://robotics.stanford.edu/~ada")
        self.assertEqual(prof.orcid, "0000-0001-2345-6789")
        self.assertEqual(len(prof.recent_papers), 1)  # deduplicated across all 3 sources!
        self.assertEqual(prof.recent_papers[0].citation_count, 19)
        self.assertGreaterEqual(prof.pi_confidence, 0.9)

    def test_partial_source_failure_degrades_gracefully(self) -> None:
        fake_http = FakeHttpClient(
            json_map={
                "https://api.openalex.org/works": HttpError("Rate limited", status_code=429),
                "https://api.semanticscholar.org/graph/v1/paper/search": HttpError("Unavailable", status_code=503),
            },
            text_map={"https://export.arxiv.org/api/query": SAMPLE_ARXIV_XML},
        )
        res = discover_labs("tactile manipulation", http=fake_http)  # type: ignore[arg-type]
        self.assertEqual(res.sources_used, ["arxiv"])
        self.assertEqual(len(res.warnings), 2)
        self.assertEqual(len(res.professors), 1)

    def test_direct_clients_and_dedup(self) -> None:
        fake_http = FakeHttpClient(text_map={"https://export.arxiv.org/api/query": SAMPLE_ARXIV_XML})
        ax_profs = ArxivClient(fake_http).search_professors("tactile", since_year=2025)  # type: ignore[arg-type]
        self.assertEqual(len(ax_profs), 1)
        deduped = deduplicate_professors([ax_profs[0], ax_profs[0]])
        self.assertEqual(len(deduped), 1)


if __name__ == "__main__":
    unittest.main()
