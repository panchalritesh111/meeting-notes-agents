# Meeting Notes Agent v2

Turn plain-text meeting notes into a structured, creative summary —
decisions, prioritized action items, open questions, risk flags, a
meeting health score, owner workload, and a ready-to-send follow-up
email draft. Optional AI layer adds an executive summary, hidden
risks, team-energy read, and a suggested next agenda.

## Run it
```bash
python3 meeting_notes.py examples/sample_notes.md
python3 meeting_notes.py your_notes.md --out summary.md
```

## AI mode (creative layer)
Works with any OpenAI-compatible model — including a **local
Inkling 2 Mini** through Ollama, so notes never leave your machine:

```bash
ollama run inkling-2-mini          # local model, one-time ~20GB
python3 meeting_notes.py notes.md --ai
```

Or a hosted API:
```bash
AI_API_KEY=... AI_BASE_URL=https://api.openai.com/v1 AI_MODEL=gpt-4o-mini \
  python3 meeting_notes.py notes.md --ai
```
If no model is reachable, it falls back to the rule-based summary and
says so. The AI is instructed to use only facts in the notes.

## What's new in v2
- **Meeting health score (0–100)** — decisions, owned/dated actions, open questions
- **Action priorities** — High/Medium/Low from urgency words + due-date distance
- **Risk flags** — blocked/delay/budget signals, unowned or undated actions
- **Owner workload** — who carries how many actions
- **Follow-up email draft** — copy, paste, send
- **AI creative layer** — executive summary, hidden risks, next agenda

## How it classifies lines
- `DECISION:` / `AGREED:` / `APPROVED:` → Decisions
- `ACTION:` / `TODO:` / `FOLLOW UP:`, or `Name will ...` → Action items;
  `@name` sets the owner and `by YYYY-MM-DD` sets the due date
- `QUESTION:` or a line ending in `?` → Open questions
- Everything else is kept under Notes — nothing is silently dropped

## Honest limits
- Base classification is transparent keyword/marker rules; unmarked
  action items phrased unusually land in Notes for a human to spot.
- It summarizes notes you wrote; it does not transcribe audio or invent
  decisions that are not in the text.

## Project context
Part of an AI + business + automation project series (agentic tools for
small businesses). Sample data is fictional and for demonstration only.
