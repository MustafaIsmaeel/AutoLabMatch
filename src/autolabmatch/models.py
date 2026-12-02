"""Core data models for AutoLabMatch."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Paper:
    """A scholarly paper discovered from OpenAlex, Semantic Scholar, or arXiv."""

    title: str
    year: int | None = None
    abstract: str = ""
    venue: str = ""
    doi: str = ""
    arxiv_id: str = ""
    url: str = ""
    pdf_url: str = ""
    citation_count: int = 0
    authors: list[str] = field(default_factory=list)
    concepts: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    published_date: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Paper":
        return cls(
            title=data.get("title", ""),
            year=data.get("year"),
            abstract=data.get("abstract", ""),
            venue=data.get("venue", ""),
            doi=data.get("doi", ""),
            arxiv_id=data.get("arxiv_id", ""),
            url=data.get("url", ""),
            pdf_url=data.get("pdf_url", ""),
            citation_count=int(data.get("citation_count") or 0),
            authors=list(data.get("authors") or []),
            concepts=list(data.get("concepts") or []),
            sources=list(data.get("sources") or []),
            published_date=data.get("published_date", ""),
        )


@dataclass
class Professor:
    """A Principal Investigator / faculty researcher and their recent publications."""

    professor_id: str
    name: str
    institution: str = ""
    country: str = ""
    department: str = ""
    email: str = ""
    homepage: str = ""
    orcid: str = ""
    openalex_id: str = ""
    semantic_scholar_id: str = ""
    h_index: int | None = None
    works_count: int | None = None
    citation_count: int | None = None
    research_topics: list[str] = field(default_factory=list)
    recent_papers: list[Paper] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    pi_confidence: float = 0.5
    pi_signals: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["recent_papers"] = [p.to_dict() for p in self.recent_papers]
        return payload

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Professor":
        return cls(
            professor_id=data.get("professor_id", ""),
            name=data.get("name", ""),
            institution=data.get("institution", ""),
            country=data.get("country", ""),
            department=data.get("department", ""),
            email=data.get("email", ""),
            homepage=data.get("homepage", ""),
            orcid=data.get("orcid", ""),
            openalex_id=data.get("openalex_id", ""),
            semantic_scholar_id=data.get("semantic_scholar_id", ""),
            h_index=data.get("h_index"),
            works_count=data.get("works_count"),
            citation_count=data.get("citation_count"),
            research_topics=list(data.get("research_topics") or []),
            recent_papers=[Paper.from_dict(p) for p in data.get("recent_papers") or []],
            sources=list(data.get("sources") or []),
            pi_confidence=float(data.get("pi_confidence", 0.5)),
            pi_signals=list(data.get("pi_signals") or []),
        )


@dataclass
class StudentProfile:
    """Structured profile of the student/applicant seeking research opportunities."""

    name: str
    email: str = ""
    affiliation: str = ""
    degree_level: str = "Undergraduate"
    target_role: str = "Undergraduate Research Assistant"
    availability: str = "Summer 2027"
    research_interests: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    projects: list[dict[str, str]] = field(default_factory=list)
    publications: list[str] = field(default_factory=list)
    target_institutions: list[str] = field(default_factory=list)
    target_countries: list[str] = field(default_factory=list)
    links: dict[str, str] = field(default_factory=dict)
    cv_summary: str = ""
    raw_cv_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "StudentProfile":
        return cls(
            name=data.get("name", ""),
            email=data.get("email", ""),
            affiliation=data.get("affiliation", ""),
            degree_level=data.get("degree_level", "Undergraduate"),
            target_role=data.get("target_role", "Research Assistant"),
            availability=data.get("availability", ""),
            research_interests=list(data.get("research_interests") or []),
            skills=list(data.get("skills") or []),
            projects=list(data.get("projects") or []),
            publications=list(data.get("publications") or []),
            target_institutions=list(data.get("target_institutions") or []),
            target_countries=list(data.get("target_countries") or []),
            links=dict(data.get("links") or {}),
            cv_summary=data.get("cv_summary", ""),
            raw_cv_text=data.get("raw_cv_text", ""),
        )


@dataclass
class ScoreBreakdown:
    """Explainable breakdown of why a professor/lab matches a student."""

    topic_score: float = 0.0
    recency_score: float = 0.0
    activity_score: float = 0.0
    preference_score: float = 0.0
    open_science_score: float = 0.0
    total_score: float = 0.0
    matched_terms: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScoreBreakdown":
        return cls(
            topic_score=float(data.get("topic_score", 0.0)),
            recency_score=float(data.get("recency_score", 0.0)),
            activity_score=float(data.get("activity_score", 0.0)),
            preference_score=float(data.get("preference_score", 0.0)),
            open_science_score=float(data.get("open_science_score", 0.0)),
            total_score=float(data.get("total_score", 0.0)),
            matched_terms=list(data.get("matched_terms") or []),
            reasons=list(data.get("reasons") or []),
        )


@dataclass
class LabMatch:
    """A ranked professor/lab candidate paired with score breakdown and anchor papers."""

    professor: Professor
    score: ScoreBreakdown
    anchor_papers: list[Paper] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "professor": self.professor.to_dict(),
            "score": self.score.to_dict(),
            "anchor_papers": [p.to_dict() for p in self.anchor_papers],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LabMatch":
        return cls(
            professor=Professor.from_dict(data.get("professor") or {}),
            score=ScoreBreakdown.from_dict(data.get("score") or {}),
            anchor_papers=[Paper.from_dict(p) for p in data.get("anchor_papers") or []],
        )


@dataclass
class VerificationReport:
    """Result of auditing a drafted cold email for grounding and anti-slop quality."""

    passed: bool
    word_count: int
    cited_papers_verified: list[str] = field(default_factory=list)
    unverified_claims: list[str] = field(default_factory=list)
    cliches_found: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EmailDraft:
    """A grounded cold-email draft + polite follow-up for a specific professor."""

    professor_id: str
    professor_name: str
    institution: str
    recipient_email: str
    subject: str
    body: str
    followup_subject: str
    followup_body: str
    cited_papers: list[str] = field(default_factory=list)
    provider: str = "offline"
    model: str = "deterministic-template"
    verification: VerificationReport | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if self.verification is not None:
            payload["verification"] = self.verification.to_dict()
        return payload


@dataclass
class OutreachRecord:
    """A single row in the student's academic outreach tracker."""

    professor_id: str
    professor_name: str
    institution: str = ""
    country: str = ""
    email: str = ""
    homepage: str = ""
    orcid: str = ""
    fit_score: float = 0.0
    pi_confidence: float = 0.5
    top_papers: list[str] = field(default_factory=list)
    match_reasons: list[str] = field(default_factory=list)
    status: str = "discovered"
    date_discovered: str = ""
    date_contacted: str = ""
    followup_due: str = ""
    draft_path: str = ""
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OutreachRecord":
        return cls(
            professor_id=data.get("professor_id", ""),
            professor_name=data.get("professor_name", ""),
            institution=data.get("institution", ""),
            country=data.get("country", ""),
            email=data.get("email", ""),
            homepage=data.get("homepage", ""),
            orcid=data.get("orcid", ""),
            fit_score=float(data.get("fit_score", 0.0)),
            pi_confidence=float(data.get("pi_confidence", 0.5)),
            top_papers=list(data.get("top_papers") or []),
            match_reasons=list(data.get("match_reasons") or []),
            status=data.get("status", "discovered"),
            date_discovered=data.get("date_discovered", ""),
            date_contacted=data.get("date_contacted", ""),
            followup_due=data.get("followup_due", ""),
            draft_path=data.get("draft_path", ""),
            notes=data.get("notes", ""),
        )
