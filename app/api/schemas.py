from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ErrorDetail(BaseModel):
    code: str = Field(
        description="Stable machine-readable error code.",
        examples=["unauthorized"],
    )
    message: str = Field(
        description="Human-readable error message.",
        examples=["Invalid email or password"],
    )
    details: Any = Field(
        default=None,
        description="Optional structured details, such as field validation errors.",
    )


class ErrorResponse(BaseModel):
    error: ErrorDetail

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "error": {
                        "code": "unauthorized",
                        "message": "Invalid email or password",
                        "details": None,
                    }
                }
            ]
        }
    )


class HealthStatus(BaseModel):
    status: str = Field(
        description="`ok` when the requested check is healthy.",
        examples=["ok"],
    )


class ReadinessStatus(HealthStatus):
    checks: dict[str, str] = Field(
        description="Per-dependency status; each value is `ok` or `error`.",
        examples=[{"database": "ok", "redis": "ok"}],
    )


def error_example(code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details}}


def error_response(
    description: str, *, example: dict[str, Any] | None = None
) -> dict[str, Any]:
    response: dict[str, Any] = {
        "model": ErrorResponse,
        "description": description,
    }
    if example is not None:
        response["content"] = {"application/json": {"example": example}}
    return response


def validation_error_example(
    *,
    location: str,
    field: str,
    error_type: str,
    message: str,
    input_value: Any,
) -> dict[str, Any]:
    return error_example(
        "validation_error",
        "Request validation failed",
        [
            {
                "type": error_type,
                "loc": [location, field],
                "msg": message,
                "input": input_value,
            }
        ],
    )
