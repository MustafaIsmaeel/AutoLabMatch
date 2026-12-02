---
name: lab-discovery
description: Discover active university professors (Principal Investigators) and their latest papers across OpenAlex, Semantic Scholar, and arXiv, deduplicate results, and rank them against a student's research profile.
---

# Lab Discovery Skill

Use this skill when the user wants to find active academic research labs and recent papers in a specific topic area—even before drafting any outreach emails.

## Workflow

1. Clarify the user's research topic(s), earliest publication year (default: last 2–3 years), and any institution/country filters.
2. Run `autolabmatch discover`:
   ```bash
   autolabmatch discover "<query>" \
     --since 2024 \
     --limit 25 \
     --sources openalex,semantic_scholar,arxiv \
     --out workspace/discovered_labs.json \
     --json
   ```
3. If the user has a `student_profile.json` (or shares their interests/CV), run `autolabmatch rank`:
   ```bash
   autolabmatch rank \
     --labs workspace/discovered_labs.json \
     --profile workspace/student_profile.json \
     --top 15 \
     --out workspace/ranked_labs.json \
     --tracker workspace/outreach_tracker.json
   ```
4. Summarize the top 8–12 labs clearly:
   - Professor name, institution, country, and PI confidence
   - Explainable fit score and matched research terms
   - 1–2 recent verified papers (title, year, venue, and link)
   - Remind the user to check each PI's official lab page for recruiting notices and verified email addresses.
