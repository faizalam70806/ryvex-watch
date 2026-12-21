"""Remember confirmed gap closures until sibling observations are current."""

from alembic import op
import sqlalchemy as sa

revision = "002"
down_revision = "001"


def upgrade():
    op.add_column("revisions", sa.Column("awaiting_ready", sa.Integer(), nullable=True))
    op.add_column("revisions", sa.Column("closed_at", sa.Float(), nullable=True))
    op.add_column("projects", sa.Column("manual_due", sa.Float(), nullable=True))


def downgrade():
    op.drop_column("projects", "manual_due")
    op.drop_column("revisions", "closed_at")
    op.drop_column("revisions", "awaiting_ready")
