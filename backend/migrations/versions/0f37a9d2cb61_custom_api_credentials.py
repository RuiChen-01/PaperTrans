"""Allow user-supplied endpoints and encrypted credential snapshots."""

import sqlalchemy as sa
from alembic import op

revision = "0f37a9d2cb61"
down_revision = "f21b8ac39de0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "model_profiles",
        "default_model",
        existing_type=sa.String(120),
        type_=sa.String(200),
        existing_nullable=False,
    )
    op.add_column("model_profiles", sa.Column("base_url", sa.String(2048), nullable=True))
    op.add_column("model_profiles", sa.Column("encrypted_api_key", sa.Text(), nullable=True))
    op.add_column("tasks", sa.Column("encrypted_api_key", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("tasks", "encrypted_api_key")
    op.drop_column("model_profiles", "encrypted_api_key")
    op.drop_column("model_profiles", "base_url")
    op.alter_column(
        "model_profiles",
        "default_model",
        existing_type=sa.String(200),
        type_=sa.String(120),
        existing_nullable=False,
    )
