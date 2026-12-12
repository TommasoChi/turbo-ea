"""Opaque content revisions for every native writer."""

import hashlib
import hmac
import importlib
import json
import uuid

import pytest
from fastapi import HTTPException

from app.core.security import derive_key
from app.models.diagram import Diagram


def revision_service():
    return importlib.import_module("app.services.archimate.sync_revision")


def diagram():
    return Diagram(
        kind="archimate",
        name="È un modello",
        description=None,
        viewpoint_key=None,
        data={"xml": "<model/>", "display": {"z": 2, "a": 1}},
        archimate_sync_enabled=True,
    )


def test_digest_is_canonical_keyed_content_and_sorts_private_associations():
    service = revision_service()
    row = diagram()
    ids = [uuid.UUID(int=2), uuid.UUID(int=1)]
    payload = {
        "kind": row.kind,
        "name": row.name,
        "description": None,
        "viewpoint_key": None,
        "data": row.data,
        "archimate_sync_enabled": True,
        "card_ids": sorted(str(i) for i in ids),
    }
    expected = hmac.new(
        derive_key(b"archimate-diagram-revision-v1"),
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(),
        hashlib.sha256,
    ).hexdigest()
    assert service.content_digest(row, ids) == expected
    assert service.content_digest(row, list(reversed(ids))) == expected
    row.data = {"display": {"a": 1, "z": 2}, "xml": "<model/>"}
    assert service.content_digest(row, ids) == expected
    assert service.content_digest(row, ids[:1]) != expected
    row.name = "B"
    assert service.content_digest(row, ids) != expected
    row.name = "È un modello"
    assert service.content_digest(row, ids) == expected


def test_secret_rotation_invalidates_revision(monkeypatch):
    service = revision_service()
    row = diagram()
    before = service.content_digest(row, [])
    monkeypatch.setattr("app.core.security.settings.SECRET_KEY", "rotated-instance-key")
    assert service.content_digest(row, []) != before


@pytest.mark.parametrize(
    "enabled,expected,code",
    [
        (True, None, "diagram_revision_required"),
        (True, "stale", "diagram_changed"),
        (False, "stale", "diagram_changed"),
    ],
)
def test_revision_guard_rejects_missing_or_stale_token(enabled, expected, code):
    service = revision_service()
    row = diagram()
    row.archimate_sync_enabled = enabled
    with pytest.raises(HTTPException) as exc:
        service.check_revision(row, "current", expected)
    assert exc.value.status_code == 409
    assert exc.value.detail == code


@pytest.mark.parametrize("enabled,expected", [(True, "current"), (False, None)])
def test_revision_guard_accepts_current_or_legacy_optional_token(enabled, expected):
    service = revision_service()
    row = diagram()
    row.archimate_sync_enabled = enabled
    service.check_revision(row, "current", expected)


@pytest.mark.parametrize("expected", ["è", "\ud83d\ude80"])
def test_revision_guard_handles_non_ascii_tokens_as_stale(expected):
    service = revision_service()
    with pytest.raises(HTTPException) as exc:
        service.check_revision(diagram(), "current", expected)
    assert exc.value.status_code == 409
