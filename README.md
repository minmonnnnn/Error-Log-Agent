# Incident Logger Assistant

A small agentic AI tool that helps maintenance engineers turn raw manufacturing machine error logs into structured incident records, and builds a searchable knowledge base for future fault diagnosis.

Inspired by the problem of limited fault-resolution documentation in high-volume manufacturing plants: logs and error data are available, but resolutions are rarely written down, so the same faults get re-diagnosed from scratch.

> **Scope:** This is a mini-project designed to be completed in **30 to 60 minutes**. Keep it simple. Do not over-engineer.

---

## 🤖 INSTRUCTIONS FOR THE AI AGENT (READ THIS FIRST)

You are helping the user build this project. Read this entire README carefully before doing anything. Then follow these rules.

### Working protocol: explain before you act

1. **Summarise first.** After reading this README, reply with a short summary of your understanding of the project (3 to 6 sentences) and list any questions or ambiguities. Do not write or change any file yet.
2. **Explain before every task.** Before you implement anything (creating a file, writing code, installing a package, running a command), tell the user:
   - **What** you are about to do
   - **Why** it is needed
   - **Which files** you will create or change
3. **Wait for approval.** After explaining, wait for the user to say "go ahead" (or similar) before executing. If the user has said "proceed with all steps" for a phase, you may continue within that phase, but still give a one-line explanation before each step.
4. **Work in small steps.** Follow the phases below in order. After each phase, summarise what changed and how the user can test it.
5. **Never do these without explicit permission:**
   - Run `git push`, `git commit`, or create or modify a remote repository
   - Install global packages or change system settings
   - Delete files
   - Print, log or commit secrets (API keys, tokens)
6. **Keep it simple.** Prefer the simplest approach that meets the requirements. If you think something is out of scope or would take too long, say so instead of building it.
7. **Be honest.** If something fails or you are unsure, say so clearly. Do not fabricate results or claim tests passed when you have not run them.

---

## Project overview

**Problem:** In manufacturing plants, unexpected machine downtime hurts throughput. Error data exists, but fault resolutions are poorly documented, making troubleshooting slow and knowledge hard to reuse.

**Solution:** A web app where an engineer:

1. Pastes a raw machine error log (or picks a sample).
2. An LLM-based agent extracts a **structured diagnostic summary**.
3. If key information is missing, the agent **asks follow-up questions**.
4. The completed record is **saved to a knowledge base**.
5. The engineer can **search past incidents**, and the agent surfaces **similar past incidents** for new logs.

---

## Features (MVP)

| # | Feature | Description |
|---|---------|-------------|
| 1 | Log input | Text area to paste a log, plus a dropdown of sample logs |
| 2 | Structured extraction | LLM converts the log into the JSON schema below |
| 3 | Follow-up questions | Agent asks for missing fields (e.g. "What fix did you try?") |
| 4 | Save to knowledge base | Persist records in a local JSON file (or SQLite) |
| 5 | Search and browse | Filter past incidents by keyword, machine and severity |
| 6 | Similar incident hint | For a new log, show the most similar past incident(s) |
| 7 | Guardrails | Validate LLM output against the schema; flag low-confidence results for human review |

**Stretch goals (only if time allows):** severity chart, CSV export, unit tests.

---

## Tech stack

- **Language:** Python 3.10+
- **UI:** [Streamlit](https://streamlit.io/)
- **LLM:** Anthropic Claude API (`anthropic` Python SDK)
- **Validation:** `pydantic`
- **Storage:** JSON file (`data/incidents.json`) or SQLite
- **Config:** `python-dotenv` for environment variables

### Mock mode (important)

The app must work **without an API key**. If `ANTHROPIC_API_KEY` is not set, the extraction function returns a realistic **mock response** so the UI can be developed and demoed. Show a visible "Mock mode" notice in the UI when this is active.

---

## Incident record schema

```json
{
  "id": "INC-0001",
  "timestamp": "2026-01-15T08:42:00",
  "machine": "Conveyor Motor M3",
  "line": "Line 3",
  "error_code": "E-OC-204",
  "severity": "low | medium | high | critical",
  "summary": "One or two sentence plain-language summary of the incident.",
  "probable_cause": "Most likely root cause based on the log.",
  "suggested_fix": "Recommended troubleshooting or resolution steps.",
  "actions_taken": "What the engineer already tried (may be asked as a follow-up).",
  "resolution_status": "open | resolved",
  "confidence": "low | medium | high",
  "missing_info": ["list of fields the agent could not determine"],
  "raw_log": "original pasted log text"
}
```

Define this as a Pydantic model so output can be validated.

---

## Agent behaviour (the app's own "agentic" logic)

The in-app agent follows this flow:

1. **Understand:** Read the log and extract the fields above.
2. **Check completeness:** If `missing_info` is not empty, or `confidence` is `low`, ask the engineer targeted follow-up questions in the UI (maximum 3).
3. **Diagnose:** Combine the log and the engineer's answers into the final record.
4. **Check the knowledge base:** Look for similar past incidents (same error code or machine, or keyword overlap) and show them.
5. **Guardrails:**
   - The output must pass schema validation. If not, retry once, then show an error.
   - Never invent an error code or machine name that does not appear in the log. Use `"unknown"` instead.
   - If confidence is low, show a clear "Needs human review" badge.
6. **Save:** Only save after the engineer confirms.

---

## Suggested project structure

```
incident-logger-assistant/
├── README.md
├── requirements.txt
├── .env.example          # contains ANTHROPIC_API_KEY=your_key_here
├── .gitignore            # must include .env, __pycache__/, venv/
├── app.py                # Streamlit UI entry point
├── src/
│   ├── schema.py         # Pydantic models
│   ├── agent.py          # LLM extraction, follow-ups, mock mode
│   ├── knowledge_base.py # save, load, search, similarity
│   └── prompts.py        # system prompt and templates
├── data/
│   ├── sample_logs/      # 5 to 10 fake sample logs (.txt)
│   └── incidents.json    # knowledge base (starts as an empty list)
└── tests/                # optional
```

---

## Implementation plan

Follow these phases in order. **Explain before each step, and pause for approval** (see the protocol above).

### Phase 0: Setup (about 5 min)
- Create the folder structure, `requirements.txt`, `.gitignore` and `.env.example`.
- Set up a virtual environment and install dependencies.

### Phase 1: Data and schema (about 10 min)
- Create `src/schema.py` with the Pydantic model.
- Create 5 to 10 realistic **fake** sample logs in `data/sample_logs/` (e.g. motor overcurrent, sensor timeout, pneumatic pressure drop, PLC communication error, temperature overheat). Use no real company data.

### Phase 2: Agent logic (about 20 min)
- Write the prompts in `src/prompts.py`.
- Implement `src/agent.py`: `extract_incident(log_text)` returns a validated record, with mock mode and a retry on invalid output.
- Implement follow-up question generation from `missing_info`.

### Phase 3: Knowledge base (about 10 min)
- Implement `src/knowledge_base.py`: `save_incident`, `load_incidents`, `search_incidents(query, filters)` and `find_similar(record)`. Simple keyword or error-code matching is enough.

### Phase 4: UI (about 15 min)
- Build `app.py` with Streamlit tabs:
  - **New Incident:** input, extract, follow-ups, review, save
  - **Knowledge Base:** search and filter table, expandable details
- Show badges for severity, confidence and "Needs human review", and the mock-mode notice.

### Phase 5: Test and polish (about 5 min)
- Run the app and test with every sample log.
- Update the "How to run" section below if anything changed.

---

## How to run

```bash
# 1. Get the project and enter its folder
git clone <your-repo-url>
cd <project-folder>

# 2. Create a virtual environment (Python 3.10+)
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. (Optional) add your API key; without it, the app runs in mock mode
cp .env.example .env            # Windows: copy .env.example .env
# edit .env and set ANTHROPIC_API_KEY

# 5. Start the app (opens at http://localhost:8501)
python -m streamlit run app.py
```

**Windows notes**
- If `python` opens the Microsoft Store, use the `py` launcher instead: `py -m venv venv`.
- Use `python -m streamlit run app.py` (as above) rather than `streamlit run app.py`. On some machines, Application Control policies block the `streamlit.exe` launcher but allow `python.exe`.

**Mock mode:** with no API key (or the placeholder `your_key_here`), the app shows a "Mock mode" banner and returns canned demo results. Records are saved to `data/incidents.json`.

---

## Git and GitHub guidelines

- Use clear, small commits (e.g. `Add Pydantic schema`, `Implement mock extraction`).
- **Never commit `.env` or any API key.** Confirm `.gitignore` covers it before the first commit.
- Sample data must be fully fictional.
- **The agent must ask the user before running `git commit` or `git push`.** The user will create the GitHub repository and decide when to push.

---

## Definition of done

- [ ] App runs locally with `streamlit run app.py`
- [ ] Works in mock mode (no API key) and with a real key
- [ ] A pasted log produces a validated structured record
- [ ] Follow-up questions appear when information is missing
- [ ] Records save to and load from the knowledge base
- [ ] Search and filter work; similar incidents are shown for new logs
- [ ] Low-confidence results are flagged for human review
- [ ] No secrets committed; README "How to run" is accurate

---

## Notes

This is an educational mini-project. It is not connected to real plant systems, and its output should not be used for real safety-critical decisions without review by a qualified engineer.
