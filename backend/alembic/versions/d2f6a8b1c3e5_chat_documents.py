"""chat documents for the assistant

Revision ID: d2f6a8b1c3e5
Revises: b4e8f1c2d7a9
Create Date: 2026-12-04 19:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'd2f6a8b1c3e5'
down_revision: Union[str, Sequence[str], None] = 'b4e8f1c2d7a9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'chat_documents',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('farmer_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('media_type', sa.String(length=60), nullable=False),
        sa.Column('size_bytes', sa.Integer(), nullable=False),
        sa.Column('data', sa.LargeBinary(), nullable=False),
        sa.Column('text', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['farmer_id'], ['farmer_profiles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_chat_documents_farmer_id', 'chat_documents', ['farmer_id'])
    op.create_index('ix_chat_documents_created_at', 'chat_documents', ['created_at'])


def downgrade() -> None:
    op.drop_index('ix_chat_documents_created_at', table_name='chat_documents')
    op.drop_index('ix_chat_documents_farmer_id', table_name='chat_documents')
    op.drop_table('chat_documents')
