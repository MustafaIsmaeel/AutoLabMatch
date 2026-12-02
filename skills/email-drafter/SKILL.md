---
name: email-drafter
description: Draft and verify concise, strictly fact-checked academic cold emails and polite 10-day follow-ups grounded in a professor's real discovered papers and a student's verified CV. Never auto-sends.
---

# Grounded Academic Cold-Email Drafter Skill

Use this skill when the user already has discovered/ranked labs (`workspace/ranked_labs.json`) and wants polished, human-sounding outreach drafts with zero hallucinated citations.

## Workflow

1. Read `workspace/ranked_labs.json` and `workspace/student_profile.json` (plus any CV file the user provided).
2. Read `../autolabmatch/references/email-rubric.md` for tone, word-count limits (130–195 words), and banned clichés.
3. For each selected professor:
   - Pick the single most relevant verified anchor paper from `anchor_papers`.
   - Read its actual abstract carefully—extract a concrete method, benchmark, or open question rather than vague praise.
   - Draft the initial email + a 3-sentence 10-day follow-up.
   - Write the review sheet to `workspace/drafts/<slug>.md` (or run `autolabmatch draft` if the user configured an LLM provider in `.env`).
4. Run the mandatory verifier on every draft:
   ```bash
   autolabmatch verify \
     --draft workspace/drafts/<slug>.md \
     --ranked workspace/ranked_labs.json \
     --professor-id <PROF_ID>
   ```
5. Fix any flagged issues until `autolabmatch verify` passes cleanly. Never send emails automatically.
