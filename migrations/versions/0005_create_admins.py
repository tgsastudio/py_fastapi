"""Create isolated administrator identities and inventory attribution.

Revision ID: 0005_create_admins
Revises: 0004_inventory_adjustments
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_create_admins"
down_revision: Union[str, None] = "0004_inventory_adjustments"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "admins",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_admins_email", "admins", ["email"], unique=True)
    op.add_column(
        "inventory_adjustments",
        sa.Column("adjusted_by_admin_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_inventory_adjustments_admin_id_admins",
        "inventory_adjustments",
        "admins",
        ["adjusted_by_admin_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_inventory_adjustments_admin_id_admins",
        "inventory_adjustments",
        type_="foreignkey",
    )
    op.drop_column("inventory_adjustments", "adjusted_by_admin_id")
    op.drop_index("ix_admins_email", table_name="admins")
    op.drop_table("admins")
