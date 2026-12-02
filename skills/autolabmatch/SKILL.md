---
name: autolabmatch
description: End-to-end academic research lab discovery, fit scoring, grounded cold-email drafting, citation verification, and outreach tracking for students applying to undergraduate research, master's labs, or PhD programs. Use when a student wants to find active professors publishing in their topic, summarize recent papers, draft tailored non-generic outreach emails grounded strictly in real papers and their CV, or manage lab follow-ups.
---

# AutoLabMatch: End-to-End Research Lab Outreach Workflow

Help students discover active Principal Investigators (PIs), evaluate real research fit from recent papers, and produce concise, strictly fact-checked cold-email drafts—while enforcing **human-in-the-loop review** (never auto-send).

## Non-Negotiable Rules

1. **Zero Hallucinated Citations:** Only cite paper titles, years, venues, and findings present in verified output from `autolabmatch discover` (OpenAlex, Semantic Scholar, arXiv) or a paper PDF the user provides.
2. **Zero Fabricated Credentials:** Only reference skills, projects, metrics, and links explicitly present in the student's profile or CV.
3. **Human Reviews & Sends:** Save drafts as `.md` and unsent `.eml` files only. Never auto-send emails or blast bulk outreach.
4. **Respect Academic Etiquette:** Keep emails concise (130–200 words), avoid AI clichés (see `references/email-rubric.md`), and respect the per-institution weekly limit (max 2 PIs per university per week; see `references/etiquette.md`).

## Step-by-Step Procedure

### 1. Initialize or Load the Student Profile
- If the user does not have a profile yet, run:
  ```bash
  autolabmatch init --dir workspace
  ```
- Ask the user for (or extract from their CV): degree level, affiliation, target role & term, 3–5 specific research topics, technical skills, 1–3 concrete projects with outcomes, and optional target institutions/countries.
- Save the verified profile to `workspace/student_profile.json`.

### 2. Discover Active Professors & Recent Papers
- Run multi-source discovery (works with zero API keys):
  ```bash
  autolabmatch discover "<specific topic keywords>" \
    --since 2024 \
    --limit 25 \
    --profile workspace/student_profile.json \
    --out workspace/discovered_labs.json \
    --tracker workspace/outreach_tracker.json
  ```
- Optional filters: `--country US`, `--institution "University"`, `--sources openalex,semantic_scholar,arxiv`, `--min-pi-confidence 0.55`.
- Present a concise shortlist table to the user showing: Professor, Institution, Fit Score, PI Confidence, Matched Terms, and Top 1–2 Recent Papers.
- Ask the user which 3–5 labs they want to prioritize before drafting.

### 3. Draft Grounded Cold Emails (Agent-Native or CLI)
- **Option A — Agent-Native (Zero API Key Needed):**
  1. Read `workspace/ranked_labs.json` for each selected professor's anchor paper abstracts and URLs.
  2. Read `references/email-rubric.md` before writing.
  3. Draft a 130–195 word email + a 50–80 word polite 10-day follow-up grounded strictly in ONE anchor paper and ONE concrete student project.
  4. Save to `workspace/drafts/<professor-slug>.md` using the review-sheet format.
- **Option B — Provider-Agnostic CLI:**
  ```bash
  autolabmatch draft \
    --ranked workspace/ranked_labs.json \
    --profile workspace/student_profile.json \
    --professor-id <PROF_ID> \
    --out-dir workspace/drafts \
    --tracker workspace/outreach_tracker.json
  ```

### 4. Mandatory Verification Pass
- Run the citation and anti-slop auditor on every draft before handing it to the user:
  ```bash
  autolabmatch verify \
    --draft workspace/drafts/<slug>.md \
    --ranked workspace/ranked_labs.json \
    --professor-id <PROF_ID>
  ```
- If verification reports any unverified claim, banned cliché, or missing paper reference, revise the draft and re-run `verify` until it passes.

### 5. Track & Manage Follow-Ups
- Point the user to `workspace/outreach_tracker.xlsx` (and `.csv`) plus the `.eml` draft files.
- When the user confirms they sent an email, record it so a 10-day follow-up reminder is scheduled automatically:
  ```bash
  autolabmatch tracker --mark <PROF_ID> sent --email prof@university.edu
  ```
- To check who is due for a polite follow-up:
  ```bash
  autolabmatch tracker --due
  ```
