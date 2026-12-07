"""Use double precision for epoch timestamps and execution durations."""

import sqlalchemy as sa
from alembic import op

revision = "86c7206fb53d"
down_revision = "4146885f4223"
branch_labels = None
depends_on = None


def upgrade():
    for column in (
        "lease_until",
        "next_dispatch",
        "dispatched_at",
        "created_at",
        "updated_at",
        "duration",
    ):
        op.alter_column(
            "tasks", column, existing_type=sa.Float(), type_=sa.Double(), existing_nullable=False
        )


def downgrade():
    for column in (
        "lease_until",
        "next_dispatch",
        "dispatched_at",
        "created_at",
        "updated_at",
        "duration",
    ):
        op.alter_column(
            "tasks", column, existing_type=sa.Double(), type_=sa.Float(), existing_nullable=False
        )
