from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class InventoryAdjustmentModel(Base):
    """不可變更的 SKU 庫存調整紀錄。"""

    __tablename__ = "inventory_adjustments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sku_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("skus.id", ondelete="CASCADE"),
        nullable=False,
    )
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_before: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    adjusted_by_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    adjusted_by_admin_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("admins.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "quantity_delta <> 0", name="ck_inventory_adjustments_delta_nonzero"
        ),
        CheckConstraint(
            "quantity_before >= 0", name="ck_inventory_adjustments_before_nonnegative"
        ),
        CheckConstraint(
            "quantity_after >= 0", name="ck_inventory_adjustments_after_nonnegative"
        ),
        CheckConstraint(
            "quantity_after = quantity_before + quantity_delta",
            name="ck_inventory_adjustments_balance_matches",
        ),
        Index("ix_inventory_adjustments_sku_created", "sku_id", "created_at"),
    )
