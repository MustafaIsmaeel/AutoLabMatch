"""Persistent outreach tracker with CSV/XLSX export, follow-ups, and etiquette throttling."""

from __future__ import annotations

import csv
import datetime as dt
import json
from pathlib import Path

from autolabmatch.models import LabMatch, OutreachRecord
from autolabmatch.tracker.xlsx import write_xlsx

VALID_STATUSES = (
    "discovered",
    "shortlisted",
    "drafted",
    "sent",
    "followed_up",
    "replied",
    "meeting",
    "accepted",
    "declined",
    "skipped",
)

EXPORT_HEADERS = [
    "Professor ID",
    "Professor",
    "Institution",
    "Country",
    "Fit Score",
    "PI Confidence",
    "Status",
    "Email",
    "Homepage",
    "ORCID",
    "Top Papers",
    "Match Reasons",
    "Date Discovered",
    "Date Contacted",
    "Follow-Up Due",
    "Draft Path",
    "Notes",
]


class OutreachTracker:
    """Manages outreach records in JSON with synced CSV and Excel exports."""

    def __init__(self, json_path: Path) -> None:
        self.json_path = json_path
        self.records: dict[str, OutreachRecord] = {}
        self.load()

    def load(self) -> None:
        if not self.json_path.is_file():
            self.records = {}
            return
        data = json.loads(self.json_path.read_text(encoding="utf-8"))
        items = data.get("records") if isinstance(data, dict) else data
        self.records = {}
        for item in items or []:
            rec = OutreachRecord.from_dict(item)
            if rec.professor_id:
                self.records[rec.professor_id] = rec

    def save(self, *, export_csv: bool = True, export_xlsx: bool = True) -> None:
        self.json_path.parent.mkdir(parents=True, exist_ok=True)
        ordered = self.list_records()
        payload = {
            "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "count": len(ordered),
            "records": [r.to_dict() for r in ordered],
        }
        self.json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        if export_csv:
            self.export_csv(self.json_path.with_suffix(".csv"))
        if export_xlsx:
            self.export_xlsx(self.json_path.with_suffix(".xlsx"))

    def list_records(self, *, status: str = "") -> list[OutreachRecord]:
        items = list(self.records.values())
        if status:
            items = [r for r in items if r.status == status]
        items.sort(key=lambda r: (r.fit_score, r.professor_name), reverse=True)
        return items

    def upsert_matches(self, matches: list[LabMatch], *, today: dt.date | None = None) -> int:
        """Insert or update tracker records from ranked LabMatch results."""
        day_str = (today or dt.date.today()).isoformat()
        added = 0
        for match in matches:
            prof = match.professor
            existing = self.records.get(prof.professor_id)
            top_papers = [
                f"{p.title} ({p.year})" if p.year else p.title
                for p in (match.anchor_papers or prof.recent_papers[:3])
            ]
            if existing is None:
                self.records[prof.professor_id] = OutreachRecord(
                    professor_id=prof.professor_id,
                    professor_name=prof.name,
                    institution=prof.institution,
                    country=prof.country,
                    email=prof.email,
                    homepage=prof.homepage,
                    orcid=prof.orcid,
                    fit_score=match.score.total_score,
                    pi_confidence=prof.pi_confidence,
                    top_papers=top_papers,
                    match_reasons=list(match.score.reasons),
                    status="discovered",
                    date_discovered=day_str,
                )
                added += 1
            else:
                existing.fit_score = match.score.total_score
                existing.pi_confidence = max(existing.pi_confidence, prof.pi_confidence)
                if prof.institution and not existing.institution:
                    existing.institution = prof.institution
                if prof.homepage and not existing.homepage:
                    existing.homepage = prof.homepage
                if prof.orcid and not existing.orcid:
                    existing.orcid = prof.orcid
                if top_papers:
                    existing.top_papers = top_papers
                if match.score.reasons:
                    existing.match_reasons = list(match.score.reasons)
        return added

    def mark_status(
        self,
        professor_id: str,
        status: str,
        *,
        notes: str = "",
        draft_path: str = "",
        email: str = "",
        followup_days: int = 10,
        today: dt.date | None = None,
    ) -> OutreachRecord:
        if status not in VALID_STATUSES:
            raise ValueError(f"Invalid status '{status}'. Must be one of: {', '.join(VALID_STATUSES)}")
        if professor_id not in self.records:
            raise KeyError(f"Professor ID not found in tracker: {professor_id}")

        rec = self.records[professor_id]
        rec.status = status
        if notes:
            rec.notes = f"{rec.notes}\n{notes}".strip() if rec.notes else notes
        if draft_path:
            rec.draft_path = draft_path
        if email:
            rec.email = email

        ref_day = today or dt.date.today()
        if status == "sent":
            rec.date_contacted = ref_day.isoformat()
            rec.followup_due = (ref_day + dt.timedelta(days=followup_days)).isoformat()
        elif status in ("replied", "meeting", "accepted", "declined"):
            rec.followup_due = ""
        return rec

    def check_institution_throttle(
        self,
        institution: str,
        *,
        max_per_week: int = 2,
        today: dt.date | None = None,
    ) -> tuple[bool, int]:
        """Return (is_allowed, recent_count) for contacting another PI at the same institution."""
        if not institution.strip():
            return True, 0
        ref_day = today or dt.date.today()
        cutoff = ref_day - dt.timedelta(days=7)
        target = institution.strip().lower()
        count = 0
        for rec in self.records.values():
            if rec.institution.strip().lower() != target:
                continue
            if rec.status not in ("drafted", "sent", "followed_up"):
                continue
            if rec.date_contacted:
                try:
                    sent_day = dt.date.fromisoformat(rec.date_contacted)
                    if sent_day >= cutoff:
                        count += 1
                except ValueError:
                    continue
            elif rec.status == "drafted":
                count += 1
        return count < max_per_week, count

    def due_followups(self, *, today: dt.date | None = None) -> list[OutreachRecord]:
        """Return records whose polite follow-up date is on or before today."""
        ref_day = today or dt.date.today()
        due: list[OutreachRecord] = []
        for rec in self.records.values():
            if rec.status != "sent" or not rec.followup_due:
                continue
            try:
                due_day = dt.date.fromisoformat(rec.followup_due)
            except ValueError:
                continue
            if due_day <= ref_day:
                due.append(rec)
        due.sort(key=lambda r: r.followup_due)
        return due

    def _to_rows(self) -> list[list[object]]:
        rows: list[list[object]] = []
        for rec in self.list_records():
            rows.append(
                [
                    rec.professor_id,
                    rec.professor_name,
                    rec.institution,
                    rec.country,
                    rec.fit_score,
                    round(rec.pi_confidence, 2),
                    rec.status,
                    rec.email,
                    rec.homepage,
                    rec.orcid,
                    " | ".join(rec.top_papers),
                    "; ".join(rec.match_reasons),
                    rec.date_discovered,
                    rec.date_contacted,
                    rec.followup_due,
                    rec.draft_path,
                    rec.notes,
                ]
            )
        return rows

    def export_csv(self, csv_path: Path) -> Path:
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(EXPORT_HEADERS)
            writer.writerows(self._to_rows())
        return csv_path

    def export_xlsx(self, xlsx_path: Path) -> Path:
        return write_xlsx(xlsx_path, EXPORT_HEADERS, self._to_rows(), sheet_name="Lab Outreach")
