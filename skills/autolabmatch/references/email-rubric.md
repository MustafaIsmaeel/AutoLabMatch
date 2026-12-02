# Academic Cold-Email Rubric (Anti-Slop Standard)

Busy professors receive 50–200 emails per day and frequently triage them on their phone. A great research outreach email is short, specific, respectful of their time, and immediately signals genuine technical engagement.

## Ideal Anatomy (130–195 Words Total)

1. **Subject Line (6–10 words):** Clear, searchable, zero clickbait.
   - Good: `Undergraduate Summer 2027 Inquiry — Sim-to-Real Robot Manipulation`
   - Good: `Prospective PhD Applicant (Fall 2027) — Tactile Policy Learning`
   - Bad: `Passionate student seeking opportunity in your amazing lab!`

2. **Paragraph 1 — Who you are & why now (1–2 sentences):**
   - State your degree, university, target role, and timeframe clearly.

3. **Paragraph 2 — Grounded Paper Connection (2–3 sentences):**
   - Cite **one specific recent paper** by exact title and year.
   - Show you actually read the abstract/method: point to a concrete design choice, assumption, or limitation, and connect it to an idea or question you have.
   - **Never** summarize their entire biography or praise their lab with empty adjectives.

4. **Paragraph 3 — Concrete Proof of Skill (1–2 sentences):**
   - Name ONE concrete project, repo, or paper you built with a verifiable outcome or tool stack.
   - Mention that your 1-page CV is attached (plus GitHub/Google Scholar link if relevant).

5. **Paragraph 4 — Low-Friction Ask (1 sentence):**
   - Ask a yes/no or easy-to-delegate question:
     *"Are you planning to take on a summer research student for 2027, and if so, would you have 15 minutes for a quick chat or prefer that I connect with a PhD student in your group?"*

## Banned AI Clichés

Never include any of the following:
- "I hope this email finds you well" / "I hope you are doing well"
- "I am writing to express my keen interest"
- "deeply passionate" / "fascinated by your work"
- "esteemed institution" / "prestigious lab" / "your renowned"
- "cutting-edge" / "groundbreaking" / "delve into" / "synergy" / "tapestry"

## Verification Checklist Before Presenting Any Draft

- [ ] Paper title and publication year match `ranked_labs.json` verbatim.
- [ ] Every skill, metric, and project exists in `student_profile.json` or the user's CV.
- [ ] Word count is between 110 and 210 words.
- [ ] Zero banned clichés.
- [ ] Ends with a concrete, low-friction question.
- [ ] `autolabmatch verify` returns exit code `0` (PASS).
