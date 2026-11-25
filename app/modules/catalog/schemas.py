from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

_PG_INT_MAX = 2_147_483_647


# ── 分類 ──────────────────────────────────────────────
class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    parent_id: int | None = Field(default=None, ge=1, le=_PG_INT_MAX)
    is_active: bool = True


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    parent_id: int | None = Field(default=None, ge=1, le=_PG_INT_MAX)
    is_active: bool | None = None


class CategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    parent_id: int | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CategoryTreeRead(CategoryRead):
    children: list["CategoryTreeRead"] = Field(default_factory=list)


# ── 規格屬性 / 值 ──────────────────────────────────────
class AttributeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    label: str = Field(min_length=1, max_length=100)
    is_active: bool = True


class AttributeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    label: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AttributeValueCreate(BaseModel):
    value: str = Field(min_length=1, max_length=150)
    is_active: bool = True


class AttributeValueRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    attribute_id: int
    value: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ── 產品 ───────────────────────────────────────────────
class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=320)
    description: str = Field(default="", max_length=2048)
    brand: str | None = Field(default=None, max_length=150)
    category_id: int | None = Field(default=None, ge=1, le=_PG_INT_MAX)
    is_active: bool = True


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=320)
    description: str | None = Field(default=None, max_length=2048)
    brand: str | None = Field(default=None, max_length=150)
    category_id: int | None = Field(default=None, ge=1, le=_PG_INT_MAX)
    is_active: bool | None = None


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    brand: str | None
    category_id: int | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ProductDetailRead(ProductRead):
    skus: list["SkuRead"] = Field(default_factory=list)


# ── SKU ────────────────────────────────────────────────
class SkuCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku_code: str = Field(min_length=1, max_length=64)
    barcode: str | None = Field(default=None, max_length=64)
    price: Decimal = Field(ge=0)
    compare_at_price: Decimal | None = Field(default=None, ge=0)
    is_active: bool = True
    attribute_value_ids: list[int] = Field(default_factory=list, max_length=50)


class SkuUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku_code: str | None = Field(default=None, min_length=1, max_length=64)
    barcode: str | None = Field(default=None, max_length=64)
    price: Decimal | None = Field(default=None, ge=0)
    compare_at_price: Decimal | None = Field(default=None, ge=0)
    is_active: bool | None = None
    attribute_value_ids: list[int] | None = Field(default=None, max_length=50)


class SkuRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    sku_code: str
    barcode: str | None
    price: Decimal
    compare_at_price: Decimal | None
    stock: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
    attribute_values: list[AttributeValueRead] = Field(default_factory=list)


CategoryTreeRead.model_rebuild()
ProductDetailRead.model_rebuild()
