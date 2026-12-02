"""OpenAlex scholarly API client for discovering PIs, affiliations, and recent papers."""

from __future__ import annotations

from typing import Any

from autolabmatch.discovery.http import HttpClient
from autolabmatch.models import Paper, Professor

OPENALEX_BASE = "https://api.openalex.org"


def reconstruct_abstract(inverted_index: dict[str, list[int]] | None) -> str:
    """Reconstruct plain-text abstract from OpenAlex's abstract_inverted_index."""
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    positions: list[tuple[int, str]] = []
    for word, idxs in inverted_index.items():
        if not isinstance(idxs, list):
            continue
        for pos in idxs:
            if isinstance(pos, int):
                positions.append((pos, word))
    if not positions:
        return ""
    positions.sort(key=lambda item: item[0])
    return " ".join(word for _, word in positions)


def _strip_openalex_prefix(value: str | None) -> str:
    if not value:
        return ""
    return value.rstrip("/").rsplit("/", 1)[-1]


def _extract_arxiv_id(work: dict[str, Any]) -> str:
    ids = work.get("ids") or {}
    doi = str(work.get("doi") or ids.get("doi") or "")
    if "arxiv." in doi.lower():
        return doi.lower().split("arxiv.", 1)[1].strip()
    primary = work.get("primary_location") or {}
    landing = str(primary.get("landing_page_url") or "")
    if "arxiv.org/abs/" in landing:
        return landing.split("arxiv.org/abs/", 1)[1].split("v")[0].strip("/")
    return ""


def _parse_work(work: dict[str, Any]) -> Paper:
    primary = work.get("primary_location") or {}
    source = primary.get("source") or {}
    oa = work.get("open_access") or {}

    authors = [
        (a.get("author") or {}).get("display_name", "").strip()
        for a in (work.get("authorships") or [])
        if (a.get("author") or {}).get("display_name")
    ]
    concepts = [
        t.get("display_name", "").strip()
        for t in (work.get("topics") or work.get("concepts") or [])[:6]
        if t.get("display_name")
    ]
    doi = str(work.get("doi") or "").replace("https://doi.org/", "").strip()
    url = (
        str(primary.get("landing_page_url") or "")
        or str(work.get("doi") or "")
        or str(work.get("id") or "")
    )
    pdf_url = str(primary.get("pdf_url") or oa.get("oa_url") or "")

    return Paper(
        title=str(work.get("display_name") or work.get("title") or "").strip(),
        year=work.get("publication_year"),
        abstract=reconstruct_abstract(work.get("abstract_inverted_index")),
        venue=str(source.get("display_name") or "").strip(),
        doi=doi,
        arxiv_id=_extract_arxiv_id(work),
        url=url,
        pdf_url=pdf_url,
        citation_count=int(work.get("cited_by_count") or 0),
        authors=authors,
        concepts=concepts,
        sources=["openalex"],
        published_date=str(work.get("publication_date") or ""),
    )


class OpenAlexClient:
    """Client for OpenAlex works and authors endpoints (free, no API key required)."""

    def __init__(self, http: HttpClient, polite_email: str = "") -> None:
        self.http = http
        self.polite_email = polite_email

    def _base_params(self) -> dict[str, str]:
        return {"mailto": self.polite_email} if self.polite_email else {}

    def search_professors(
        self,
        query: str,
        *,
        since_year: int = 2024,
        max_works: int = 25,
        country_code: str = "",
        institution: str = "",
        enrich_authors: bool = True,
        max_professors: int = 15,
    ) -> list[Professor]:
        """Discover likely PIs and their recent papers matching a research query."""
        filters = [f"from_publication_date:{since_year}-01-01"]
        if country_code:
            filters.append(f"authorships.countries:{country_code.upper()}")

        params: dict[str, Any] = {
            **self._base_params(),
            "search": query,
            "filter": ",".join(filters),
            "per-page": min(max(max_works, 1), 50),
            "sort": "relevance_score:desc",
        }
        payload = self.http.get_json(f"{OPENALEX_BASE}/works", params=params)
        works = payload.get("results") or []

        professors_by_id: dict[str, Professor] = {}
        inst_filter = institution.strip().lower()

        for work in works:
            paper = _parse_work(work)
            if not paper.title:
                continue
            authorships = work.get("authorships") or []
            if not authorships:
                continue

            # Identify likely PI(s): corresponding authors, last author, or sole author
            candidate_authorships: list[tuple[dict[str, Any], list[str]]] = []
            for idx, auth in enumerate(authorships):
                signals: list[str] = []
                position = auth.get("author_position", "")
                if auth.get("is_corresponding"):
                    signals.append("corresponding_author")
                if position == "last" or (len(authorships) > 1 and idx == len(authorships) - 1):
                    signals.append("last_author")
                if len(authorships) == 1:
                    signals.append("sole_author")
                if signals:
                    candidate_authorships.append((auth, signals))

            if not candidate_authorships:
                candidate_authorships.append((authorships[-1], ["last_author"]))

            for auth, signals in candidate_authorships:
                author_obj = auth.get("author") or {}
                author_name = str(author_obj.get("display_name") or "").strip()
                author_id = _strip_openalex_prefix(author_obj.get("id"))
                if not author_name or not author_id:
                    continue

                institutions = auth.get("institutions") or []
                inst_name = str(institutions[0].get("display_name") or "").strip() if institutions else ""
                inst_country = str(institutions[0].get("country_code") or "").strip() if institutions else ""
                if inst_filter and inst_filter not in inst_name.lower():
                    continue

                prof = professors_by_id.get(author_id)
                if prof is None:
                    orcid = str(author_obj.get("orcid") or "").replace("https://orcid.org/", "").strip()
                    prof = Professor(
                        professor_id=f"oa:{author_id}",
                        name=author_name,
                        institution=inst_name,
                        country=inst_country,
                        orcid=orcid,
                        openalex_id=author_id,
                        research_topics=list(paper.concepts),
                        recent_papers=[paper],
                        sources=["openalex"],
                        pi_confidence=0.65 if "corresponding_author" in signals else 0.55,
                        pi_signals=list(signals),
                    )
                    professors_by_id[author_id] = prof
                else:
                    if paper.title not in {p.title for p in prof.recent_papers}:
                        prof.recent_papers.append(paper)
                    for sig in signals:
                        if sig not in prof.pi_signals:
                            prof.pi_signals.append(sig)
                    for topic in paper.concepts:
                        if topic not in prof.research_topics:
                            prof.research_topics.append(topic)
                    if not prof.institution and inst_name:
                        prof.institution = inst_name
                    if not prof.country and inst_country:
                        prof.country = inst_country

        ranked_profs = sorted(
            professors_by_id.values(),
            key=lambda p: (len(p.recent_papers), p.pi_confidence),
            reverse=True,
        )[:max_professors]

        if enrich_authors:
            for prof in ranked_profs:
                self._enrich_author(prof, since_year=since_year)

        return ranked_profs

    def _enrich_author(self, prof: Professor, *, since_year: int) -> None:
        if not prof.openalex_id:
            return
        try:
            author_data = self.http.get_json(
                f"{OPENALEX_BASE}/authors/{prof.openalex_id}",
                params=self._base_params(),
            )
        except Exception:
            return

        summary = author_data.get("summary_stats") or {}
        if summary.get("h_index") is not None:
            prof.h_index = int(summary["h_index"])
        if author_data.get("works_count") is not None:
            prof.works_count = int(author_data["works_count"])
        if author_data.get("cited_by_count") is not None:
            prof.citation_count = int(author_data["cited_by_count"])

        last_insts = author_data.get("last_known_institutions") or []
        if last_insts and not prof.institution:
            prof.institution = str(last_insts[0].get("display_name") or "").strip()
            prof.country = prof.country or str(last_insts[0].get("country_code") or "").strip()

        if author_data.get("orcid") and not prof.orcid:
            prof.orcid = str(author_data["orcid"]).replace("https://orcid.org/", "").strip()

        for topic in (author_data.get("topics") or [])[:6]:
            name = str(topic.get("display_name") or "").strip()
            if name and name not in prof.research_topics:
                prof.research_topics.append(name)

        # Boost PI confidence with seniority metrics
        if (prof.h_index or 0) >= 12 or (prof.works_count or 0) >= 25:
            prof.pi_confidence = min(0.95, prof.pi_confidence + 0.25)
            if "senior_publication_record" not in prof.pi_signals:
                prof.pi_signals.append("senior_publication_record")

        # Pull up to 3 additional very recent papers for richer grounding
        try:
            works_data = self.http.get_json(
                f"{OPENALEX_BASE}/works",
                params={
                    **self._base_params(),
                    "filter": f"authorships.author.id:{prof.openalex_id},from_publication_date:{since_year}-01-01",
                    "per-page": 5,
                    "sort": "publication_date:desc",
                },
            )
            existing_titles = {p.title.lower() for p in prof.recent_papers}
            for work in works_data.get("results") or []:
                paper = _parse_work(work)
                if paper.title and paper.title.lower() not in existing_titles:
                    prof.recent_papers.append(paper)
                    existing_titles.add(paper.title.lower())
        except Exception:
            pass
