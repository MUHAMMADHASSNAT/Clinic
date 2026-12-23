"""Pydantic v2 request / response / AI-output schemas."""
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

Role = Literal["doctor", "patient"]
Urgency = Literal["low", "medium", "high", "emergency"]
ReportStatus = Literal["pending", "approved", "rejected", "edited"]
SessionStatus = Literal["in_progress", "processing", "awaiting_test", "reprocessing", "completed"]

DISCLAIMER = "Preliminary / AI-generated, not a final diagnosis. A doctor will review this report."


# ---------- auth ----------
class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: Role = "patient"
    invite_code: str | None = Field(default=None, max_length=100)

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Name is too short")
        return v

    @field_validator("password")
    @classmethod
    def strong_password(cls, v: str) -> str:
        if not any(c.isdigit() for c in v) or not any(c.isalpha() for c in v):
            raise ValueError("Password must contain letters and numbers")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: str
    name: str
    email: str
    role: Role
    created_at: str | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------- questions ----------
class QuestionIn(BaseModel):
    text: str = Field(min_length=3, max_length=300)
    text_ur: str | None = Field(default=None, max_length=300)  # optional Roman Urdu version
    active: bool = True

    @field_validator("text")
    @classmethod
    def clean(cls, v: str) -> str:
        return " ".join(v.split())


class QuestionUpdate(BaseModel):
    text: str | None = Field(default=None, min_length=3, max_length=300)
    text_ur: str | None = Field(default=None, max_length=300)
    active: bool | None = None


class ReorderIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=200)


# ---------- sessions ----------
class AnswerIn(BaseModel):
    question_id: str
    answer_text: str = Field(min_length=1, max_length=2000)
    # Optional: check the answer first (same as /check-answer) and only save it if it is accepted.
    check: bool = False
    attempt: int = Field(default=0, ge=0, le=10)
    language: Literal["en", "ur"] | None = None

    @field_validator("answer_text")
    @classmethod
    def clean(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Answer cannot be empty")
        return v


# ---------- reports ----------
class ReportPatch(BaseModel):
    diagnosis: str | None = Field(default=None, min_length=3, max_length=4000)
    recommended_action: str | None = Field(default=None, min_length=3, max_length=4000)
    doctor_notes: str | None = Field(default=None, max_length=4000)
    urgency: Urgency | None = None


class ReviewIn(BaseModel):
    doctor_notes: str | None = Field(default=None, max_length=4000)


# ---------- AI outputs (validated) ----------
class IntakeOutput(BaseModel):
    symptoms_summary: str = Field(min_length=10)
    chief_complaint: str = ""
    duration: str = ""
    severity: str = ""
    red_flags: list[str] = Field(default_factory=list)


class PossibleCondition(BaseModel):
    name: str
    likelihood: Literal["low", "moderate", "high"] = "moderate"
    rationale: str = ""


class DiagnosisOutput(BaseModel):
    possible_conditions: list[PossibleCondition] = Field(default_factory=list)
    diagnosis: str = Field(min_length=5)
    recommended_action: str = Field(min_length=5)
    urgency: Urgency
    test_required: bool
    test_name: str | None = None
    test_reason: str | None = None
    patient_friendly_summary: str = Field(min_length=5)


class LabAnalysisOutput(BaseModel):
    analysis: str = Field(min_length=5)
    key_findings: list[str] = Field(default_factory=list)
    diagnosis: str = Field(min_length=5)
    recommended_action: str = Field(min_length=5)
    urgency: Urgency
    patient_friendly_summary: str = Field(min_length=5)
