"""arXiv Atom API client for discovering frontier preprints and active research groups."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from autolabmatch.discovery.http import HttpClient
from autolabmatch.models import Paper, Professor

ARXIV_API_URL = "https://export.arxiv.org/api/query"
ATOM_NS = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}


def _clean_ws(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _extract_arxiv_id(raw_id: str) -> str:
    if "/abs/" in raw_id:
        tail = raw_id.split("/abs/", 1)[1]
    else:
        tail = raw_id
    return re.sub(r"v\d+$", "", tail).strip()


def parse_arxiv_atom(xml_text: str, *, since_year: int = 2024) -> list[Paper]:
    """Parse an arXiv Atom XML response into Paper objects."""
    root = ET.fromstring(xml_text)
    papers: list[Paper] = []

    for entry in root.findall("atom:entry", ATOM_NS):
        title = _clean_ws(entry.findtext("atom:title", default="", namespaces=ATOM_NS))
        if not title:
            continue
        published = _clean_ws(entry.findtext("atom:published", default="", namespaces=ATOM_NS))
        year = int(published[:4]) if len(published) >= 4 and published[:4].isdigit() else None
        if year is not None and year < since_year:
            continue

        abstract = _clean_ws(entry.findtext("atom:summary", default="", namespaces=ATOM_NS))
        raw_id = _clean_ws(entry.findtext("atom:id", default="", namespaces=ATOM_NS))
        arxiv_id = _extract_arxiv_id(raw_id)

        authors = [
            _clean_ws(a.findtext("atom:name", default="", namespaces=ATOM_NS))
            for a in entry.findall("atom:author", ATOM_NS)
        ]
        authors = [a for a in authors if a]

        categories = [
            str(cat.attrib.get("term", "")).strip()
            for cat in entry.findall("atom:category", ATOM_NS)
            if cat.attrib.get("term")
        ]

        doi = _clean_ws(entry.findtext("arxiv:doi", default="", namespaces=ATOM_NS))
        journal_ref = _clean_ws(entry.findtext("arxiv:journal_ref", default="", namespaces=ATOM_NS))

        pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf" if arxiv_id else ""
        for link in entry.findall("atom:link", ATOM_NS):
            if link.attrib.get("title") == "pdf" and link.attrib.get("href"):
                pdf_url = link.attrib["href"]
                break

        papers.append(
            Paper(
                title=title,
                year=year,
                abstract=abstract,
                venue=journal_ref or (f"arXiv ({categories[0]})" if categories else "arXiv"),
                doi=doi,
                arxiv_id=arxiv_id,
                url=raw_id or (f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else ""),
                pdf_url=pdf_url,
                authors=authors,
                concepts=categories[:5],
                sources=["arxiv"],
                published_date=published[:10],
            )
        )

    return papers


class ArxivClient:
    """Client for arXiv's open Atom search API."""

    def __init__(self, http: HttpClient) -> None:
        self.http = http

    def search_professors(
        self,
        query: str,
        *,
        since_year: int = 2024,
        max_works: int = 25,
        max_professors: int = 15,
    ) -> list[Professor]:
        """Query arXiv preprints and group them by likely senior/last author."""
        # Build clean all-field search query
        clean_query = query.strip()
        search_expr = f"all:{clean_query}" if ":" not in clean_query else clean_query
        xml_text = self.http.get_text(
            ARXIV_API_URL,
            params={
                "search_query": search_expr,
                "start": 0,
                "max_results": min(max(max_works, 1), 50),
                "sortBy": "submittedDate",
                "sortOrder": "descending",
            },
        )
        papers = parse_arxiv_atom(xml_text, since_year=since_year)

        profs_by_name: dict[str, Professor] = {}
        for paper in papers:
            if not paper.authors:
                continue
            pi_name = paper.authors[-1]
            key = pi_name.lower()
            signal = "sole_author" if len(paper.authors) == 1 else "last_author"

            prof = profs_by_name.get(key)
            if prof is None:
                slug = re.sub(r"[^a-z0-9]+", "-", key).strip("-")
                profs_by_name[key] = Professor(
                    professor_id=f"arxiv:{slug}",
                    name=pi_name,
                    research_topics=list(paper.concepts),
                    recent_papers=[paper],
                    sources=["arxiv"],
                    pi_confidence=0.50,
                    pi_signals=[signal, "recent_preprint"],
                )
            else:
                if paper.title not in {p.title for p in prof.recent_papers}:
                    prof.recent_papers.append(paper)
                for topic in paper.concepts:
                    if topic not in prof.research_topics:
                        prof.research_topics.append(topic)

        return sorted(
            profs_by_name.values(),
            key=lambda p: len(p.recent_papers),
            reverse=True,
        )[:max_professors]
