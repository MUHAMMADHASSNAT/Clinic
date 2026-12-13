"""One small helper for every LLM call made by the multi-agent flow.

Order of engines:
  1. CrewAI (if installed and a key is set) — one Agent per specialist, built from its YAML config.
  2. Anthropic SDK directly (if ANTHROPIC_API_KEY is set but crewai is not installed, e.g. on Vercel).
  3. None -> the caller uses its deterministic mock / fallback.

Every answer is parsed as JSON and validated with Pydantic; one retry on bad JSON.
Never logs prompts or answers (they contain patient data): only agent names and error types.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from ..config import get_settings

log = logging.getLogger("hst.llm")
T = TypeVar("T", bound=BaseModel)

STRICT = "\nIMPORTANT: your previous answer was not valid JSON for the schema. Reply with ONLY the JSON object."
ANTHROPIC_MODEL = "claude-opus-5-5"


def provider() -> str:
    return get_settings().ai_provider  # anthropic | openai | mock


def _crewai_ok() -> bool:
    try:
        import crewai  # noqa: F401
        return True
    except Exception:
        return False


def engine() -> str:
    p = provider()
    if p == "mock":
        return "mock"
    if _crewai_ok():
        return "crewai"
    if p == "anthropic":
        return "anthropic"
    return "mock"  # OpenAI key without crewai: no direct client, use mock


def mode_label() -> str:
    e = engine()
    if e == "crewai":
        return f"crewai:{get_settings().resolved_llm_model}"
    if e == "anthropic":
        return f"anthropic:{ANTHROPIC_MODEL}"
    return "mock"


def extract_json(raw: str) -> dict:
    raw = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M).strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("No JSON object found")
    return json.loads(raw[start : end + 1])


def _crew_call(role: str, backstory: str, prompt: str, schema_hint: str) -> str:
    from crewai import LLM, Agent, Crew, Process, Task

    s = get_settings()
    key = s.anthropic_api_key if s.ai_provider == "anthropic" else s.openai_api_key
    llm = LLM(model=s.resolved_llm_model, api_key=key, max_tokens=4000)
    agent = Agent(role=role, goal=f"Act as the {role} and return strict JSON.", backstory=backstory[:3500],
                  llm=llm, allow_delegation=False, verbose=False)
    task = Task(description=prompt, expected_output=f"JSON object exactly matching: {schema_hint}", agent=agent)
    out = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False).kickoff()
    return out.tasks_output[0].raw


async def _anthropic_call(system: str, prompt: str, schema_hint: str) -> str:
    from anthropic import AsyncAnthropic

    client = AsyncAnthropic(api_key=get_settings().anthropic_api_key)
    resp = await client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=4000,
        system=system,
        messages=[{"role": "user", "content": f"{prompt}\n\nReturn ONLY a JSON object matching: {schema_hint}"}],
        # Server-side fallback if the request is declined by a safety classifier.
        extra_headers={"anthropic-beta": "server-side-fallback-2026-07-01"},
        extra_body={"fallbacks": "default"},
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("refusal")
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


async def complete_json(agent: str, system: str, prompt: str, model: type[T], schema_hint: str) -> T | None:
    """Run one agent step. Returns a validated model, or None (caller falls back)."""
    eng = engine()
    if eng == "mock":
        return None
    for attempt in range(2):  # first try + one retry on invalid JSON
        p = prompt + (STRICT if attempt else "")
        try:
            if eng == "crewai":
                raw = await asyncio.to_thread(_crew_call, agent, system, p, schema_hint)
            else:
                raw = await asyncio.wait_for(_anthropic_call(system, p, schema_hint), timeout=90)
            return model.model_validate(extract_json(raw))
        except (ValueError, ValidationError, json.JSONDecodeError) as e:
            log.warning("%s: invalid JSON (attempt %s): %s", agent, attempt + 1, type(e).__name__)
        except Exception as e:  # network, auth, refusal, timeout
            log.error("%s: LLM call failed: %s", agent, type(e).__name__)
            return None
    return None
