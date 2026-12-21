"""Record reviewed corrections separately from immutable registry facts."""

import sqlalchemy as sa
from alembic import op

revision = "009"
down_revision = "008"


def upgrade():
    op.add_column("notices", sa.Column("corrected", sa.Float))
    op.create_table(
        "corrections",
        sa.Column(
            "publication",
            sa.String(36),
            sa.ForeignKey("publications.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("change", sa.Integer, sa.ForeignKey("changes.id"), nullable=False),
        sa.Column("reason", sa.String(16), nullable=False),
        sa.Column("created", sa.Float, nullable=False),
        sa.Column("affected", sa.Integer, nullable=False),
        sa.Column("sent", sa.Integer, nullable=False),
    )


def downgrade():
    op.drop_table("corrections")
    op.drop_column("notices", "corrected")
