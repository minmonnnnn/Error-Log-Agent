# Incident Logger Assistant

A small web app that helps maintenance engineers turn raw manufacturing machine error logs into structured incident records.

An engineer pastes a machine error log, or picks a sample. An AI agent (Claude) extracts the machine, error code, severity, summary, probable cause and suggested fix. If key details are missing, it asks a few follow-up questions. Low-confidence results are flagged for human review. Once the engineer confirms, the incident is saved to a searchable knowledge base, and similar past incidents are shown for new logs so fixes can be reused.

Without an API key, the app runs in mock mode with canned demo results.

Built with Python, Streamlit, Pydantic and the Anthropic API. This is an educational project, not for safety-critical decisions.
