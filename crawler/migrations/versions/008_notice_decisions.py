"""Optional private responses on real grouped notices."""

import sqlalchemy as sa
from alembic import op

revision = "008"
down_revision = "007"


def upgrade():
    op.add_column("notices", sa.Column("decision", sa.String(16)))
    op.add_column("notices", sa.Column("decided", sa.Float))


def downgrade():
    op.drop_column("notices", "decided")
    op.drop_column("notices", "decision")
