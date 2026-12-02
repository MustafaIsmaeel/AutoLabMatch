"""Multi-source professor & paper aggregation, deduplication, and merging."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from autolabmatch.config import AppConfig
from autolabmatch.discovery.arxiv import ArxivClient
from autolabmatch.discovery.http import HttpClient
from autolabmatch.discovery.openalex import OpenAlexClient
from autolabmatch.discovery.semantic_scholar import SemanticScholarClient
from autolabmatch.models import Paper, Professor


def _norm_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _paper_keys(paper: Paper) -> list[str]:
    """Return all canonical matching keys (DOI, arXiv ID, normalized title) for a paper."""
    keys: list[str] = []
    if paper.doi:
        keys.append(f"doi:{paper.doi.lower().strip()}")
    if paper.arxiv_id:
        keys.append(f"arxiv:{paper.arxiv_id.lower().strip()}")
    norm = _norm_text(paper.title)
    if norm:
        keys.append(f"title:{norm}")
    return keys


def _merge_papers(existing: Paper, incoming: Paper) -> Paper:
    """Merge metadata from two representations of the same paper."""
    return Paper(
        title=existing.title if len(existing.title) >= len(incoming.title) else incoming.title,
        year=existing.year or incoming.year,
        abstract=existing.abstract if len(existing.abstract) >= len(incoming.abstract) else incoming.abstract,
        venue=existing.venue if (existing.venue and "arxiv" not in existing.venue.lower()) else (incoming.venue or existing.venue),
        doi=existing.doi or incoming.doi,
        arxiv_id=existing.arxiv_id or incoming.arxiv_id,
        url=existing.url or incoming.url,
        pdf_url=existing.pdf_url or incoming.pdf_url,
        citation_count=max(existing.citation_count, incoming.citation_count),
        authors=existing.authors if len(existing.authors) >= len(incoming.authors) else incoming.authors,
        concepts=list(dict.fromkeys([*existing.concepts, *incoming.concepts])),
        sources=list(dict.fromkeys([*existing.sources, *incoming.sources])),
        published_date=existing.published_date or incoming.published_date,
    )


def _merge_professor(target: Professor, incoming: Professor) -> None:
    """Merge fields and deduplicated papers from incoming into target."""
    if not target.institution and incoming.institution:
        target.institution = incoming.institution
    if not target.country and incoming.country:
        target.country = incoming.country
    if not target.department and incoming.department:
        target.department = incoming.department
    if not target.email and incoming.email:
        target.email = incoming.email
    if not target.homepage and incoming.homepage:
        target.homepage = incoming.homepage
    if not target.orcid and incoming.orcid:
        target.orcid = incoming.orcid
    if not target.openalex_id and incoming.openalex_id:
        target.openalex_id = incoming.openalex_id
    if not target.semantic_scholar_id and incoming.semantic_scholar_id:
        target.semantic_scholar_id = incoming.semantic_scholar_id

    if incoming.h_index is not None:
        target.h_index = max(target.h_index or 0, incoming.h_index)
    if incoming.works_count is not None:
        target.works_count = max(target.works_count or 0, incoming.works_count)
    if incoming.citation_count is not None:
        target.citation_count = max(target.citation_count or 0, incoming.citation_count)

    target.research_topics = list(dict.fromkeys([*target.research_topics, *incoming.research_topics]))
    target.sources = list(dict.fromkeys([*target.sources, *incoming.sources]))
    target.pi_signals = list(dict.fromkeys([*target.pi_signals, *incoming.pi_signals]))
    target.pi_confidence = min(
        0.98,
        max(target.pi_confidence, incoming.pi_confidence)
        + (0.08 if len(target.sources) > 1 else 0.0),
    )

    merged_papers: list[Paper] = []
    key_to_idx: dict[str, int] = {}

    for paper in [*target.recent_papers, *incoming.recent_papers]:
        keys = _paper_keys(paper)
        match_idx = next((key_to_idx[k] for k in keys if k in key_to_idx), None)
        if match_idx is not None:
            merged_papers[match_idx] = _merge_papers(merged_papers[match_idx], paper)
            for k in _paper_keys(merged_papers[match_idx]):
                key_to_idx[k] = match_idx
        else:
            idx = len(merged_papers)
            merged_papers.append(paper)
            for k in keys:
                key_to_idx[k] = idx

    target.recent_papers = sorted(
        merged_papers,
        key=lambda p: (p.year or 0, p.published_date, p.citation_count),
        reverse=True,
    )


def deduplicate_professors(professors: list[Professor]) -> list[Professor]:
    """Deduplicate professors across OpenAlex, Semantic Scholar, and arXiv."""
    merged: list[Professor] = []
    by_orcid: dict[str, Professor] = {}
    by_openalex: dict[str, Professor] = {}
    by_s2: dict[str, Professor] = {}
    by_name: dict[str, list[Professor]] = {}

    for prof in professors:
        existing: Professor | None = None
        if prof.orcid and prof.orcid in by_orcid:
            existing = by_orcid[prof.orcid]
        elif prof.openalex_id and prof.openalex_id in by_openalex:
            existing = by_openalex[prof.openalex_id]
        elif prof.semantic_scholar_id and prof.semantic_scholar_id in by_s2:
            existing = by_s2[prof.semantic_scholar_id]
        else:
            norm_name = _norm_text(prof.name)
            for candidate in by_name.get(norm_name, []):
                # Match if same name and compatible (or missing) institution
                if (
                    not prof.institution
                    or not candidate.institution
                    or _norm_text(prof.institution) == _norm_text(candidate.institution)
                    or _norm_text(prof.institution) in _norm_text(candidate.institution)
                    or _norm_text(candidate.institution) in _norm_text(prof.institution)
                ):
                    existing = candidate
                    break

        if existing is not None:
            _merge_professor(existing, prof)
        else:
            merged.append(prof)
            existing = prof
            by_name.setdefault(_norm_text(prof.name), []).append(existing)

        if existing.orcid:
            by_orcid[existing.orcid] = existing
        if existing.openalex_id:
            by_openalex[existing.openalex_id] = existing
        if existing.semantic_scholar_id:
            by_s2[existing.semantic_scholar_id] = existing

    return merged


@dataclass
class DiscoveryResult:
    """Output of a multi-source discovery run."""

    query: str
    sources_used: list[str]
    professors: list[Professor] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def discover_labs(
    query: str,
    *,
    config: AppConfig | None = None,
    sources: list[str] | None = None,
    since_year: int = 2024,
    limit: int = 20,
    institution: str = "",
    country: str = "",
    min_pi_confidence: float = 0.0,
    use_cache: bool = True,
    http: HttpClient | None = None,
) -> DiscoveryResult:
    """Query OpenAlex, Semantic Scholar, and arXiv, then deduplicate and rank PIs."""
    cfg = config or AppConfig.from_env()
    selected = [s.strip().lower() for s in (sources or ["openalex", "semantic_scholar", "arxiv"])]

    ua = (
        f"AutoLabMatch/0.1 (mailto:{cfg.openalex_email})"
        if cfg.openalex_email
        else "AutoLabMatch/0.1 (https://github.com/MustafaIsmaeel/AutoLabMatch)"
    )
    client = http or HttpClient(
        user_agent=ua,
        cache_dir=cfg.cache_dir if use_cache else None,
    )

    collected: list[Professor] = []
    warnings: list[str] = []
    succeeded_sources: list[str] = []

    if "openalex" in selected:
        try:
            oa = OpenAlexClient(client, polite_email=cfg.openalex_email)
            profs = oa.search_professors(
                query,
                since_year=since_year,
                max_works=max(limit * 2, 25),
                country_code=country,
                institution=institution,
                max_professors=limit,
            )
            collected.extend(profs)
            succeeded_sources.append("openalex")
        except Exception as exc:
            warnings.append(f"OpenAlex query failed: {exc}")

    if "semantic_scholar" in selected:
        try:
            s2 = SemanticScholarClient(client, api_key=cfg.semantic_scholar_api_key)
            profs = s2.search_professors(
                query,
                since_year=since_year,
                max_works=max(limit * 2, 25),
                institution=institution,
                max_professors=limit,
            )
            collected.extend(profs)
            succeeded_sources.append("semantic_scholar")
        except Exception as exc:
            warnings.append(f"Semantic Scholar query failed: {exc}")

    if "arxiv" in selected:
        try:
            ax = ArxivClient(client)
            profs = ax.search_professors(
                query,
                since_year=since_year,
                max_works=max(limit * 2, 25),
                max_professors=limit,
            )
            collected.extend(profs)
            succeeded_sources.append("arxiv")
        except Exception as exc:
            warnings.append(f"arXiv query failed: {exc}")

    deduped = deduplicate_professors(collected)

    inst_filter = institution.strip().lower()
    country_filter = country.strip().lower()
    filtered: list[Professor] = []
    for prof in deduped:
        if prof.pi_confidence < min_pi_confidence:
            continue
        if inst_filter and inst_filter not in prof.institution.lower():
            continue
        if country_filter and prof.country and country_filter != prof.country.lower():
            continue
        filtered.append(prof)

    filtered.sort(
        key=lambda p: (
            len(p.sources) > 1,
            p.pi_confidence,
            len(p.recent_papers),
            p.h_index or 0,
        ),
        reverse=True,
    )

    return DiscoveryResult(
        query=query,
        sources_used=succeeded_sources,
        professors=filtered[:limit],
        warnings=warnings,
    )
