from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class CategoryModel(Base):
    """多階層分類（self-reference 樹狀結構）"""

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    parent_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("categories.id", ondelete="CASCADE"),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    parent: Mapped["CategoryModel | None"] = relationship(
        "CategoryModel",
        back_populates="children",
        remote_side="CategoryModel.id",
    )
    children: Mapped[list["CategoryModel"]] = relationship(
        "CategoryModel",
        back_populates="parent",
    )
    products: Mapped[list["ProductModel"]] = relationship(
        "ProductModel",
        back_populates="category",
    )

    __table_args__ = (Index("ix_categories_parent_id", "parent_id"),)


class ProductModel(Base):
    """商品主檔（價格與庫存皆維護於下層 SKU，不直接存於商品層）。"""

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(320), nullable=False)
    description: Mapped[str] = mapped_column(String(2048), nullable=False, default="")
    brand: Mapped[str | None] = mapped_column(String(150), nullable=True)
    category_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    category: Mapped[CategoryModel | None] = relationship(
        "CategoryModel",
        back_populates="products",
    )
    skus: Mapped[list["SkuModel"]] = relationship(
        "SkuModel",
        back_populates="product",
        cascade="all, delete-orphan",
    )

    __table_args__ = (Index("ix_products_category_id", "category_id"),)


class AttributeModel(Base):
    """規格屬性定義，例如：顏色、尺寸"""

    __tablename__ = "attributes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    values: Mapped[list["AttributeValueModel"]] = relationship(
        "AttributeValueModel",
        back_populates="attribute",
        cascade="all, delete-orphan",
    )

    __table_args__ = (Index("ix_attributes_name", "name", unique=True),)


class AttributeValueModel(Base):
    """規格屬性對應的值，例如：紅、M"""

    __tablename__ = "attribute_values"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attribute_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("attributes.id", ondelete="CASCADE"),
        nullable=False,
    )
    value: Mapped[str] = mapped_column(String(150), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    attribute: Mapped[AttributeModel] = relationship(
        "AttributeModel",
        back_populates="values",
    )
    sku_attribute_values: Mapped[list["SkuAttributeValueModel"]] = relationship(
        "SkuAttributeValueModel",
        back_populates="attribute_value",
    )

    __table_args__ = (
        UniqueConstraint(
            "attribute_id", "value", name="uq_attribute_values_attribute_value"
        ),
        Index("ix_attribute_values_attribute_id", "attribute_id"),
    )


class SkuModel(Base):
    """SKU 最小銷售與庫存管理單位，隸屬於單一商品並透過關聯表綁定規格值。"""

    __tablename__ = "skus"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    sku_code: Mapped[str] = mapped_column(String(64), nullable=False)
    barcode: Mapped[str | None] = mapped_column(String(64), nullable=True)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    compare_at_price: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    product: Mapped[ProductModel] = relationship(
        "ProductModel",
        back_populates="skus",
    )
    sku_attribute_values: Mapped[list["SkuAttributeValueModel"]] = relationship(
        "SkuAttributeValueModel",
        back_populates="sku",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("ix_skus_product_id", "product_id"),
        Index("ix_skus_sku_code", "sku_code", unique=True),
        Index("ix_skus_barcode", "barcode", unique=True),
    )


class SkuAttributeValueModel(Base):
    """SKU 與其規格值的關聯（決定 SKU 的顏色/尺寸等組合）"""

    __tablename__ = "sku_attribute_values"

    sku_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("skus.id", ondelete="CASCADE"),
        primary_key=True,
    )
    attribute_value_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("attribute_values.id", ondelete="CASCADE"),
        primary_key=True,
    )

    sku: Mapped[SkuModel] = relationship(
        "SkuModel",
        back_populates="sku_attribute_values",
    )
    attribute_value: Mapped[AttributeValueModel] = relationship(
        "AttributeValueModel",
        back_populates="sku_attribute_values",
    )
