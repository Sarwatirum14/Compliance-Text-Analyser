"""The record every engine must produce, and the function definition given to the LLM."""
from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["high", "medium", "low"]


class DateItem(BaseModel):
    quote: str = Field(description="The date exactly as written in the document")
    iso: str | None = Field(None, description="YYYY-MM-DD, or null if it is not a full calendar date")
    meaning: str = Field("Mentioned date", description="What the date is, e.g. 'Effective date'")


class EntityItem(BaseModel):
    quote: str = Field(description="The name exactly as written")
    type: Literal["organisation", "person", "money", "email", "law"]


class RiskFlag(BaseModel):
    quote: str = Field(description="The shortest exact passage that shows the risk")
    category: str = Field(description="Short category, e.g. 'Unlimited liability'")
    severity: Severity
    why: str = Field(description="One plain sentence explaining the concern")


class Findings(BaseModel):
    dates: list[DateItem] = []
    entities: list[EntityItem] = []
    risks: list[RiskFlag] = []


TOOL = {
    "type": "function",
    "function": {
        "name": "record_findings",
        "description": "Record every date, entity and compliance risk found in the document excerpt.",
        "parameters": Findings.model_json_schema(),
    },
}
