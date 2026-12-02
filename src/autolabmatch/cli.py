"""Command-line interface for AutoLabMatch."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from autolabmatch import __version__
from autolabmatch.config import AppConfig
from autolabmatch.discovery.aggregator import discover_labs
from autolabmatch.drafting.generator import draft_email, save_draft_artifacts
from autolabmatch.drafting.verifier import verify_draft
from autolabmatch.matching.profile import load_student_profile
from autolabmatch.matching.scorer import rank_professors
from autolabmatch.models import LabMatch, Professor
from autolabmatch.tracker.store import VALID_STATUSES, OutreachTracker


SAMPLE_PROFILE = {
    "name": "Alex Rivera",
    "email": "alex.rivera@example.edu",
    "affiliation": "State University",
    "degree_level": "Undergraduate (Junior, Computer Science)",
    "target_role": "Summer Research Assistant",
    "availability": "Summer 2027 (full-time, 10-12 weeks)",
    "research_interests": [
        "robot manipulation",
        "sim-to-real transfer",
        "reinforcement learning",
        "embodied AI",
    ],
    "skills": ["Python", "PyTorch", "MuJoCo", "ROS 2", "C++", "Docker"],
    "projects": [
        {
            "title": "Sim-to-Real Grasp Policy for Deformable Objects",
            "description": "Trained a domain-randomized PPO policy in MuJoCo achieving 82% zero-shot transfer on a Franka arm.",
        },
        {
            "title": "Lightweight Tactile Sensor Calibration Toolkit",
            "description": "Open-source PyTorch library for calibrating optical tactile sensors under noisy lighting.",
        },
    ],
    "publications": [],
    "target_institutions": [],
    "target_countries": ["US", "CA", "UK", "CH"],
    "links": {
        "GitHub": "https://github.com/alexrivera-example",
        "Website": "https://alexrivera.example.edu",
    },
    "cv_summary": "CS undergraduate focused on robot learning, simulation, and reproducible PyTorch codebases.",
}

SAMPLE_CV_MD = """# Alex Rivera
Undergraduate in Computer Science | State University
Email: alex.rivera@example.edu | GitHub: https://github.com/alexrivera-example

## Research Interests
Robot manipulation, sim-to-real transfer, reinforcement learning, tactile sensing, embodied AI.

## Research & Engineering Projects
- **Sim-to-Real Grasp Policy for Deformable Objects (2026):** Built a domain-randomized PPO pipeline in MuJoCo and PyTorch; evaluated zero-shot grasp success (82%) across unseen object geometries.
- **Lightweight Tactile Sensor Calibration Toolkit (2025):** Implemented real-time ROS 2 calibration nodes and released clean benchmarks with unit tests.

## Technical Skills
Python, PyTorch, MuJoCo, Isaac Lab, ROS 2, C++, Git, Linux, LaTeX.

## Coursework
Reinforcement Learning, Robotics Kinematics & Control, Computer Vision, Linear Algebra, Probability.
"""


def _format_table(headers: Sequence[str], rows: Sequence[Sequence[object]], max_width: int = 44) -> str:
    str_rows = []
    for row in rows:
        formatted = []
        for cell in row:
            val = str(cell or "")
            if len(val) > max_width:
                val = val[: max_width - 3] + "..."
            formatted.append(val)
        str_rows.append(formatted)

    widths = [len(h) for h in headers]
    for row in str_rows:
        for i, val in enumerate(row):
            widths[i] = max(widths[i], len(val))

    def _line(cells: Sequence[str]) -> str:
        return " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells))

    sep = "-+-".join("-" * w for w in widths)
    lines = [_line(headers), sep, *(_line(r) for r in str_rows)]
    return "\n".join(lines)


def _save_professors_json(path: Path, query: str, sources: list[str], professors: list[Professor]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "query": query,
        "sources": sources,
        "count": len(professors),
        "professors": [p.to_dict() for p in professors],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _load_professors_json(path: Path) -> list[Professor]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw.get("professors") if isinstance(raw, dict) else raw
    return [Professor.from_dict(p) for p in (items or [])]


def _save_ranked_json(path: Path, matches: list[LabMatch]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "count": len(matches),
        "matches": [m.to_dict() for m in matches],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _load_ranked_json(path: Path) -> list[LabMatch]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw.get("matches") if isinstance(raw, dict) else raw
    return [LabMatch.from_dict(m) for m in (items or [])]


def cmd_init(args: argparse.Namespace) -> int:
    target = Path(args.dir)
    target.mkdir(parents=True, exist_ok=True)
    profile_path = target / "student_profile.json"
    cv_path = target / "sample_cv.md"

    if not profile_path.exists() or args.force:
        profile_path.write_text(json.dumps(SAMPLE_PROFILE, indent=2), encoding="utf-8")
        print(f"Created {profile_path}")
    else:
        print(f"Exists (skipped): {profile_path}")

    if not cv_path.exists() or args.force:
        cv_path.write_text(SAMPLE_CV_MD, encoding="utf-8")
        print(f"Created {cv_path}")
    else:
        print(f"Exists (skipped): {cv_path}")

    print("\nNext steps:")
    print(f"  1. Edit {profile_path} with your real research interests, projects, and links.")
    print(f'  2. Run: autolabmatch discover "your research topic" --profile {profile_path}')
    return 0


def cmd_discover(args: argparse.Namespace) -> int:
    cfg = AppConfig.from_env()
    sources = [s.strip() for s in args.sources.split(",") if s.strip()]
    result = discover_labs(
        args.query,
        config=cfg,
        sources=sources,
        since_year=args.since,
        limit=args.limit,
        institution=args.institution,
        country=args.country,
        min_pi_confidence=args.min_pi_confidence,
        use_cache=not args.no_cache,
    )

    out_path = Path(args.out)
    _save_professors_json(out_path, result.query, result.sources_used, result.professors)

    if args.profile:
        profile = load_student_profile(Path(args.profile), cv_path=Path(args.cv) if args.cv else None)
        matches = rank_professors(result.professors, profile)
        ranked_out = out_path.with_name("ranked_labs.json")
        _save_ranked_json(ranked_out, matches)
        if args.tracker:
            tracker = OutreachTracker(Path(args.tracker))
            tracker.upsert_matches(matches)
            tracker.save()
        if args.json:
            print(
                json.dumps(
                    {
                        "query": result.query,
                        "sources_used": result.sources_used,
                        "warnings": result.warnings,
                        "discovered_path": str(out_path),
                        "ranked_path": str(ranked_out),
                        "matches": [m.to_dict() for m in matches],
                    },
                    indent=2,
                )
            )
            return 0

        rows = [
            [
                m.professor.professor_id,
                m.professor.name,
                m.professor.institution or "Unknown",
                f"{m.score.total_score:.1f}",
                f"{m.professor.pi_confidence:.2f}",
                len(m.professor.recent_papers),
                m.anchor_papers[0].title if m.anchor_papers else "",
            ]
            for m in matches
        ]
        print(f"Discovered & ranked {len(matches)} labs from {', '.join(result.sources_used) or 'none'}:")
        if rows:
            print(_format_table(["ID", "Professor", "Institution", "Fit", "PI Conf", "Papers", "Top Anchor Paper"], rows))
        print(f"\nSaved raw results to {out_path} and ranked matches to {ranked_out}")
    else:
        if args.json:
            print(
                json.dumps(
                    {
                        "query": result.query,
                        "sources_used": result.sources_used,
                        "warnings": result.warnings,
                        "output_path": str(out_path),
                        "professors": [p.to_dict() for p in result.professors],
                    },
                    indent=2,
                )
            )
            return 0

        rows = [
            [
                p.professor_id,
                p.name,
                p.institution or "Unknown",
                p.country or "-",
                f"{p.pi_confidence:.2f}",
                ",".join(p.sources),
                p.recent_papers[0].title if p.recent_papers else "",
            ]
            for p in result.professors
        ]
        print(f"Discovered {len(result.professors)} candidate PIs from {', '.join(result.sources_used) or 'none'}:")
        if rows:
            print(_format_table(["ID", "Professor", "Institution", "Country", "PI Conf", "Sources", "Latest Paper"], rows))
        print(f"\nSaved discovered labs to {out_path}")

    for warn in result.warnings:
        print(f"[warning] {warn}", file=sys.stderr)
    return 0


def cmd_rank(args: argparse.Namespace) -> int:
    professors = _load_professors_json(Path(args.labs))
    profile = load_student_profile(Path(args.profile), cv_path=Path(args.cv) if args.cv else None)
    matches = rank_professors(professors, profile)[: args.top]

    out_path = Path(args.out)
    _save_ranked_json(out_path, matches)

    if args.tracker:
        tracker = OutreachTracker(Path(args.tracker))
        added = tracker.upsert_matches(matches)
        tracker.save()
        if not args.json:
            print(f"Synced {len(matches)} labs to tracker ({added} new) -> {args.tracker} (+ .csv / .xlsx)")

    if args.json:
        print(json.dumps({"count": len(matches), "matches": [m.to_dict() for m in matches]}, indent=2))
        return 0

    rows = [
        [
            m.professor.professor_id,
            m.professor.name,
            m.professor.institution or "Unknown",
            f"{m.score.total_score:.1f}",
            ", ".join(m.score.matched_terms[:3]),
            m.anchor_papers[0].title if m.anchor_papers else "",
        ]
        for m in matches
    ]
    print(_format_table(["ID", "Professor", "Institution", "Fit", "Matched Terms", "Anchor Paper"], rows))
    print(f"\nSaved ranked matches to {out_path}")
    return 0


def cmd_draft(args: argparse.Namespace) -> int:
    cfg = AppConfig.from_env()
    if args.provider:
        cfg.llm_provider = args.provider.lower()
    if args.model:
        cfg.llm_model = args.model

    matches = _load_ranked_json(Path(args.ranked))
    profile = load_student_profile(Path(args.profile), cv_path=Path(args.cv) if args.cv else None)

    if args.professor_id:
        selected = [m for m in matches if m.professor.professor_id == args.professor_id]
        if not selected:
            print(f"Professor ID not found in {args.ranked}: {args.professor_id}", file=sys.stderr)
            return 1
    else:
        selected = matches[: args.top]

    tracker = OutreachTracker(Path(args.tracker)) if args.tracker else None
    if tracker is not None:
        tracker.upsert_matches(selected)

    out_dir = Path(args.out_dir)
    created: list[dict[str, Any]] = []

    for match in selected:
        prof = match.professor
        if tracker is not None and not args.force:
            allowed, recent_count = tracker.check_institution_throttle(
                prof.institution,
                max_per_week=cfg.max_per_institution_week,
            )
            if not allowed:
                print(
                    f"[throttled] Skipping {prof.name} ({prof.institution}): already drafted/contacted "
                    f"{recent_count} professor(s) at this institution this week (limit={cfg.max_per_institution_week}). "
                    "Pass --force to override.",
                    file=sys.stderr,
                )
                continue

        draft = draft_email(match, profile, config=cfg)
        md_path, eml_path = save_draft_artifacts(
            draft,
            match,
            out_dir,
            sender_email=profile.email,
        )

        if tracker is not None:
            tracker.mark_status(prof.professor_id, "drafted", draft_path=str(md_path))

        created.append(
            {
                "professor_id": prof.professor_id,
                "professor_name": prof.name,
                "institution": prof.institution,
                "markdown_path": str(md_path),
                "eml_path": str(eml_path),
                "provider": draft.provider,
                "model": draft.model,
                "verification_passed": bool(draft.verification and draft.verification.passed),
                "word_count": draft.verification.word_count if draft.verification else 0,
            }
        )

    if tracker is not None:
        tracker.save()

    if args.json:
        print(json.dumps({"drafts": created}, indent=2))
        return 0

    if created:
        rows = [
            [
                d["professor_name"],
                d["institution"] or "Unknown",
                "PASS" if d["verification_passed"] else "REVIEW",
                d["word_count"],
                d["markdown_path"],
            ]
            for d in created
        ]
        print(_format_table(["Professor", "Institution", "Verify", "Words", "Draft File"], rows, max_width=52))
        print("\nDrafts saved as human-review .md and unsent .eml files (never auto-sent).")
    else:
        print("No drafts generated.")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    draft_text = Path(args.draft).read_text(encoding="utf-8")
    matches = _load_ranked_json(Path(args.ranked))
    match = next((m for m in matches if m.professor.professor_id == args.professor_id), None)
    if match is None:
        print(f"Professor ID not found in {args.ranked}: {args.professor_id}", file=sys.stderr)
        return 1

    # Extract Subject & Body if Markdown review sheet format is used
    subject = ""
    body = draft_text
    if "## Initial Cold Email" in draft_text:
        section = draft_text.split("## Initial Cold Email", 1)[1]
        if "---" in section:
            section = section.split("---", 1)[0]
        lines = section.strip().splitlines()
        body_lines: list[str] = []
        for line in lines:
            if line.startswith("**Subject:**"):
                subject = line.replace("**Subject:**", "", 1).strip()
            elif line.startswith("**To:**"):
                continue
            else:
                body_lines.append(line)
        body = "\n".join(body_lines).strip()
    elif draft_text.lower().startswith("subject:"):
        first, _, rest = draft_text.partition("\n")
        subject = first.split(":", 1)[1].strip()
        body = rest.strip()

    report = verify_draft(subject or "Research Inquiry", body, match.professor.recent_papers)
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(f"Verification: {'PASS' if report.passed else 'NEEDS REVIEW'} ({report.word_count} words)")
        print(f"Verified cited papers: {len(report.cited_papers_verified)}")
        for title in report.cited_papers_verified:
            print(f"  + {title}")
        for claim in report.unverified_claims:
            print(f"  ! [UNVERIFIED] {claim}")
        for cliche in report.cliches_found:
            print(f'  ! [CLICHE] "{cliche}"')
        for warn in report.warnings:
            print(f"  - [WARNING] {warn}")
        for sug in report.suggestions:
            print(f"  * [TIP] {sug}")
    return 0 if report.passed else 2


def cmd_tracker(args: argparse.Namespace) -> int:
    cfg = AppConfig.from_env()
    tracker = OutreachTracker(Path(args.file))

    if args.mark:
        prof_id, new_status = args.mark
        rec = tracker.mark_status(
            prof_id,
            new_status,
            notes=args.notes or "",
            email=args.email or "",
            followup_days=cfg.followup_days,
        )
        tracker.save()
        print(
            f"Updated {rec.professor_name} ({rec.professor_id}) -> status={rec.status}"
            + (f", followup_due={rec.followup_due}" if rec.followup_due else "")
        )
        return 0

    records = tracker.due_followups() if args.due else tracker.list_records(status=args.status or "")
    if args.json:
        print(json.dumps({"count": len(records), "records": [r.to_dict() for r in records]}, indent=2))
        return 0

    if not records:
        print("No matching outreach records." + (" (No follow-ups due today.)" if args.due else ""))
        return 0

    rows = [
        [
            r.professor_id,
            r.professor_name,
            r.institution or "Unknown",
            f"{r.fit_score:.1f}",
            r.status,
            r.date_contacted or "-",
            r.followup_due or "-",
        ]
        for r in records
    ]
    print(_format_table(["ID", "Professor", "Institution", "Fit", "Status", "Contacted", "Follow-Up"], rows))
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    cfg = AppConfig.from_env()
    print(f"AutoLabMatch v{__version__}")
    print(f"Python: {sys.version.split()[0]}")
    print(f"LLM Provider: {cfg.llm_provider} (model: {cfg.resolved_model})")
    print(f"OpenAlex polite email: {'configured' if cfg.openalex_email else 'not set (optional, recommended)'}")
    print(f"Semantic Scholar key: {'configured' if cfg.semantic_scholar_api_key else 'not set (optional)'}")
    for pkg in ("pypdf", "rich"):
        try:
            __import__(pkg)
            status = "installed"
        except ImportError:
            status = "not installed (optional)"
        print(f"Optional extra '{pkg}': {status}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="autolabmatch",
        description="Discover academic research labs, rank fit from real papers, and draft grounded cold emails.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    # init
    p_init = sub.add_parser("init", help="Create starter student_profile.json and sample_cv.md")
    p_init.add_argument("--dir", default="workspace", help="Directory to initialize (default: workspace)")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing starter files")
    p_init.set_defaults(func=cmd_init)

    # discover
    p_disc = sub.add_parser("discover", help="Discover active professors & recent papers")
    p_disc.add_argument("query", help='Research topic query (e.g., "robot manipulation sim-to-real")')
    p_disc.add_argument("--sources", default="openalex,semantic_scholar,arxiv", help="Comma-separated sources")
    p_disc.add_argument("--since", type=int, default=2024, help="Earliest publication year (default: 2024)")
    p_disc.add_argument("--limit", type=int, default=20, help="Max professors to return (default: 20)")
    p_disc.add_argument("--institution", default="", help="Optional institution substring filter")
    p_disc.add_argument("--country", default="", help="Optional 2-letter country code filter (e.g., US)")
    p_disc.add_argument("--min-pi-confidence", type=float, default=0.0, help="Minimum PI confidence (0.0-1.0)")
    p_disc.add_argument("--out", default="workspace/discovered_labs.json", help="Output JSON path")
    p_disc.add_argument("--profile", default="", help="Optional student_profile.json to immediately rank")
    p_disc.add_argument("--cv", default="", help="Optional CV path (.md, .txt, .pdf)")
    p_disc.add_argument("--tracker", default="workspace/outreach_tracker.json", help="Tracker path when ranking")
    p_disc.add_argument("--no-cache", action="store_true", help="Bypass local API response cache")
    p_disc.add_argument("--json", action="store_true", help="Print JSON output")
    p_disc.set_defaults(func=cmd_discover)

    # rank
    p_rank = sub.add_parser("rank", help="Rank discovered professors against your student profile")
    p_rank.add_argument("--labs", default="workspace/discovered_labs.json", help="Discovered labs JSON path")
    p_rank.add_argument("--profile", default="workspace/student_profile.json", help="Student profile JSON path")
    p_rank.add_argument("--cv", default="", help="Optional CV path (.md, .txt, .pdf)")
    p_rank.add_argument("--top", type=int, default=15, help="Number of top labs to keep")
    p_rank.add_argument("--out", default="workspace/ranked_labs.json", help="Ranked output JSON path")
    p_rank.add_argument("--tracker", default="workspace/outreach_tracker.json", help="Sync results to outreach tracker")
    p_rank.add_argument("--json", action="store_true", help="Print JSON output")
    p_rank.set_defaults(func=cmd_rank)

    # draft
    p_draft = sub.add_parser("draft", help="Generate grounded cold-email & follow-up drafts (never auto-sends)")
    p_draft.add_argument("--ranked", default="workspace/ranked_labs.json", help="Ranked labs JSON path")
    p_draft.add_argument("--profile", default="workspace/student_profile.json", help="Student profile JSON path")
    p_draft.add_argument("--cv", default="", help="Optional CV path (.md, .txt, .pdf)")
    p_draft.add_argument("--top", type=int, default=3, help="Number of top labs to draft (default: 3)")
    p_draft.add_argument("--professor-id", default="", help="Draft for one specific professor ID")
    p_draft.add_argument("--provider", default="", help="Override LLM provider: gemini|openai|anthropic|ollama|offline")
    p_draft.add_argument("--model", default="", help="Override LLM model name")
    p_draft.add_argument("--out-dir", default="workspace/drafts", help="Directory for .md and .eml drafts")
    p_draft.add_argument("--tracker", default="workspace/outreach_tracker.json", help="Outreach tracker path")
    p_draft.add_argument("--force", action="store_true", help="Override per-institution weekly throttle")
    p_draft.add_argument("--json", action="store_true", help="Print JSON output")
    p_draft.set_defaults(func=cmd_draft)

    # verify
    p_ver = sub.add_parser("verify", help="Verify a cold-email draft against real discovered papers")
    p_ver.add_argument("--draft", required=True, help="Path to draft .md or .txt file")
    p_ver.add_argument("--ranked", default="workspace/ranked_labs.json", help="Ranked labs JSON path")
    p_ver.add_argument("--professor-id", required=True, help="Professor ID to verify against")
    p_ver.add_argument("--json", action="store_true", help="Print JSON output")
    p_ver.set_defaults(func=cmd_verify)

    # tracker
    p_trk = sub.add_parser("tracker", help="View or update the outreach tracker (.json/.csv/.xlsx)")
    p_trk.add_argument("--file", default="workspace/outreach_tracker.json", help="Tracker JSON path")
    p_trk.add_argument("--status", default="", help=f"Filter by status ({', '.join(VALID_STATUSES)})")
    p_trk.add_argument("--due", action="store_true", help="Show only sent outreach due for a polite follow-up")
    p_trk.add_argument("--mark", nargs=2, metavar=("PROF_ID", "STATUS"), help="Update a professor's outreach status")
    p_trk.add_argument("--email", default="", help="Store verified faculty email when marking status")
    p_trk.add_argument("--notes", default="", help="Append notes when marking status")
    p_trk.add_argument("--json", action="store_true", help="Print JSON output")
    p_trk.set_defaults(func=cmd_tracker)

    # doctor
    p_doc = sub.add_parser("doctor", help="Check Python environment, optional extras, and provider config")
    p_doc.set_defaults(func=cmd_doctor)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
