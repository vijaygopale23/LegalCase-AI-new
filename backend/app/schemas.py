from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator

from .models import CaseStatus, Role

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
Password = Annotated[str, StringConstraints(min_length=12, max_length=128)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=140)]
Category = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=10000)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CitizenRegister(Input):
    name: Name
    email: EmailStr
    password: Password


class AdvocateRegister(CitizenRegister):
    enrolment_number: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=80)]
    bar_council: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]


class Login(Input):
    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class Account(BaseModel):
    id: str
    name: str
    email: str
    role: Role
    verification_status: Literal["pending", "verified", "rejected"] | None = None
    verification_reason: str | None = None


class CaseCreate(Input):
    title: Title
    category: Category
    description: Description = ""
    status: CaseStatus = CaseStatus.OPEN


class CaseUpdate(Input):
    title: Title | None = None
    category: Category | None = None
    description: Description | None = None
    status: CaseStatus | None = None

    @field_validator("title", "category", "description", "status")
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("Field cannot be null")
        return value


class CaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    category: str
    description: str
    status: CaseStatus
    created_at: datetime
    updated_at: datetime
    can_edit: bool


class AdvocateReview(BaseModel):
    id: str
    name: str
    email: str
    enrolment_number: str
    bar_council: str
    verification_status: Literal["pending", "verified", "rejected"]
    verified_at: datetime | None
    verification_reason: str | None = None
    academic_fixture: bool = False
    professional_review: str = ""
    practice_details: dict = Field(default_factory=dict)
    has_verification_material: bool = False
