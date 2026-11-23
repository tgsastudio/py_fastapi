from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class InventoryAdjustmentCreate(BaseModel):
    quantity_delta: int = Field(
        strict=True,
        ge=-2_147_483_647,
        le=2_147_483_647,
        description="庫存異動數量；正數增加、負數扣減。",
    )
    reason: str = Field(min_length=1, max_length=255)

    @field_validator("quantity_delta")
    @classmethod
    def reject_zero_delta(cls, value: int) -> int:
        if value == 0:
            raise ValueError("Quantity delta must not be zero")
        return value

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Reason must contain non-whitespace characters")
        return normalized


class InventoryLevelRead(BaseModel):
    sku_id: int
    sku_code: str
    stock: int


class InventoryAdjustmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku_id: int
    quantity_delta: int
    quantity_before: int
    quantity_after: int
    reason: str
    adjusted_by_id: int | None
    adjusted_by_admin_id: int | None
    created_at: datetime
