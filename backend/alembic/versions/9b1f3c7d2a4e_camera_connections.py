"""camera_connections

Revision ID: 9b1f3c7d2a4e
Revises: 4a3145c3279f
Create Date: 2026-06-13 00:00:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers
revision: str = '9b1f3c7d2a4e'
down_revision: Union[str, None] = '4a3145c3279f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('cameras', sa.Column('token_hash', sa.String(length=64), nullable=True))
    op.create_index(op.f('ix_cameras_token_hash'), 'cameras', ['token_hash'], unique=True)
    op.add_column('cameras', sa.Column('connection_status', sa.String(length=32), nullable=False, server_default='PENDING'))
    op.add_column('cameras', sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('cameras', sa.Column('connected_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('cameras', sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('cameras', sa.Column('intrinsics_json', sa.JSON(), nullable=True))

    op.add_column('landmark_frames', sa.Column('camera_id', sa.UUID(), nullable=True))
    op.create_foreign_key(
        op.f('fk_landmark_frames_camera_id_cameras'),
        'landmark_frames', 'cameras', ['camera_id'], ['camera_id'],
    )


def downgrade() -> None:
    op.drop_constraint(op.f('fk_landmark_frames_camera_id_cameras'), 'landmark_frames', type_='foreignkey')
    op.drop_column('landmark_frames', 'camera_id')

    op.drop_column('cameras', 'intrinsics_json')
    op.drop_column('cameras', 'last_seen_at')
    op.drop_column('cameras', 'connected_at')
    op.drop_column('cameras', 'expires_at')
    op.drop_column('cameras', 'connection_status')
    op.drop_index(op.f('ix_cameras_token_hash'), table_name='cameras')
    op.drop_column('cameras', 'token_hash')
