# AutoLabMatch

> **Open-source academic research lab discovery, paper matching, and strictly fact-checked cold-email outreach for students & prospective PhD applicants.**

Finding an undergraduate research position, summer research internship, or PhD advisor shouldn't require insider connections or 80 hours of manual copy-pasting. **AutoLabMatch** discovers active Principal Investigators (PIs) and their latest papers across **OpenAlex**, **Semantic Scholar**, and **arXiv**, explains why each lab fits your background, drafts concise cold emails grounded *strictly* in real papers, verifies zero hallucinated citations, and tracks your outreach in Excel/CSV—**always human-in-the-loop (never auto-sends).**

---

## Why AutoLabMatch?

| Feature | How AutoLabMatch Helps |
|---|---|
| **Multi-Source PI & Paper Discovery** | Queries **OpenAlex**, **Semantic Scholar**, and **arXiv** (zero API keys required), identifies likely PIs (corresponding/senior authors + publication record), and deduplicates papers across sources. |
| **Explainable Lab Fit Scoring** | Ranks labs (`0–100`) with transparent sub-scores (topic/method overlap, 2024–2026 recency, active lab signals, target institution/country preferences, open-access PDFs) and picks top anchor papers. |
| **Provider-Agnostic AI Drafting** | Works with **Gemini**, **OpenAI**, **Anthropic Claude**, **free local Ollama**, **zero-API-key Offline Templates**, or **natively inside AI coding agents** (Antigravity, Claude Code, Codex, Cursor). |
| **Hallucination & Anti-Slop Verifier** | Audits every draft against discovered paper metadata to catch invented titles/years, overly long walls of text, and AI clichés (*"I hope this email finds you well"*, *"delve into"*, *"cutting-edge"*). |
| **Draft-Only Safety + Etiquette Guardrails** | Saves editable `.md` review sheets and unsent `.eml` draft files (`X-Unsent: 1`). Automatically warns if you exceed **2 professors per institution per week**. |
| **Zero-Dependency Core + Excel Tracker** | Runs on pure Python 3.10+ with zero mandatory `pip` packages—and still generates formatted `outreach_tracker.xlsx`, `.csv`, and `.json` with 10-day follow-up reminders. |

---

## Architecture

```text
  Student Profile + CV (.json / .md / .pdf)
                    │
                    ▼
   ┌──────────────────────────────────────────┐
   │  Multi-Source Academic Discovery Engine  │
   │   OpenAlex  •  Semantic Scholar  • arXiv │
   │   (disk-cached, deduplicated, PI-scored) │
   └────────────────────┬─────────────────────┘
                        │
                        ▼
   ┌──────────────────────────────────────────┐
   │       Explainable Lab Fit Scorer         │
   │  Topic overlap • Recency • Anchor Papers │
   └────────────────────┬─────────────────────┘
                        │
        ┌───────────────┴────────────────┐
        ▼                                ▼
  Grounded Draft Engine          Outreach Tracker
  (Gemini/OpenAI/Claude/         (.json + .csv +
   Ollama/Offline/Agent)          formatted .xlsx)
        │
        ▼
  Citation & Anti-Slop Verifier
        │
        ▼
  Human-Review .md + Unsent .eml Drafts (Never Auto-Sent)
```

---

## Quickstart (CLI Mode)

### 1. Clone & Install

```bash
git clone https://github.com/MustafaIsmaeel/AutoLabMatch.git
cd AutoLabMatch

# Editable install (zero required external dependencies!)
pip install -e .

# Optional: add PDF CV parsing support
pip install -e ".[pdf]"
```

*(You can also run directly without installing via `PYTHONPATH=src python3 -m autolabmatch ...`.)*

### 2. Initialize Your Workspace

```bash
autolabmatch init --dir workspace
```

Edit `workspace/student_profile.json` with your real research interests, technical skills, projects, and links.

### 3. Discover & Rank Active Research Labs (Zero API Keys Required)

```bash
autolabmatch discover "robot manipulation sim-to-real transfer" \
  --since 2024 \
  --limit 20 \
  --country US \
  --profile workspace/student_profile.json \
  --tracker workspace/outreach_tracker.json
```

This creates:
- `workspace/discovered_labs.json` — deduplicated professors & recent papers
- `workspace/ranked_labs.json` — explainable 0–100 fit scores & top anchor papers
- `workspace/outreach_tracker.xlsx` & `.csv` — ready-to-open spreadsheet tracker

### 4. Draft & Verify Grounded Cold Emails

Copy `.env.example` to `.env` and configure your preferred provider (or skip `.env` to use `--provider offline` or an AI coding agent):

```bash
autolabmatch draft \
  --ranked workspace/ranked_labs.json \
  --profile workspace/student_profile.json \
  --top 3 \
  --out-dir workspace/drafts \
  --tracker workspace/outreach_tracker.json
```

Each lab gets:
- `workspace/drafts/<professor>.md` — review sheet with verified paper links, verification audit, initial email, and 10-day polite follow-up
- `workspace/drafts/<professor>.eml` — unsent draft you can open in Apple Mail, Outlook, or Thunderbird, attach your CV, edit, and send yourself

### 5. Re-Verify After Your Edits & Track Follow-Ups

```bash
# Re-run citation & anti-slop check after editing
autolabmatch verify \
  --draft workspace/drafts/prof-name.md \
  --ranked workspace/ranked_labs.json \
  --professor-id oa:A123456789

# Record when you manually send an email (auto-schedules a 10-day follow-up)
autolabmatch tracker --mark oa:A123456789 sent --email prof@university.edu

# Check who is due for a polite follow-up today
autolabmatch tracker --due
```

---

## Quickstart (AI Agent Skills Mode — Zero API Keys!)

`AutoLabMatch` ships with a ready-to-use **Agent Skills Pack** in [`skills/`](skills/) compatible with **Antigravity**, **Claude Code**, **Codex**, and **Cursor**:

- [`skills/autolabmatch/SKILL.md`](skills/autolabmatch/SKILL.md) — full end-to-end discovery, ranking, drafting, verification, and tracking workflow
- [`skills/lab-discovery/SKILL.md`](skills/lab-discovery/SKILL.md) — focused multi-source PI & recent paper discovery
- [`skills/email-drafter/SKILL.md`](skills/email-drafter/SKILL.md) — agent-native grounded cold-email drafting + citation verification
- [`skills/autolabmatch/references/email-rubric.md`](skills/autolabmatch/references/email-rubric.md) — 150-word academic cold-email rubric & banned clichés
- [`skills/autolabmatch/references/etiquette.md`](skills/autolabmatch/references/etiquette.md) — academic outreach ethics, timing, and throttling

Point your agent at `skills/` and ask:
> *"Use AutoLabMatch to find 15 labs working on protein folding diffusion models since 2024, rank them against `workspace/student_profile.json`, and draft verified cold emails for my top 3 picks."*

---

## Supported AI Providers (`.env`)

| Provider | `AUTOLABMATCH_LLM_PROVIDER` | Required Env Var | Default Model |
|---|---|---|---|
| **Google Gemini** | `gemini` | `GEMINI_API_KEY` | `gemini-2.5-flash` |
| **OpenAI** | `openai` | `OPENAI_API_KEY` | `gpt-4o-mini` |
| **Anthropic Claude** | `anthropic` | `ANTHROPIC_API_KEY` | `claude-3-5-sonnet-latest` |
| **Local Ollama (Free)** | `ollama` | `OLLAMA_BASE_URL` | `llama3.1` |
| **Offline Templates (Free)** | `offline` | *(none)* | `deterministic-template` |

For faster OpenAlex API responses, optionally set `OPENALEX_EMAIL=you@university.edu` in `.env` (OpenAlex polite pool).

---

## Academic Outreach Ethics

AutoLabMatch is built to **help genuine students connect with mentors—never to spam faculty**:
- **Never auto-sends:** Every email requires human review, manual attachment of your CV, and manual sending.
- **Per-institution throttling:** Warns and pauses if you draft/contact more than 2 professors at the same university in a 7-day window.
- **Check lab pages first:** Always inspect a professor's homepage for prospective-student instructions or required subject tags before hitting send.
- **No fabricated claims:** Every paper citation is audited against real scholarly API responses.

---

## Running Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## License

MIT License — see [`LICENSE`](LICENSE). Contributions welcome (see [`CONTRIBUTING.md`](CONTRIBUTING.md))!
