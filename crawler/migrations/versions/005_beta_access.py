"""Separate invitation-only external identities from pilot login codes."""

import sqlalchemy as sa
from alembic import op

revision = "005"
down_revision = "004"


def upgrade():
    op.create_table(
        "identities",
        sa.Column("workspace", sa.String(36), sa.ForeignKey("members.workspace"), primary_key=True),
        sa.Column("subject", sa.String(64), unique=True),
        sa.Column("disabled", sa.Boolean, nullable=False),
    )
    op.create_table(
        "login_flows",
        sa.Column("state", sa.String(64), primary_key=True),
        sa.Column("browser", sa.String(64), nullable=False),
        sa.Column("nonce", sa.String(43), nullable=False),
        sa.Column("invitation", sa.String(64)),
        sa.Column("expires", sa.Float, nullable=False),
    )
    op.create_index("ix_login_flows_expires", "login_flows", ["expires"])


def downgrade():
    op.drop_table("login_flows")
    op.drop_table("identities")
