"""Shared rolling request limits. No browser IDs or client IPs persisted."""

import sqlalchemy as sa
from alembic import op

revision = "007"
down_revision = "006"


def upgrade():
    op.create_table(
        "request_windows",
        sa.Column("scope", sa.String(36), primary_key=True),
        sa.Column("action", sa.String(16), primary_key=True),
        sa.Column("hits", sa.JSON, nullable=False),
        sa.Column("updated", sa.Float, nullable=False),
    )


def downgrade():
    op.drop_table("request_windows")
