"""CrewAI healthcare agents.

Three agents:
  1. Intake Analyst          -> structured symptom summary (IntakeOutput)
  2. Diagnosis Assistant     -> preliminary diagnosis JSON (DiagnosisOutput)
  3. Lab Report Analyst      -> updated diagnosis from a test report (LabAnalysisOutput)

If no LLM key is configured (or crewai is not installed, or the LLM call fails
twice), the rule-based mock in mock_ai.py is used, so the app always works.
Every result passes through the emergency safety net in safety.py.

Never log patient data here: only ids, modes and error types.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

from pydantic import BaseModel, ValidationError

from ..config import get_settings
from ..models.schemas import DISCLAIMER, DiagnosisOutput, IntakeOutput, LabAnalysisOutput
from . import mock_ai
from .safety import enforce_emergency

log = logging.getLogger("hst.crew")

SAFETY_RULES = f"""
Rules you must always follow:
- Your output is "{DISCLAIMER}" Never present it as a final diagnosis.
- If the patient mentions chest pain, breathing trouble, stroke signs (face drooping, arm weakness,
  slurred speech), severe bleeding, fainting/seizure or suicidal thoughts, set urgency to "emergency"
  and advise immediate Emergency Room / doctor contact.
- Use simple, clear English. Do not prescribe controlled drugs or exact doses beyond common OTC advice.
- Return ONLY valid JSON, no markdown fences, no extra commentary.
"""


class AIResult(dict):
    """dict with an extra .mode attribute describing which engine produced it."""

    mode: str = "mock"


def _extract_json(raw: str) -> dict:
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.M).strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("No JSON object found")
    return json.loads(raw[start : end + 1])


def _validate(raw: str, model: type[BaseModel]) -> dict:
    return model.model_validate(_extract_json(raw)).model_dump()


def _qa_block(qa: list[dict]) -> str:
    return "\n".join(f"Q{i + 1}: {x['question_text']}\nA{i + 1}: {x['answer_text']}" for i, x in enumerate(qa))


# ---------------------------------------------------------------- CrewAI engine
def _llm():
    from crewai import LLM  # imported lazily: crewai is optional and heavy

    s = get_settings()
    key = s.anthropic_api_key if s.ai_provider == "anthropic" else s.openai_api_key
    return LLM(model=s.resolved_llm_model, api_key=key, max_tokens=4000)


def _agents():
    from crewai import Agent

    llm = _llm()
    intake = Agent(
        role="Intake Analyst",
        goal="Turn a patient's question-and-answer transcript into a precise, structured symptom summary.",
        backstory="An experienced triage nurse who writes clear clinical intake notes.",
        llm=llm, allow_delegation=False, verbose=False,
    )
    diagnosis = Agent(
        role="Diagnosis Assistant",
        goal="Suggest preliminary possible conditions, recommended actions, urgency and whether a lab test is needed.",
        backstory="A careful general physician assistant who always errs on the side of patient safety.",
        llm=llm, allow_delegation=False, verbose=False,
    )
    lab = Agent(
        role="Lab Report Analyst",
        goal="Read lab report text, flag abnormal values and update the preliminary diagnosis.",
        backstory="A clinical pathologist who explains lab results clearly.",
        llm=llm, allow_delegation=False, verbose=False,
    )
    return intake, diagnosis, lab


INTAKE_SCHEMA = '{"symptoms_summary": str, "chief_complaint": str, "duration": str, "severity": str, "red_flags": [str]}'
DIAG_SCHEMA = (
    '{"possible_conditions": [{"name": str, "likelihood": "low"|"moderate"|"high", "rationale": str}], '
    '"diagnosis": str, "recommended_action": str, "urgency": "low"|"medium"|"high"|"emergency", '
    '"test_required": bool, "test_name": str|null (e.g. "Complete Blood Count (CBC)", "Fasting Blood Sugar"), '
    '"test_reason": str|null, "patient_friendly_summary": str}'
)
LAB_SCHEMA = (
    '{"analysis": str, "key_findings": [str], "diagnosis": str, "recommended_action": str, '
    '"urgency": "low"|"medium"|"high"|"emergency", "patient_friendly_summary": str}'
)


def _crew_initial(qa: list[dict], strict_note: str = "") -> tuple[str, str]:
    from crewai import Crew, Process, Task

    intake_agent, diag_agent, _ = _agents()
    t1 = Task(
        description=f"Patient intake transcript:\n{_qa_block(qa)}\n\nWrite a structured symptom summary.{SAFETY_RULES}{strict_note}",
        expected_output=f"JSON object exactly matching: {INTAKE_SCHEMA}",
        agent=intake_agent,
    )
    t2 = Task(
        description=(
            "Using the intake summary, give a preliminary assessment. Decide if a lab test (e.g. CBC, blood sugar) "
            f"is needed before the doctor can decide.{SAFETY_RULES}{strict_note}"
        ),
        expected_output=f"JSON object exactly matching: {DIAG_SCHEMA}",
        agent=diag_agent,
        context=[t1],
    )
    out = Crew(agents=[intake_agent, diag_agent], tasks=[t1, t2], process=Process.sequential, verbose=False).kickoff()
    return out.tasks_output[0].raw, out.tasks_output[1].raw


def _crew_lab(previous: dict, lab_text: str, strict_note: str = "") -> str:
    from crewai import Crew, Process, Task

    _, _, lab_agent = _agents()
    prev = {k: previous.get(k) for k in ("symptoms_summary", "diagnosis", "recommended_action", "urgency", "test_name")}
    t = Task(
        description=(
            f"Previous preliminary report:\n{json.dumps(prev, indent=2)}\n\nUploaded lab report text:\n{lab_text[:12000]}\n\n"
            f"Analyse the report, list key findings with normal/abnormal status, and update the diagnosis.{SAFETY_RULES}{strict_note}"
        ),
        expected_output=f"JSON object exactly matching: {LAB_SCHEMA}",
        agent=lab_agent,
    )
    out = Crew(agents=[lab_agent], tasks=[t], process=Process.sequential, verbose=False).kickoff()
    return out.tasks_output[0].raw


STRICT = "\nIMPORTANT: your previous answer was not valid JSON for the schema. Reply with ONLY the JSON object."


def _crew_available() -> bool:
    if get_settings().ai_provider == "mock":
        return False
    try:
        import crewai  # noqa: F401
    except Exception:
        log.warning("crewai not installed; using mock AI")
        return False
    return True


# ---------------------------------------------------------------- public API
async def run_initial_assessment(qa: list[dict]) -> AIResult:
    """Intake + diagnosis. Returns merged dict with keys from IntakeOutput + DiagnosisOutput."""
    source_text = _qa_block(qa)
    mode = "mock"
    data: dict[str, Any] | None = None
    if _crew_available():
        for attempt in range(2):  # first try + one retry on bad JSON
            try:
                raw_intake, raw_diag = await asyncio.to_thread(_crew_initial, qa, STRICT if attempt else "")
                intake = _validate(raw_intake, IntakeOutput)
                diag = _validate(raw_diag, DiagnosisOutput)
                data = {**intake, **diag}
                mode = f"crewai:{get_settings().resolved_llm_model}"
                break
            except (ValueError, ValidationError, json.JSONDecodeError) as e:
                log.warning("Diagnosis JSON invalid (attempt %s): %s", attempt + 1, type(e).__name__)
            except Exception as e:  # network / auth / provider error -> fall back
                log.error("CrewAI initial run failed: %s", type(e).__name__)
                break
        if data is None:
            mode = "mock-fallback"
    if data is None:
        intake = IntakeOutput.model_validate(mock_ai.mock_intake(qa)).model_dump()
        diag = DiagnosisOutput.model_validate(mock_ai.mock_diagnosis(qa, intake)).model_dump()
        data = {**intake, **diag}
    data = enforce_emergency(data, source_text)
    if data["urgency"] == "emergency":
        data["test_required"] = False  # do not delay emergency care waiting for a test upload
    result = AIResult(data)
    result.mode = mode
    return result


async def run_lab_analysis(previous: dict, lab_text: str, qa_text: str = "") -> AIResult:
    mode = "mock"
    data: dict[str, Any] | None = None
    if _crew_available() and lab_text.strip():
        for attempt in range(2):
            try:
                raw = await asyncio.to_thread(_crew_lab, previous, lab_text, STRICT if attempt else "")
                data = _validate(raw, LabAnalysisOutput)
                mode = f"crewai:{get_settings().resolved_llm_model}"
                break
            except (ValueError, ValidationError, json.JSONDecodeError) as e:
                log.warning("Lab JSON invalid (attempt %s): %s", attempt + 1, type(e).__name__)
            except Exception as e:
                log.error("CrewAI lab run failed: %s", type(e).__name__)
                break
        if data is None:
            mode = "mock-fallback"
    if data is None:
        data = LabAnalysisOutput.model_validate(mock_ai.mock_lab_analysis(lab_text, previous)).model_dump()
    data = enforce_emergency(data, qa_text)
    result = AIResult(data)
    result.mode = mode
    return result
