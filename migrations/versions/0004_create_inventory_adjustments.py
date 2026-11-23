"""Create inventory adjustment ledger.

Revision ID: 0004_inventory_adjustments
Revises: 0003_create_catalog
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_inventory_adjustments"
down_revision: Union[str, None] = "0003_create_catalog"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "inventory_adjustments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "sku_id",
            sa.Integer(),
            sa.ForeignKey("skus.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("quantity_delta", sa.Integer(), nullable=False),
        sa.Column("quantity_before", sa.Integer(), nullable=False),
        sa.Column("quantity_after", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=False),
        sa.Column(
            "adjusted_by_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "quantity_delta <> 0", name="ck_inventory_adjustments_delta_nonzero"
        ),
        sa.CheckConstraint(
            "quantity_before >= 0", name="ck_inventory_adjustments_before_nonnegative"
        ),
        sa.CheckConstraint(
            "quantity_after >= 0", name="ck_inventory_adjustments_after_nonnegative"
        ),
        sa.CheckConstraint(
            "quantity_after = quantity_before + quantity_delta",
            name="ck_inventory_adjustments_balance_matches",
        ),
    )
    op.create_index(
        "ix_inventory_adjustments_sku_created",
        "inventory_adjustments",
        ["sku_id", "created_at"],
    )

    # Preserve an auditable starting point for existing SKUs with nonzero stock.
    op.execute(
        sa.text(
            """
            INSERT INTO inventory_adjustments (
                sku_id, quantity_delta, quantity_before, quantity_after,
                reason, adjusted_by_id
            )
            SELECT id, stock, 0, stock, 'Migration opening balance', NULL
            FROM skus
            WHERE stock > 0
            """
        )
    )


def downgrade() -> None:
    op.drop_index(
        "ix_inventory_adjustments_sku_created",
        table_name="inventory_adjustments",
    )
    op.drop_table("inventory_adjustments")
