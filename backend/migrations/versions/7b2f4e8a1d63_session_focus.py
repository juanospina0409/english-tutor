"""session focus

Revision ID: 7b2f4e8a1d63
Revises: 3e7a1c9d2b40
Create Date: 2026-12-17 11:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "7b2f4e8a1d63"
down_revision: Union[str, Sequence[str], None] = "3e7a1c9d2b40"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("sessions", sa.Column("focus", sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("sessions", "focus")
