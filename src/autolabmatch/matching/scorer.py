"""Explainable multi-factor Lab Fit Scorer for matching students with professors."""

from __future__ import annotations

import datetime as dt
import re
from typing import Iterable

from autolabmatch.models import LabMatch, Paper, Professor, ScoreBreakdown, StudentProfile

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have",
    "in", "into", "is", "it", "its", "of", "on", "or", "our", "that", "the", "their",
    "this", "to", "using", "via", "we", "with", "research", "study", "paper", "method",
    "methods", "approach", "system", "systems", "model", "models", "learning", "analysis",
    "based", "toward", "towards", "new", "novel", "data",
}


def _tokenize(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9][a-z0-9+-]{1,}", text.lower())
    return {t for t in tokens if len(t) > 2 and t not in STOPWORDS}


def _extract_phrases(profile: StudentProfile) -> list[str]:
    phrases: list[str] = []
    for item in [*profile.research_interests, *profile.skills]:
        cleaned = item.strip().lower()
        if cleaned and cleaned not in phrases:
            phrases.append(cleaned)
    return phrases


def _paper_text(paper: Paper) -> str:
    return " ".join([paper.title, paper.abstract, paper.venue, " ".join(paper.concepts)]).lower()


def _paper_relevance(paper: Paper, phrases: list[str], student_tokens: set[str]) -> tuple[float, list[str]]:
    text = _paper_text(paper)
    paper_tokens = _tokenize(text)
    matched: list[str] = []

    phrase_hits = 0.0
    for phrase in phrases:
        if len(phrase) >= 3 and phrase in text:
            phrase_hits += 1.0
            matched.append(phrase)

    token_overlap = student_tokens & paper_tokens
    for tok in sorted(token_overlap):
        if tok not in matched and not any(tok in p for p in matched):
            matched.append(tok)

    phrase_ratio = phrase_hits / max(len(phrases), 1)
    token_ratio = len(token_overlap) / max(min(len(student_tokens), 12), 1)
    score = min(1.0, (0.65 * phrase_ratio) + (0.35 * min(token_ratio, 1.0)))
    return score, matched


def _current_year() -> int:
    return dt.date.today().year


def score_professor(
    professor: Professor,
    profile: StudentProfile,
    *,
    reference_year: int | None = None,
) -> LabMatch:
    """Compute an explainable 0-100 LabMatch score and pick top anchor papers."""
    year_now = reference_year or _current_year()
    phrases = _extract_phrases(profile)

    profile_blob = " ".join(
        [
            " ".join(profile.research_interests),
            " ".join(profile.skills),
            profile.cv_summary,
            " ".join(
                f"{p.get('title', '')} {p.get('description', '')}"
                for p in profile.projects
            ),
            profile.raw_cv_text[:2000],
        ]
    )
    student_tokens = _tokenize(profile_blob)

    # 1. Topic & method overlap (0-55 pts)
    scored_papers: list[tuple[float, Paper, list[str]]] = []
    all_matched_terms: list[str] = []
    for paper in professor.recent_papers:
        rel, matched = _paper_relevance(paper, phrases, student_tokens)
        scored_papers.append((rel, paper, matched))
        for term in matched:
            if term not in all_matched_terms:
                all_matched_terms.append(term)

    # Also match against professor's overall research_topics
    topic_blob = " ".join(professor.research_topics).lower()
    topic_bonus = 0.0
    for phrase in phrases:
        if phrase in topic_blob:
            topic_bonus += 0.15
            if phrase not in all_matched_terms:
                all_matched_terms.append(phrase)

    scored_papers.sort(
        key=lambda item: (item[0], item[1].year or 0, item[1].citation_count),
        reverse=True,
    )
    if scored_papers:
        top_rels = [item[0] for item in scored_papers[:3]]
        avg_top_rel = sum(top_rels) / len(top_rels)
        best_rel = top_rels[0]
        raw_topic = min(1.0, 0.55 * best_rel + 0.35 * avg_top_rel + min(topic_bonus, 0.35))
    else:
        raw_topic = min(1.0, topic_bonus)
    topic_score = round(raw_topic * 55.0, 1)

    # 2. Recency score (0-20 pts)
    years = [p.year for p in professor.recent_papers if p.year]
    newest_year = max(years) if years else 0
    recent_2yr_count = sum(1 for y in years if y >= year_now - 1)
    if newest_year >= year_now:
        recency_score = 20.0
    elif newest_year == year_now - 1:
        recency_score = 16.0
    elif newest_year == year_now - 2:
        recency_score = 11.0
    elif newest_year > 0:
        recency_score = 5.0
    else:
        recency_score = 0.0

    # 3. Active lab & PI confidence score (0-12 pts)
    activity_score = round(
        min(6.0, len(professor.recent_papers) * 2.0) + (professor.pi_confidence * 6.0),
        1,
    )

    # 4. Target institution / country preference (0-8 pts)
    preference_score = 0.0
    inst_lower = professor.institution.lower()
    country_lower = professor.country.lower()
    inst_matched = False
    country_matched = False
    if profile.target_institutions:
        if any(t.lower() in inst_lower for t in profile.target_institutions if t.strip()):
            preference_score += 6.0
            inst_matched = True
    else:
        preference_score += 3.0

    if profile.target_countries:
        if any(c.lower() == country_lower for c in profile.target_countries if c.strip()):
            preference_score += 2.0
            country_matched = True
    else:
        preference_score += 2.0
    preference_score = min(8.0, preference_score)

    # 5. Open science & accessible papers bonus (0-5 pts)
    has_oa = any(bool(p.pdf_url or p.arxiv_id) for p in professor.recent_papers)
    has_abstract = any(bool(p.abstract) for p in professor.recent_papers)
    open_science_score = (3.0 if has_oa else 0.0) + (2.0 if has_abstract else 0.0)

    total = round(
        min(
            100.0,
            topic_score + recency_score + activity_score + preference_score + open_science_score,
        ),
        1,
    )

    # Human-readable reasons
    reasons: list[str] = []
    if all_matched_terms:
        top_terms = ", ".join(all_matched_terms[:5])
        reasons.append(f"Matched on: {top_terms}")
    if recent_2yr_count > 0:
        reasons.append(f"{recent_2yr_count} recent paper(s) from {year_now - 1}-{year_now}")
    elif newest_year:
        reasons.append(f"Most recent discovered paper: {newest_year}")
    if inst_matched and professor.institution:
        reasons.append(f"Target institution match: {professor.institution}")
    elif professor.institution:
        reasons.append(f"Affiliated with {professor.institution}")
    if country_matched and professor.country:
        reasons.append(f"Target country match: {professor.country}")
    if professor.pi_confidence >= 0.75:
        reasons.append(f"High PI confidence ({professor.pi_confidence:.2f})")

    anchor_papers = [item[1] for item in scored_papers[:3]]

    return LabMatch(
        professor=professor,
        score=ScoreBreakdown(
            topic_score=topic_score,
            recency_score=recency_score,
            activity_score=activity_score,
            preference_score=preference_score,
            open_science_score=open_science_score,
            total_score=total,
            matched_terms=all_matched_terms[:10],
            reasons=reasons,
        ),
        anchor_papers=anchor_papers,
    )


def rank_professors(
    professors: Iterable[Professor],
    profile: StudentProfile,
    *,
    reference_year: int | None = None,
) -> list[LabMatch]:
    """Score and sort professors from highest to lowest fit."""
    matches = [
        score_professor(prof, profile, reference_year=reference_year)
        for prof in professors
    ]
    matches.sort(
        key=lambda m: (m.score.total_score, m.professor.pi_confidence, len(m.anchor_papers)),
        reverse=True,
    )
    return matches
