# Contributing to AutoLabMatch

Thank you for helping make academic research opportunities more accessible!

## Core Principles

1. **Human-in-the-loop always**: Never add auto-sending, spam scraping, or CAPTCHA bypassing. Professors receive hundreds of emails—every outreach message must be reviewed and sent by the student.
2. **Zero hallucinated citations**: Any feature that summarizes papers or drafts outreach must cite only verified metadata from scholarly APIs (OpenAlex, Semantic Scholar, arXiv, PubMed, Crossref, DBLP).
3. **Minimal friction**: Keep the core runtime dependency-free on standard Python 3.10+ so any student can run it immediately.

## Ideas for Contributions

- Additional scholarly sources (PubMed for biomedical labs, DBLP for CS, INSPIRE-HEP for physics, Crossref)
- Faculty directory / lab page link resolvers
- Additional discipline-specific cold-email templates (wet lab biology, humanities, economics, clinical research)
- Translations of the student guide and AI agent skills for non-native English applicants

## Running Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Or with `pytest`:

```bash
pip install -e ".[dev]"
pytest -v
```
