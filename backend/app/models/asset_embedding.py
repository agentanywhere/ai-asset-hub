"""Stored embeddings for semantic search (C2)."""
from sqlalchemy import String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import TimestampMixin, generate_uuid
from ..core.database import Base


class AssetEmbedding(Base, TimestampMixin):
    __tablename__ = "asset_embeddings"
    __table_args__ = (UniqueConstraint("asset_type", "asset_id", name="uq_asset_embedding"),)

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=generate_uuid
    )
    asset_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    asset_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    embedding: Mapped[list] = mapped_column(JSONB, nullable=False)  # list of floats
