"""Optional local members, revocable sessions and reviewed subscriptions."""

from alembic import op
import sqlalchemy as sa

revision = "003"
down_revision = "002"


def upgrade():
    op.create_table(
        "members",
        sa.Column("handle", sa.String(30), primary_key=True),
        sa.Column(
            "workspace", sa.String(36), sa.ForeignKey("workspaces.id"), unique=True, nullable=False
        ),
        sa.Column("created", sa.Float, nullable=False),
    )
    op.create_table(
        "credentials",
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column(
            "workspace", sa.String(36), sa.ForeignKey("workspaces.id"), index=True, nullable=False
        ),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("expires", sa.Float, index=True, nullable=False),
    )
    op.create_table(
        "publications",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("curator", sa.String(36), sa.ForeignKey("workspaces.id"), index=True, nullable=False),
        sa.Column("title", sa.String(48), nullable=False),
        sa.Column("target", sa.String(32), nullable=False),
        sa.Column("cadence", sa.Integer, nullable=False),
        sa.Column("rules", sa.JSON, nullable=False),
        sa.Column("state", sa.String(12), index=True, nullable=False),
        sa.Column("created", sa.Float, nullable=False),
        sa.Column("published", sa.Float),
        sa.Column("monitor", sa.String(36), sa.ForeignKey("missions.id"), unique=True),
    )
    op.create_table(
        "follows",
        sa.Column("publication", sa.String(36), sa.ForeignKey("publications.id"), primary_key=True),
        sa.Column("owner", sa.String(36), sa.ForeignKey("workspaces.id"), primary_key=True, index=True),
        sa.Column("created", sa.Float, nullable=False),
        sa.Column("muted", sa.Boolean, nullable=False),
    )


def downgrade():
    for table in ("follows", "publications", "credentials", "members"):
        op.drop_table(table)
