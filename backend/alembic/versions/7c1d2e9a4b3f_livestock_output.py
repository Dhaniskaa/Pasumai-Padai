"""livestock output, price and cost per group

Revision ID: 7c1d2e9a4b3f
Revises: 362b82b7fe8d
Create Date: 2026-12-04 10:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '7c1d2e9a4b3f'
down_revision: Union[str, Sequence[str], None] = '362b82b7fe8d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = [
    sa.Column('product', sa.String(length=20), nullable=True),
    sa.Column('output_qty', sa.Float(), nullable=True),
    sa.Column('output_period', sa.String(length=10), nullable=True),
    sa.Column('sale_price_inr', sa.Float(), nullable=True),
    sa.Column('cost_month_inr', sa.Float(), nullable=True),
]


def upgrade() -> None:
    for col in COLUMNS:
        op.add_column('cattle_information', col)


def downgrade() -> None:
    for col in reversed(COLUMNS):
        op.drop_column('cattle_information', col.name)
