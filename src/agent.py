"""Agent logic: extraction, guardrails, follow-up questions, mock mode."""
import json
import os
import re

from dotenv import load_dotenv
from pydantic import ValidationError

from src.prompts import (
    EXTRACT_TEMPLATE,
    FINALIZE_TEMPLATE,
    RETRY_TEMPLATE,
    SYSTEM_PROMPT,
)
from src.schema import Confidence, Incident

load_dotenv()

MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 1500
MAX_FOLLOWUPS = 3


class ExtractionError(Exception):
    """Raised when the LLM output cannot be turned into a valid Incident."""


def is_mock_mode() -> bool:
    key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    return not key or key == "your_key_here"


# ---------------------------------------------------------------- real LLM

def _call_llm(messages: list[dict]) -> str:
    import anthropic  # imported here so mock mode never needs a client

    client = anthropic.Anthropic()
    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        messages=messages,
    )
    return "".join(b.text for b in response.content if b.type == "text")


def _parse_incident(text: str) -> Incident:
    """Parse the model's reply into a validated Incident."""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON object found in reply")
    return Incident.model_validate(json.loads(text[start : end + 1]))


def _llm_extract(user_prompt: str) -> Incident:
    """Call the LLM; on invalid output retry once, then raise."""
    messages = [{"role": "user", "content": user_prompt}]
    reply = _call_llm(messages)
    try:
        return _parse_incident(reply)
    except (ValueError, ValidationError) as first_error:
        messages += [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": RETRY_TEMPLATE.format(error=first_error)},
        ]
        reply = _call_llm(messages)
        try:
            return _parse_incident(reply)
        except (ValueError, ValidationError) as second_error:
            raise ExtractionError(
                f"The model returned invalid output twice: {second_error}"
            ) from second_error


# -------------------------------------------------------------- guardrails

def apply_guardrails(incident: Incident, source_text: str) -> Incident:
    """Never keep a machine name or error code that is not in the source text."""
    haystack = source_text.lower()
    for field in ("machine", "error_code"):
        value = getattr(incident, field)
        if value.lower() != "unknown" and value.lower() not in haystack:
            setattr(incident, field, "unknown")
            if field not in incident.missing_info:
                incident.missing_info.append(field)
    return incident


# --------------------------------------------------------------- mock mode

_CODE_RE = re.compile(r"\bE-[A-Z]+-\d+\b")
_BRACKET_RE = re.compile(r"\[([^\]]+)\]")
_TIME_RE = re.compile(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}:\d{2})")

# keyed by the middle part of the error code, e.g. E-OC-204 -> "OC"
_MOCK_RULES = {
    "OC": dict(
        severity="high",
        summary="The motor drew more current than its rating and the drive tripped, stopping the conveyor.",
        probable_cause="Mechanical overload or jam on the conveyor, or a failing motor or bearing.",
        suggested_fix="Lock out the motor, check the conveyor for jams and the bearings for seizure, measure winding insulation, then reset the drive.",
    ),
    "SNS": dict(
        severity="medium",
        summary="A sensor stopped responding in time, so the machine could not confirm part presence and aborted the cycle.",
        probable_cause="Loose or damaged sensor cable or connector, or a failing sensor.",
        suggested_fix="Inspect the sensor cable and connector, clean the lens, check its power supply, and replace the sensor if the timeouts continue.",
    ),
    "PNE": dict(
        severity="high",
        summary="Air pressure fell below the minimum and a clamp cylinder did not reach position, inhibiting the press cycle.",
        probable_cause="Air leak (hissing was reported near the manifold) or a supply or regulator problem.",
        suggested_fix="Check the manifold and fittings for leaks, verify the compressor and regulator output, then retest the cylinder.",
    ),
    "COM": dict(
        severity="high",
        summary="The PLC lost communication with a remote I/O rack and outputs went to a safe state; the fault recurred after the link recovered.",
        probable_cause="Intermittent network link, likely a faulty cable, connector or switch port.",
        suggested_fix="Inspect the cable and connectors on the affected switch port, check switch logs, and swap the cable or port.",
    ),
    "TMP": dict(
        severity="critical",
        summary="A heating zone overheated past its limit, heaters shut off and the conveyor halted with boards inside.",
        probable_cause="Cooling fan failure (fan current reads 0 A) or a stuck heater control output.",
        suggested_fix="Safely remove the boards, check the fan, its fuse and power, test the heater controller, then recheck the zone temperature.",
    ),
}


def _mock_extract(log_text: str) -> Incident:
    code_match = _CODE_RE.search(log_text)
    brackets = _BRACKET_RE.findall(log_text)
    time_match = _TIME_RE.search(log_text)

    error_code = code_match.group(0) if code_match else "unknown"
    line = brackets[0].title().replace("Line", "Line ") if len(brackets) > 0 else "unknown"
    machine = brackets[1] if len(brackets) > 1 else "unknown"
    timestamp = f"{time_match.group(1)}T{time_match.group(2)}" if time_match else "unknown"

    rule = _MOCK_RULES.get(error_code.split("-")[1]) if code_match else None
    if rule:
        return Incident(
            timestamp=timestamp, machine=machine, line=line, error_code=error_code,
            confidence=Confidence.high, missing_info=[], raw_log=log_text, **rule,
        )
    # Unrecognised or vague log: low confidence and things missing
    missing = [f for f, v in [("machine", machine), ("line", line), ("error_code", error_code)] if v == "unknown"]
    return Incident(
        timestamp=timestamp, machine=machine, line=line, error_code=error_code,
        severity="medium",
        summary="The machine stopped repeatedly and showed a generic fault. There is not enough detail to identify the cause.",
        probable_cause="Unknown. The log does not identify the machine, fault code or failing component.",
        suggested_fix="Record the exact fault code shown on the display, identify the machine, and check recent changes or alarms.",
        confidence=Confidence.low, missing_info=missing, raw_log=log_text,
    )


# ------------------------------------------------------------- public API

def extract_incident(log_text: str) -> Incident:
    """Turn a raw log into a validated Incident (mock record if no API key)."""
    if is_mock_mode():
        incident = _mock_extract(log_text)
    else:
        incident = _llm_extract(EXTRACT_TEMPLATE.format(log_text=log_text))
    incident.raw_log = log_text
    return apply_guardrails(incident, log_text)


_FIELD_QUESTIONS = {
    "machine": "Which machine did this happen on?",
    "line": "Which production line is it on?",
    "error_code": "What exact error or fault code is shown on the machine?",
    "timestamp": "When did this happen (date and time)?",
    "actions_taken": "What have you already tried to fix it?",
}


def generate_followups(incident: Incident) -> list[str]:
    """Up to 3 targeted questions; empty if the record looks complete."""
    if not incident.missing_info and incident.confidence != Confidence.low:
        return []
    questions = []
    for field in incident.missing_info:
        questions.append(_FIELD_QUESTIONS.get(field, f"Can you provide the {field.replace('_', ' ')}?"))
    if not incident.actions_taken:
        questions.append(_FIELD_QUESTIONS["actions_taken"])
    if not questions:  # low confidence but nothing specific missing
        questions.append("Can you describe what you saw just before the fault?")
    # de-duplicate, keep order, cap at 3
    return list(dict.fromkeys(questions))[:MAX_FOLLOWUPS]


def finalize_incident(incident: Incident, answers: dict[str, str]) -> Incident:
    """Combine the log and the engineer's answers into the final record."""
    answers = {q: a.strip() for q, a in answers.items() if a and a.strip()}
    if not answers:
        return incident

    if is_mock_mode():
        # The mock cannot interpret free text; record the answers faithfully.
        final = incident.model_copy(deep=True)
        by_question = {q: f for f, q in _FIELD_QUESTIONS.items()}
        for question, answer in answers.items():
            field = by_question.get(question)
            if field:
                setattr(final, field, answer)
        final.missing_info = [f for f in final.missing_info if getattr(final, f, "unknown") == "unknown"]
        if final.confidence == Confidence.low:
            final.confidence = Confidence.medium
        return final

    answers_text = "\n".join(f"Q: {q}\nA: {a}" for q, a in answers.items())
    final = _llm_extract(
        FINALIZE_TEMPLATE.format(log_text=incident.raw_log, answers_text=answers_text)
    )
    final.raw_log = incident.raw_log
    return apply_guardrails(final, incident.raw_log + "\n" + answers_text)
