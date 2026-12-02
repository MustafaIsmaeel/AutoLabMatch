"""Semantic Scholar Academic Graph API client."""

from __future__ import annotations

from typing import Any

from autolabmatch.discovery.http import HttpClient
from autolabmatch.models import Paper, Professor

S2_BASE = "https://api.semanticscholar.org/graph/v1"
S2_PAPER_FIELDS = ",".join(
    [
        "title",
        "year",
        "abstract",
        "venue",
        "externalIds",
        "url",
        "openAccessPdf",
        "citationCount",
        "publicationDate",
        "fieldsOfStudy",
        "tldr",
        "authors.authorId",
        "authors.name",
        "authors.affiliations",
        "authors.hIndex",
        "authors.paperCount",
        "authors.citationCount",
        "authors.homepage",
    ]
)


class SemanticScholarClient:
    """Client for Semantic Scholar paper and author discovery."""

    def __init__(self, http: HttpClient, api_key: str = "") -> None:
        self.http = http
        self.api_key = api_key

    def _headers(self) -> dict[str, str]:
        return {"x-api-key": self.api_key} if self.api_key else {}

    def search_professors(
        self,
        query: str,
        *,
        since_year: int = 2024,
        max_works: int = 25,
        institution: str = "",
        max_professors: int = 15,
    ) -> list[Professor]:
        """Search Semantic Scholar papers and extract likely faculty PIs."""
        params: dict[str, Any] = {
            "query": query,
            "limit": min(max(max_works, 1), 50),
            "year": f"{since_year}-",
            "fields": S2_PAPER_FIELDS,
        }
        payload = self.http.get_json(
            f"{S2_BASE}/paper/search",
            params=params,
            headers=self._headers(),
        )
        items = payload.get("data") or []
        inst_filter = institution.strip().lower()
        profs_by_id: dict[str, Professor] = {}

        for item in items:
            title = str(item.get("title") or "").strip()
            if not title:
                continue
            ext = item.get("externalIds") or {}
            oa_pdf = item.get("openAccessPdf") or {}
            tldr_obj = item.get("tldr") or {}
            abstract = str(item.get("abstract") or tldr_obj.get("text") or "").strip()
            raw_authors = item.get("authors") or []
            if not raw_authors:
                continue

            paper = Paper(
                title=title,
                year=item.get("year"),
                abstract=abstract,
                venue=str(item.get("venue") or "").strip(),
                doi=str(ext.get("DOI") or "").strip(),
                arxiv_id=str(ext.get("ArXiv") or "").strip(),
                url=str(item.get("url") or "").strip(),
                pdf_url=str(oa_pdf.get("url") or "").strip(),
                citation_count=int(item.get("citationCount") or 0),
                authors=[str(a.get("name") or "").strip() for a in raw_authors if a.get("name")],
                concepts=list(item.get("fieldsOfStudy") or []),
                sources=["semantic_scholar"],
                published_date=str(item.get("publicationDate") or ""),
            )

            # Prefer last author (PI convention) plus any high h-index senior co-author
            candidates: list[tuple[dict[str, Any], list[str]]] = []
            last_author = raw_authors[-1]
            candidates.append(
                (last_author, ["sole_author" if len(raw_authors) == 1 else "last_author"])
            )

            for auth in raw_authors[:-1]:
                h_index = auth.get("hIndex") or 0
                if h_index >= 25:
                    candidates.append((auth, ["high_h_index_coauthor"]))

            for auth, signals in candidates:
                author_id = str(auth.get("authorId") or "").strip()
                author_name = str(auth.get("name") or "").strip()
                if not author_id or not author_name:
                    continue

                affiliations = auth.get("affiliations") or []
                inst_name = str(affiliations[0]).strip() if affiliations else ""
                if inst_filter and inst_filter not in inst_name.lower():
                    continue

                h_index = auth.get("hIndex")
                paper_count = auth.get("paperCount")
                citation_count = auth.get("citationCount")
                homepage = str(auth.get("homepage") or "").strip()

                pi_conf = 0.55 if "last_author" in signals or "sole_author" in signals else 0.45
                full_signals = list(signals)
                if (h_index or 0) >= 12 or (paper_count or 0) >= 25:
                    pi_conf = min(0.95, pi_conf + 0.25)
                    full_signals.append("senior_publication_record")

                prof = profs_by_id.get(author_id)
                if prof is None:
                    profs_by_id[author_id] = Professor(
                        professor_id=f"s2:{author_id}",
                        name=author_name,
                        institution=inst_name,
                        homepage=homepage,
                        semantic_scholar_id=author_id,
                        h_index=h_index,
                        works_count=paper_count,
                        citation_count=citation_count,
                        research_topics=list(paper.concepts),
                        recent_papers=[paper],
                        sources=["semantic_scholar"],
                        pi_confidence=pi_conf,
                        pi_signals=full_signals,
                    )
                else:
                    if paper.title not in {p.title for p in prof.recent_papers}:
                        prof.recent_papers.append(paper)
                    if not prof.institution and inst_name:
                        prof.institution = inst_name
                    if not prof.homepage and homepage:
                        prof.homepage = homepage
                    prof.pi_confidence = max(prof.pi_confidence, pi_conf)
                    for sig in full_signals:
                        if sig not in prof.pi_signals:
                            prof.pi_signals.append(sig)

        return sorted(
            profs_by_id.values(),
            key=lambda p: (len(p.recent_papers), p.h_index or 0, p.pi_confidence),
            reverse=True,
        )[:max_professors]
