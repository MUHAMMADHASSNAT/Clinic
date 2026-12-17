"""Pydantic schemas for the multi-agent specialist flow (MULTI_AGENT_ENABLED=true).

All new report/session fields are optional, so old documents keep validating.
"""
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .schemas import Urgency

SPECIALIST_DISCLAIMER = "Preliminary / AI-generated, for doctor review only."
MedicineStatus = Literal["pending", "approved", "rejected", "modified"]


# ---------- agent outputs ----------
class TriageOutput(BaseModel):
    primary_specialty: str = Field(min_length=2, max_length=60)
    secondary_specialties: list[str] = Field(default_factory=list, max_length=3)
    urgency: Urgency
    routing_reason: str = Field(min_length=3, max_length=600)
    confidence: float = Field(ge=0, le=1)


class NextQuestion(BaseModel):
    question: str = Field(default="", max_length=400)
    question_en: str = Field(default="", max_length=400)  # English version when `question` is in Roman Urdu
    target: str = Field(default="", max_length=200)  # what the question is trying to find out
    done: bool = False


class ConditionOut(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    likelihood: float = Field(ge=0, le=1)
    reasoning: str = Field(default="", max_length=800)


class MedicineOut(BaseModel):
    generic_name: str = Field(min_length=2, max_length=120)
    brand_examples: list[str] = Field(default_factory=list)
    dose_range: str = Field(default="", max_length=200)
    frequency: str = Field(default="", max_length=200)
    duration: str = Field(default="", max_length=200)
    purpose: str = Field(default="", max_length=300)
    contraindications_checked: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class SpecialistOutput(BaseModel):
    specialty: str
    symptoms_summary: str = Field(min_length=5, max_length=3000)
    possible_conditions: list[ConditionOut] = Field(default_factory=list, max_length=6)
    suggested_medicines: list[MedicineOut] = Field(default_factory=list, max_length=8)
    non_drug_advice: list[str] = Field(default_factory=list)
    tests_recommended: list[str] = Field(default_factory=list)
    test_required: bool = False
    red_flags_found: list[str] = Field(default_factory=list)
    follow_up_timeline: str = Field(default="", max_length=300)
    confidence: float = Field(ge=0, le=1)
    sources_used: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)  # allergy / age / pregnancy / medication conflicts found
    disclaimer: str = SPECIALIST_DISCLAIMER


class ReviewOutput(BaseModel):
    approved_for_doctor: bool
    issues: list[str] = Field(default_factory=list)
    corrections: list[str] = Field(default_factory=list)


# ---------- request bodies ----------
class AnswerCheckIn(BaseModel):
    """Check an answer to one of the clinic's base questions before saving it."""

    question_id: str = Field(min_length=1, max_length=64)
    answer_text: str = Field(default="", max_length=2000)
    attempt: int = Field(default=0, ge=0, le=10)  # how many times this question was already re-asked
    language: Literal["en", "ur"] | None = None


class ChatMessageIn(BaseModel):
    """Answer to the last question Codi asked (empty to start / fetch the next question)."""

    message: str | None = Field(default=None, max_length=2000)
    language: Literal["en", "ur"] | None = None  # "ur" = Roman Urdu questions

    @field_validator("message")
    @classmethod
    def clean(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None


class SpecialtyIn(BaseModel):
    key: str = Field(min_length=2, max_length=40, pattern=r"^[a-z0-9_]+$")
    name: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=500)
    enabled: bool = True
    trigger_keywords: list[str] = Field(default_factory=list, max_length=80)
    system_prompt: str = Field(default="", max_length=4000)
    follow_up_guidelines: str = Field(default="", max_length=2000)
    follow_up_questions: list[str] = Field(default_factory=list, max_length=12)
    knowledge_folder: str = Field(default="", max_length=60, pattern=r"^[a-z0-9_]*$")
    default_tests: list[str] = Field(default_factory=list, max_length=12)
    crisis_safety: bool = False
    age_rule: dict | None = None
    conditions: list[dict] = Field(default_factory=list, max_length=20)


class SpecialtyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    enabled: bool | None = None
    trigger_keywords: list[str] | None = Field(default=None, max_length=80)
    system_prompt: str | None = Field(default=None, max_length=4000)
    follow_up_guidelines: str | None = Field(default=None, max_length=2000)
    follow_up_questions: list[str] | None = Field(default=None, max_length=12)
    default_tests: list[str] | None = Field(default=None, max_length=12)


class MedicineModifyIn(BaseModel):
    dose_range: str | None = Field(default=None, max_length=200)
    frequency: str | None = Field(default=None, max_length=200)
    duration: str | None = Field(default=None, max_length=200)
    doctor_note: str | None = Field(default=None, max_length=1000)


class MedicineReviewIn(BaseModel):
    doctor_note: str | None = Field(default=None, max_length=1000)


class RerouteIn(BaseModel):
    specialty: str = Field(min_length=2, max_length=40)
    reason: str | None = Field(default=None, max_length=500)
