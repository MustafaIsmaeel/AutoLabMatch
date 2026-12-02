"""Citation grounding & anti-slop verifier for academic cold emails."""

from __future__ import annotations

import re

from autolabmatch.models import Paper, VerificationReport

BANNED_CLICHES = [
    "i hope this email finds you well",
    "i hope this message finds you well",
    "i hope you are doing well",
    "i am writing to express my keen interest",
    "deeply passionate",
    "esteemed institution",
    "prestigious lab",
    "cutting-edge",
    "groundbreaking",
    "delve into",
    "delving into",
    "synergy",
    "tapestry",
    "fascinated by your work",
    "your renowned",
    "dream lab",
]


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _title_is_referenced(paper: Paper, normalized_body: str) -> bool:
    norm_title = _normalize(paper.title)
    if not norm_title:
        return False
    if norm_title in normalized_body:
        return True
    # Also accept distinctive 4+ word prefix or colon-head of a real paper title
    head = _normalize(paper.title.split(":", 1)[0])
    if len(head.split()) >= 2 and len(head) >= 10 and head in normalized_body:
        return True
    words = norm_title.split()
    if len(words) >= 5:
        prefix = " ".join(words[:5])
        if prefix in normalized_body:
            return True
    return False


def verify_draft(
    subject: str,
    body: str,
    verified_papers: list[Paper],
    *,
    max_words: int = 240,
    min_words: int = 75,
) -> VerificationReport:
    """Audit a drafted cold email for real paper citations, conciseness, and clichés."""
    full_text = f"{subject}\n{body}"
    lower_text = full_text.lower()
    norm_body = _normalize(body)
    words = re.findall(r"\b[\w'-]+\b", body)
    word_count = len(words)

    cited_verified: list[str] = []
    for paper in verified_papers:
        if _title_is_referenced(paper, norm_body):
            cited_verified.append(paper.title)

    # Check quoted strings in body that look like paper titles (>= 4 words)
    unverified_claims: list[str] = []
    verified_norm_titles = [_normalize(p.title) for p in verified_papers]
    for quoted in re.findall(r'"([^"]{15,180})"', body):
        norm_q = _normalize(quoted)
        if len(norm_q.split()) < 4:
            continue
        if not any(norm_q in t or t in norm_q for t in verified_norm_titles if t):
            unverified_claims.append(f'Quoted title not found in discovered papers: "{quoted}"')

    # Check explicit publication years cited in parentheses like (2025)
    valid_years = {str(p.year) for p in verified_papers if p.year}
    for yr in re.findall(r"\((20[0-2]\d)\)", body):
        if valid_years and yr not in valid_years:
            unverified_claims.append(
                f"Cited year ({yr}) does not match discovered paper years ({', '.join(sorted(valid_years))})."
            )

    cliches_found = [phrase for phrase in BANNED_CLICHES if phrase in lower_text]

    warnings: list[str] = []
    suggestions: list[str] = []

    if verified_papers and not cited_verified:
        warnings.append("Email does not explicitly reference any verified paper from this professor.")
        suggestions.append(
            f'Reference one real paper (e.g., "{verified_papers[0].title}") and mention a concrete detail or question.'
        )

    if word_count > max_words:
        warnings.append(f"Email is {word_count} words (recommended <= {max_words} words for busy faculty).")
        suggestions.append("Trim background narrative to 2-3 concise sentences and link your CV/GitHub.")
    elif word_count < min_words:
        warnings.append(f"Email is very short ({word_count} words; recommended >= {min_words} words).")
        suggestions.append("Add one concrete sentence connecting your past project/skills to the lab's work.")

    if "?" not in body:
        warnings.append("No clear question or low-friction ask detected.")
        suggestions.append("End with a direct, easy-to-answer question (e.g., availability for a 15-minute chat or open roles).")

    if not subject.strip():
        warnings.append("Email subject line is empty.")

    if cliches_found:
        suggestions.append("Remove generic AI phrasing so the email reads like a thoughtful researcher.")

    passed = (
        not unverified_claims
        and not cliches_found
        and (bool(cited_verified) or not verified_papers)
        and bool(subject.strip())
        and word_count <= max_words + 40
    )

    return VerificationReport(
        passed=passed,
        word_count=word_count,
        cited_papers_verified=cited_verified,
        unverified_claims=unverified_claims,
        cliches_found=cliches_found,
        warnings=warnings,
        suggestions=suggestions,
    )
