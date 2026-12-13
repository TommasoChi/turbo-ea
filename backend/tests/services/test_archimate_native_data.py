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
