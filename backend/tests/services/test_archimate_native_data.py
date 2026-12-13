"""Foreign thumbnail provenance is invalidated on native workspace transfer."""

from uuid import UUID

import pytest

from app.services.workspace_io.remap import CARDS, IdMap, RemapContext, rewrite_native_diagram
from tests.api.test_diagrams_archimate_kind import linked_xml


def test_native_transfer_drops_foreign_thumbnail_and_attestation():
    source, destination = UUID(int=1), UUID(int=2)
    ids = IdMap()
    ids.record(CARDS, str(source), str(destination))
    row = {
        "kind": "archimate",
        "data": {
            "xml": linked_xml(source),
            "thumbnail": "Foreign preview",
            "_thumbnail_xml_sha256": "untrusted",
            "zoom": 1.5,
        },
    }
    rewrite_native_diagram(row, RemapContext(ids=ids))
    assert str(destination) in row["data"]["xml"]
    assert row["data"]["card_refs"] == [str(destination)]
    assert row["data"]["zoom"] == 1.5
    assert "thumbnail" not in row["data"]
    assert "_thumbnail_xml_sha256" not in row["data"]


@pytest.mark.parametrize(
    "field,value", [("xml", None), ("xml", {}), ("thumbnail", {}), ("thumbnail", 1)]
)
def test_non_string_thumbnail_inputs_fail_closed(field, value):
    from app.services.archimate.native_data import native_response_data, prepare_native_data

    data = {"xml": linked_xml(), "thumbnail": "Preview", "zoom": 1.5} | {field: value}
    prepared = prepare_native_data(data)
    assert "thumbnail" not in prepared
    assert "_thumbnail_xml_sha256" not in prepared
    assert native_response_data(data).get("thumbnail") is None
    assert prepared["zoom"] == 1.5


def test_missing_thumbnail_does_not_hash_xml(monkeypatch):
    from app.services.archimate import native_data

    def unexpected_hash(_data):
        raise AssertionError("No thumbnail needs no attestation")

    monkeypatch.setattr(native_data, "_xml_digest", unexpected_hash)
    data = {"xml": linked_xml(), "zoom": 1.5}
    assert native_data.native_response_data(data) == data
    assert native_data.prepare_native_data(data) == data


def test_thumbnail_attestation_v1_binds_unicode_xml_thumbnail_and_key_context(monkeypatch):
    from app.services.archimate import native_data

    def key_for(context):
        assert context == b"archimate-thumbnail-v1"
        return b"known-test-key"

    monkeypatch.setattr(native_data, "derive_key", key_for)
    data = {
        "xml": "<model>È漢字</model>",
        "thumbnail": "data:image/svg+xml;utf8,<svg>✓</svg>",
        "card_refs": ["private-reference"],
        "zoom": 1.5,
    }
    digest = "e9a38ce12965dd6da7dabe5412727e4e4c2ef31199a7764406ca3ed81c09f252"
    prepared = native_data.prepare_native_data(data)
    assert prepared == {
        "xml": data["xml"],
        "thumbnail": data["thumbnail"],
        "zoom": 1.5,
        "_thumbnail_xml_sha256": digest,
    }
    assert native_data.native_response_data(prepared) == {
        "xml": data["xml"],
        "thumbnail": data["thumbnail"],
        "zoom": 1.5,
    }
    assert data["card_refs"] == ["private-reference"]
    assert "_thumbnail_xml_sha256" not in data
    assert native_data.prepare_native_data(data, previous=prepared) == prepared
    for field in ("xml", "thumbnail"):
        altered = prepared | {field: prepared[field] + "changed"}
        assert "thumbnail" not in native_data.native_response_data(altered)
    assert "thumbnail" not in native_data.prepare_native_data(
        data | {"xml": "<model>Different</model>"},
        previous=prepared,
    )
    assert "thumbnail" not in native_data.prepare_native_data(
        data,
        previous=prepared | {"_thumbnail_xml_sha256": "forged"},
    )
    replaced = native_data.prepare_native_data(
        data | {"thumbnail": "new preview"}, previous=prepared
    )
    assert native_data.native_response_data(replaced)["thumbnail"] == "new preview"


@pytest.mark.parametrize("attestation", [None, 42, "", "forged", "é"])
def test_thumbnail_rejects_missing_non_string_or_forged_attestation(attestation):
    from app.services.archimate.native_data import native_response_data

    data = {"xml": "<model/>", "thumbnail": "Preview", "_thumbnail_xml_sha256": attestation}
    assert native_response_data(data) == {"xml": "<model/>"}


def test_thumbnail_digest_without_xml_has_stable_empty_xml_contract(monkeypatch):
    from app.services.archimate import native_data

    monkeypatch.setattr(native_data, "derive_key", lambda _context: b"known-test-key")
    # The digest helper also has a deterministic contract for legacy missing XML.
    assert (
        native_data._xml_digest({"thumbnail": "Preview"})
        == "f540d6420cc460966faae25fb87984e34dc2b47e9b41a2220c8987bc7c4bea8b"
    )
