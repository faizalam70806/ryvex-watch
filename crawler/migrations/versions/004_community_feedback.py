"""Separate invite handles from opt-in pseudonyms and verified responses."""

from alembic import op
import sqlalchemy as sa

revision = "004"
down_revision = "003"


def upgrade():
    op.add_column(
        "members", sa.Column("verified", sa.Boolean, nullable=False, server_default=sa.false())
    )
    op.add_column("members", sa.Column("alias", sa.String(32)))
    op.create_index("ux_members_alias", "members", ["alias"], unique=True)
    op.create_table(
        "feedback",
        sa.Column("change", sa.Integer, sa.ForeignKey("changes.id"), primary_key=True),
        sa.Column("owner", sa.String(36), sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("id", sa.String(36), unique=True, nullable=False),
        sa.Column("choice", sa.String(16), nullable=False),
        sa.Column("created", sa.Float, nullable=False),
        sa.Column("updated", sa.Float, nullable=False),
        sa.Column("moderation", sa.String(16)),
        sa.Column("reviewed", sa.Float),
    )
    op.create_index("ix_feedback_member_window", "feedback", ["owner", "created"])


def downgrade():
    op.drop_table("feedback")
    op.drop_index("ux_members_alias", table_name="members")
    op.drop_column("members", "alias")
    op.drop_column("members", "verified")
