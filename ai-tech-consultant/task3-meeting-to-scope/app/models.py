from typing import Literal
from pydantic import BaseModel, Field

class Feasibility(BaseModel):
    verdict: Literal["existing_configuration", "existing_with_limitation", "custom_development", "needs_clarification", "unverified"] = "unverified"
    evidence_urls: list[str] = []
    note: str = ""

class Requirement(BaseModel):
    id: str
    title: str
    description: str
    priority: Literal["must", "should", "optional"] = "should"
    status: Literal["confirmed", "unclear", "disputed"] = "unclear"
    origin: Literal["explicit", "inferred"] = "explicit"
    quotes: list[str] = []
    acceptance_criteria: list[str] = []
    dependencies: list[str] = []
    baseline_id: str | None = None
    changed_fields: list[str] = []
    flags: list[str] = []
    feasibility: Feasibility = Feasibility()

class Task(BaseModel):
    req_id: str
    name: str
    low: float = Field(ge=0)
    likely: float = Field(ge=0)
    high: float = Field(ge=0)
    assumptions: list[str] = []
    provisional: bool = False

class MergeOut(BaseModel):
    requirements: list[Requirement]
    removed: list[dict] = []          # [{id, quote}]
    constraints: dict = {}            # delivery_date, budget, ...
    decisions: list[str] = []
    open_questions: list[str] = []
