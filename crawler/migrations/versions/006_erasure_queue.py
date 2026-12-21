"""A short-lived request, processed by the trusted worker."""

import sqlalchemy as sa
from alembic import op

revision = "006"
down_revision = "005"


def upgrade():
    op.create_table(
        "erasures",
        sa.Column("workspace", sa.String(36), sa.ForeignKey("members.workspace"), primary_key=True),
        sa.Column("requested", sa.Float, nullable=False),
    )


def downgrade():
    op.drop_table("erasures")
