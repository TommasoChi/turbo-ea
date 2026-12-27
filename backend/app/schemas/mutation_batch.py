from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.integer_limits import OutputCount, output_range
from app.schemas.string_limits import documented_length


class MutationBatchOpen(BaseModel):
    """Open a batch before a mutating tool wrapper performs writes."""

    tool_name: str = Field(..., min_length=1, max_length=100)
    dry_run: bool = False
    # Required on a real (non-dry-run) batch above the confirmation
    # threshold: the token a dry-run of the same tool was issued.
    confirm_token: str | None = Field(default=None, max_length=64)
    # What a dry-run's token is bound to (a tool's own summary of its
    # arguments); the real batch spending the token must send the same.
    scope: str | None = Field(default=None, max_length=200)


class MutationBatchCommit(BaseModel):
    """Close a batch after the wrapper's underlying writes complete."""

    summary: dict[str, Any] | None = None
    # Ignored since 2.175.1 (the token is verified when the real batch
    # opens); still accepted so an older MCP server can close its batches.
    confirm_token: str | None = Field(default=None, max_length=64)


class MutationBatchOut(BaseModel):
    id: UUID
    tool_name: Annotated[str, documented_length(100)]
    actor_user_id: UUID | None
    actor_display_name: str | None = None
    origin: Annotated[str, documented_length(20)]
    dry_run: bool
    confirm_token: str | None = None
    summary: dict[str, Any] | None = None
    created_at: datetime
    committed_at: datetime | None

    model_config = {"from_attributes": True}


class MutationBatchEvent(BaseModel):
    id: UUID
    event_type: Annotated[str, documented_length(100)]
    data: dict[str, Any] | None
    card_id: UUID | None
    entity_type: Annotated[str, documented_length(100)] | None = None
    entity_id: UUID | None = None
    user_id: UUID | None
    user_display_name: Annotated[str, documented_length(200)] | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class MutationBatchHistory(BaseModel):
    """Response for ``GET /mutation-batches/{id}/events`` — the batch
    metadata plus every event emitted under it, in chronological order."""

    batch: MutationBatchOut
    events: list[MutationBatchEvent]


class MutationBatchListPage(BaseModel):
    """Paginated response for ``GET /mutation-batches``. Mirrors the
    ``{items, total, page, page_size}`` envelope used by ``GET /cards``
    and the rest of the paginated read endpoints."""

    items: list[MutationBatchOut]
    total: OutputCount
    page: Annotated[int, output_range(1, 1_000_000)]
    page_size: Annotated[int, output_range(1, 200)]
