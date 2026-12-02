"""Load student profiles from JSON and optional CV files (Markdown, TXT, or PDF)."""

from __future__ import annotations

import json
from pathlib import Path

from autolabmatch.models import StudentProfile


def load_cv_text(cv_path: Path) -> str:
    """Read CV text from .md, .txt, .tex, or .pdf (when optional pypdf is installed)."""
    if not cv_path.is_file():
        raise FileNotFoundError(f"CV file not found: {cv_path}")

    suffix = cv_path.suffix.lower()
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "Reading PDF CVs requires optional dependency 'pypdf'. "
                "Install it with `pip install 'autolabmatch[pdf]'` or pass a .md/.txt CV."
            ) from exc
        reader = PdfReader(str(cv_path))
        return "\n".join((page.extract_text() or "") for page in reader.pages).strip()

    return cv_path.read_text(encoding="utf-8", errors="replace").strip()


def load_student_profile(
    profile_path: Path,
    *,
    cv_path: Path | None = None,
) -> StudentProfile:
    """Load a StudentProfile JSON file and optionally attach raw CV text."""
    if not profile_path.is_file():
        raise FileNotFoundError(f"Student profile not found: {profile_path}")

    raw = json.loads(profile_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Profile JSON must be an object: {profile_path}")

    profile = StudentProfile.from_dict(raw)
    if cv_path is not None:
        profile.raw_cv_text = load_cv_text(cv_path)
    elif not profile.raw_cv_text and raw.get("cv_path"):
        candidate = Path(raw["cv_path"])
        if not candidate.is_absolute():
            candidate = (profile_path.parent / candidate).resolve()
        if candidate.is_file():
            profile.raw_cv_text = load_cv_text(candidate)
    return profile
