"""WDRA warehouse fields on storage_facilities

Revision ID: b4e8f1c2d7a9
Revises: 7c1d2e9a4b3f
Create Date: 2026-12-04 18:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'b4e8f1c2d7a9'
down_revision: Union[str, Sequence[str], None] = '7c1d2e9a4b3f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = [
    sa.Column('external_id', sa.String(length=40), nullable=True),
    sa.Column('address', sa.Text(), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=True),
    sa.Column('valid_until', sa.Date(), nullable=True),
    sa.Column('location_precision', sa.String(length=10), nullable=True),
]


def upgrade() -> None:
    for col in COLUMNS:
        op.add_column('storage_facilities', col)
    op.create_index('ix_storage_facilities_external_id', 'storage_facilities', ['external_id'])


def downgrade() -> None:
    op.drop_index('ix_storage_facilities_external_id', table_name='storage_facilities')
    for col in reversed(COLUMNS):
        op.drop_column('storage_facilities', col.name)
