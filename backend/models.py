"""
Pydantic models for the Context-Aware SQL Generator API.
"""

from typing import Any

from pydantic import BaseModel, Field


class GenerateSQLRequest(BaseModel):
    """Request body for the /generate-sql endpoint."""

    prompt: str = Field(
        ...,
        min_length=1,
        description="A natural-language description of the SQL query to generate.",
        examples=["Show all enterprise customers with an active subscription"],
    )
    model: str | None = Field(
        default=None,
        description=(
            "Gemini model name to use for this request. "
            "If omitted, the server's default model is used."
        ),
        examples=["gemini-2.5-flash", "gemini-2.5-pro"],
    )


class QueryResult(BaseModel):
    """Result of executing the generated SQL against MySQL."""

    columns: list[str] = Field(default_factory=list)
    rows: list[list[Any]] = Field(default_factory=list)
    row_count: int = Field(
        default=0,
        description="Rows returned (SELECT) or rows affected (DML).",
    )
    execution_error: str | None = Field(
        default=None,
        description="Set if SQL execution raised an error. SQL is still returned.",
    )


class GenerateSQLResponse(BaseModel):
    """Successful response from the /generate-sql endpoint."""

    sql: str = Field(..., description="The generated SQL query.")
    sources: list[str] = Field(
        default_factory=list,
        description="Confluence page titles / URLs that informed the query.",
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="Non-fatal warnings produced during generation (e.g. loop cap).",
    )
    result: QueryResult | None = Field(
        default=None,
        description="Query execution result. None if SQL could not be executed.",
    )


class ErrorResponse(BaseModel):
    """Standard error envelope."""

    error: str
    detail: str | None = None
