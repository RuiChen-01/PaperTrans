"""Store user model profiles without credentials."""

import sqlalchemy as sa
from alembic import op

revision = "f21b8ac39de0"
down_revision = "86c7206fb53d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "model_profiles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("provider", sa.String(24), nullable=False),
        sa.Column("models", sa.JSON(), nullable=False),
        sa.Column("default_model", sa.String(120), nullable=False),
        sa.Column("created_at", sa.Double(), nullable=False),
        sa.Column("updated_at", sa.Double(), nullable=False),
    )
    op.create_index("ix_model_profiles_user_id", "model_profiles", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_model_profiles_user_id", table_name="model_profiles")
    op.drop_table("model_profiles")
