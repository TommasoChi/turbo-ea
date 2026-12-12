"""Content revisions shared by native diagram writers and Sync."""

import hashlib
import hmac
import json
from collections.abc import Collection
from uuid import UUID

from fastapi import HTTPException

from app.core.security import derive_key
from app.models.diagram import Diagram


def content_digest(diagram: Diagram, card_ids: Collection[UUID]) -> str:
    payload = {
        "kind": diagram.kind,
        "name": diagram.name,
        "description": diagram.description,
        "viewpoint_key": diagram.viewpoint_key,
        "data": diagram.data,
        "archimate_sync_enabled": bool(diagram.archimate_sync_enabled),
        "card_ids": sorted(str(card_id) for card_id in card_ids),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hmac.new(
        derive_key(b"archimate-diagram-revision-v1"), canonical.encode("utf-8"), hashlib.sha256
    ).hexdigest()


def check_revision(diagram: Diagram, current: str, expected: str | None) -> None:
    if expected is None:
        if diagram.archimate_sync_enabled:
            raise HTTPException(409, "diagram_revision_required")
    elif not hmac.compare_digest(
        current.encode("utf-8"), expected.encode("utf-8", errors="surrogatepass")
    ):
        raise HTTPException(409, "diagram_changed")
