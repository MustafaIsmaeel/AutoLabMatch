"""Grounded academic cold-email & follow-up generator + draft-only artifact export."""

from __future__ import annotations

import json
import re
from email.message import EmailMessage
from pathlib import Path

from autolabmatch.config import AppConfig
from autolabmatch.drafting.llm import LLMClient
from autolabmatch.drafting.verifier import verify_draft
from autolabmatch.models import EmailDraft, LabMatch, Paper, StudentProfile

SYSTEM_PROMPT = """You are an academic research mentor helping a student write a concise, genuine, strictly fact-checked cold email to a university professor (Principal Investigator).

STRICT RULES:
1. Cite ONLY papers explicitly provided in the VERIFIED_PAPERS block. Never invent paper titles, venues, years, co-authors, or results.
2. Claim ONLY skills, projects, and background explicitly present in the STUDENT_PROFILE block.
3. Keep the main email between 130 and 195 words. Professors read email quickly on mobile.
4. NEVER use clichés such as "I hope this email finds you well", "deeply passionate", "cutting-edge", "esteemed institution", "delve into", or "fascinated by your work".
5. Structure:
   - Opening: 1 sentence identifying the student (degree, university, target role/term).
   - Research connection: 2 sentences referencing ONE specific verified paper by exact title and year, connecting a concrete method/idea in its abstract to the student's relevant project or skill.
   - Value/proof: 1-2 sentences citing a concrete project, tool, or link from STUDENT_PROFILE.
   - Ask: 1 low-friction closing question (e.g., whether the lab is taking students for the term or open to a 15-minute chat) + mention CV attached.
6. Also write a polite 3-sentence follow-up email (50-80 words) intended for 10 days later.
7. Return ONLY valid JSON with exact keys:
   {"subject": "...", "body": "...", "followup_subject": "...", "followup_body": "..."}
"""


def _last_name(full_name: str) -> str:
    parts = [p for p in re.split(r"\s+", full_name.strip()) if p]
    return parts[-1] if parts else full_name


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "professor"


def _first_sentence(text: str, max_len: int = 180) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return ""
    match = re.search(r"(.+?[.!?])(\s|$)", cleaned)
    sent = match.group(1) if match else cleaned
    if len(sent) > max_len:
        sent = sent[: max_len - 3].rsplit(" ", 1)[0] + "..."
    return sent


def _build_offline_draft(match: LabMatch, profile: StudentProfile) -> tuple[str, str, str, str]:
    """Generate a clean, concise, strictly grounded draft without calling an external LLM."""
    prof = match.professor
    prof_last = _last_name(prof.name)
    papers = match.anchor_papers or prof.recent_papers
    anchor: Paper | None = papers[0] if papers else None

    role = profile.target_role or "research position"
    term = f" ({profile.availability})" if profile.availability else ""
    topic_focus = (
        match.score.matched_terms[0]
        if match.score.matched_terms
        else (profile.research_interests[0] if profile.research_interests else "your research area")
    )

    subject = f"{profile.degree_level} Inquiry: {role}{term} - {topic_focus.title()}"

    if anchor is not None:
        year_part = f" ({anchor.year})" if anchor.year else ""
        abstract_hook = _first_sentence(anchor.abstract, max_len=150)
        paper_sentence = f'I recently read your paper "{anchor.title}"{year_part}.'
        if abstract_hook:
            paper_sentence += f" Its focus on {abstract_hook[0].lower() + abstract_hook[1:] if len(abstract_hook) > 1 else abstract_hook}"
        paper_sentence += (
            " [TODO: Replace this bracket with 1 specific technical question or observation "
            "after skimming Sections 1 & 4 of the paper.]"
        )
    else:
        paper_sentence = (
            f"I have been following your group's work on {topic_focus} and wanted to reach out "
            "about potential research openings."
        )

    project_line = ""
    if profile.projects:
        proj = profile.projects[0]
        p_title = proj.get("title", "a recent project")
        p_desc = proj.get("description", "").strip()
        project_line = f"Recently, I worked on {p_title}" + (f" ({p_desc})." if p_desc else ".")
    elif profile.skills:
        project_line = f"My technical background includes {', '.join(profile.skills[:5])}."

    links_bits = [f"{k}: {v}" for k, v in profile.links.items() if v]
    links_line = f" ({', '.join(links_bits[:2])})" if links_bits else ""

    affiliation_bit = f" at {profile.affiliation}" if profile.affiliation else ""
    body = (
        f"Dear Prof. {prof_last},\n\n"
        f"I am a {profile.degree_level} student{affiliation_bit} interested in {topic_focus}, "
        f"reaching out regarding potential {role} opportunities in your lab"
        f"{f' for {profile.availability}' if profile.availability else ''}.\n\n"
        f"{paper_sentence}\n\n"
        f"{project_line} I have attached my CV{links_line} for context.\n\n"
        f"Are you considering taking on a {role} for {profile.availability or 'the upcoming term'}, "
        "and if so, would you have 15 minutes for a brief chat or prefer that I speak with a PhD student in your group?\n\n"
        f"Best regards,\n{profile.name}"
    )

    followup_subject = f"Re: {subject}"
    followup_body = (
        f"Dear Prof. {prof_last},\n\n"
        f"Following up briefly on my note from last week regarding {role} opportunities"
        f"{f' for {profile.availability}' if profile.availability else ''}. "
        "I know your inbox is busy—if your lab is full for this term, no need to reply, and thank you for your time.\n\n"
        f"Best regards,\n{profile.name}"
    )
    return subject, body, followup_subject, followup_body


def _build_llm_user_prompt(match: LabMatch, profile: StudentProfile) -> str:
    prof = match.professor
    papers = (match.anchor_papers or prof.recent_papers)[:3]
    papers_payload = [
        {
            "title": p.title,
            "year": p.year,
            "venue": p.venue,
            "abstract": p.abstract[:900],
            "url": p.url,
        }
        for p in papers
    ]
    profile_payload = {
        "name": profile.name,
        "affiliation": profile.affiliation,
        "degree_level": profile.degree_level,
        "target_role": profile.target_role,
        "availability": profile.availability,
        "research_interests": profile.research_interests,
        "skills": profile.skills,
        "projects": profile.projects[:3],
        "publications": profile.publications[:3],
        "links": profile.links,
        "cv_summary": profile.cv_summary,
    }
    return (
        f"PROFESSOR:\n{json.dumps({'name': prof.name, 'institution': prof.institution, 'topics': prof.research_topics[:5]}, indent=2)}\n\n"
        f"VERIFIED_PAPERS:\n{json.dumps(papers_payload, indent=2)}\n\n"
        f"MATCH_REASONS:\n{json.dumps(match.score.reasons, indent=2)}\n\n"
        f"STUDENT_PROFILE:\n{json.dumps(profile_payload, indent=2)}\n\n"
        "Generate the JSON object now."
    )


def _extract_json_object(raw: str) -> dict[str, str]:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError("LLM did not return a JSON object.")
    return {k: str(v or "").strip() for k, v in parsed.items()}


def draft_email(
    match: LabMatch,
    profile: StudentProfile,
    *,
    config: AppConfig | None = None,
    llm_client: LLMClient | None = None,
) -> EmailDraft:
    """Create and audit a grounded cold-email + follow-up draft for one lab match."""
    cfg = config or AppConfig.from_env()
    papers = match.anchor_papers or match.professor.recent_papers

    if cfg.llm_provider.lower() == "offline" and llm_client is None:
        subject, body, fu_subject, fu_body = _build_offline_draft(match, profile)
        provider_used = "offline"
        model_used = "deterministic-template"
    else:
        client = llm_client or LLMClient(cfg)
        raw = client.generate(SYSTEM_PROMPT, _build_llm_user_prompt(match, profile))
        parsed = _extract_json_object(raw)
        subject = parsed.get("subject", "")
        body = parsed.get("body", "")
        fu_subject = parsed.get("followup_subject", f"Re: {subject}")
        fu_body = parsed.get("followup_body", "")
        provider_used = client.provider
        model_used = client.model

    verification = verify_draft(subject, body, papers)

    return EmailDraft(
        professor_id=match.professor.professor_id,
        professor_name=match.professor.name,
        institution=match.professor.institution,
        recipient_email=match.professor.email,
        subject=subject,
        body=body,
        followup_subject=fu_subject,
        followup_body=fu_body,
        cited_papers=verification.cited_papers_verified,
        provider=provider_used,
        model=model_used,
        verification=verification,
    )


def save_draft_artifacts(
    draft: EmailDraft,
    match: LabMatch,
    output_dir: Path,
    *,
    sender_email: str = "",
) -> tuple[Path, Path]:
    """Save a human-review Markdown sheet and an unsent .eml draft file."""
    output_dir.mkdir(parents=True, exist_ok=True)
    slug = _slugify(f"{draft.professor_name}-{draft.institution}" if draft.institution else draft.professor_name)
    md_path = output_dir / f"{slug}.md"
    eml_path = output_dir / f"{slug}.eml"

    ver = draft.verification
    status_badge = "PASS" if (ver and ver.passed) else "NEEDS REVIEW"
    papers = match.anchor_papers or match.professor.recent_papers

    lines = [
        f"# Outreach Draft: {draft.professor_name}",
        "",
        f"- **Institution:** {draft.institution or 'Unknown (verify lab page)'}",
        f"- **Professor ID:** `{draft.professor_id}`",
        f"- **Fit Score:** {match.score.total_score}/100 (PI Confidence: {match.professor.pi_confidence:.2f})",
        f"- **Homepage:** {match.professor.homepage or 'Find via department directory'}",
        f"- **ORCID:** {match.professor.orcid or 'N/A'}",
        f"- **Draft Engine:** `{draft.provider}` (`{draft.model}`)",
        f"- **Verification Status:** **{status_badge}** ({ver.word_count if ver else 0} words)",
        "",
        "## Verified Anchor Papers",
    ]
    for p in papers[:3]:
        link = p.pdf_url or p.url
        link_str = f" — {link}" if link else ""
        lines.append(f"- **{p.title}** ({p.year or 'n.d.'}){f' — *{p.venue}*' if p.venue else ''}{link_str}")

    if ver:
        lines.extend(["", "## Verification Audit"])
        lines.append(f"- Verified citations found: {len(ver.cited_papers_verified)}")
        for claim in ver.unverified_claims:
            lines.append(f"- [UNVERIFIED] {claim}")
        for cliche in ver.cliches_found:
            lines.append(f'- [CLICHE] Avoid "{cliche}"')
        for warn in ver.warnings:
            lines.append(f"- [WARNING] {warn}")
        for sug in ver.suggestions:
            lines.append(f"- [TIP] {sug}")

    lines.extend(
        [
            "",
            "---",
            "",
            "## Initial Cold Email (Review & Edit Before Sending)",
            "",
            f"**To:** {draft.recipient_email or '<find verified institutional email on faculty page>'}",
            f"**Subject:** {draft.subject}",
            "",
            draft.body,
            "",
            "---",
            "",
            "## Polite 10-Day Follow-Up Draft",
            "",
            f"**Subject:** {draft.followup_subject}",
            "",
            draft.followup_body,
            "",
        ]
    )
    md_path.write_text("\n".join(lines), encoding="utf-8")

    # Draft-only .eml file (X-Unsent: 1 opens as an editable draft in Mail/Outlook/Thunderbird)
    msg = EmailMessage()
    msg["Subject"] = draft.subject
    if sender_email:
        msg["From"] = sender_email
    msg["To"] = draft.recipient_email or ""
    msg["X-Unsent"] = "1"
    msg.set_content(draft.body)
    eml_path.write_bytes(msg.as_bytes())

    return md_path, eml_path
