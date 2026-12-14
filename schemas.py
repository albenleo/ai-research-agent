from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(
        ..., min_length=1, description="User research topic or prompt."
    )


class ChatResponse(BaseModel):
    response: str = Field(..., description="Final markdown research report.")


class StreamEvent(BaseModel):
    type: str = Field(..., description="Type of event emitted during execution.")
    message: str | None = Field(None, description="Human readable event message.")
    tool: str | None = Field(None, description="Executed tool identifier.")
    step: int | None = Field(None, description="Current agent iteration step.")
    plan: str | None = Field(None, description="Full strategic research plan.")
    report: str | None = Field(None, description="Generated final markdown report.")
    details: dict[str, Any] | None = Field(None, description="Execution metadata.")
