from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ErrorDetail(BaseModel):
    code: str = Field(
        description="穩定的機器可讀錯誤碼。",
        examples=["unauthorized"],
    )
    message: str = Field(
        description="人類可讀的錯誤訊息。",
        examples=["Invalid email or password"],
    )
    details: Any = Field(
        default=None,
        description="選填的結構化細節，例如欄位驗證錯誤。",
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
        description="檢查結果正常時為 `ok`。",
        examples=["ok"],
    )


class ReadinessStatus(HealthStatus):
    checks: dict[str, str] = Field(
        description="各相依服務狀態；每個值為 `ok` 或 `error`。",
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
