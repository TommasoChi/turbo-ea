"""Ordinary diagram save contract shared by native and DrawIO clients."""

from pydantic import BaseModel


class DiagramUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    data: dict | None = None
    card_ids: list[str] | None = None
    kind: str | None = None
    dry_run: bool = False
    expected_digest: str | None = None
