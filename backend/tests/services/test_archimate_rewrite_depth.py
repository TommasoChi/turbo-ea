"""Deep readable XML must fail safely before a server-side rewrite starts."""

from copy import deepcopy
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services.archimate.sync_exchange import (
    check_sync_limits,
    parse_sync_snapshot,
    with_local_name,
    with_sync_link,
)
from app.services.archimate.validate import validate_exchange
from tests.services.test_archimate_sync_exchange import MULTIVIEW


def nested_xml(xml, element_id, depth=1200):
    nodes = "".join(
        f'<node identifier="deep-{index}" xsi:type="Element" elementRef="{element_id}" '
        'x="0" y="0" w="120" h="60">'
        for index in range(depth)
    )
    return xml.replace("</view>", nodes + "</node>" * depth + "</view>", 1)


@pytest.mark.parametrize("rewrite", ["serialize", "link", "name"])
def test_excessive_xml_depth_is_readable_but_refused_before_rewriting(rewrite):
    xml = nested_xml(MULTIVIEW.read_text(encoding="utf-8"), "id-multi-actor")
    assert validate_exchange(xml) == []
    snapshot = parse_sync_snapshot(xml)
    appearance = deepcopy(snapshot.appearance)
    assert len(snapshot.nodes) >= 1200
    with pytest.raises(ValueError, match="depth"):
        if rewrite == "serialize":
            snapshot.to_xml()
        elif rewrite == "link":
            with_sync_link(snapshot, "id-multi-r1", None)
        else:
            with_local_name(snapshot, "id-multi-v1", "id-multi-n1", "Local name")
    assert snapshot.appearance == appearance
    assert snapshot.relationships["id-multi-r1"].sync_link is None


def test_excessive_xml_depth_uses_the_sync_limit_error_before_preview_hashing():
    from app.services.archimate.sync_preview import build_review
    from tests.services.test_archimate_sync_preview import XML, facts

    snapshot = parse_sync_snapshot(nested_xml(XML, "e"))
    for action in (
        lambda: check_sync_limits(snapshot),
        lambda: build_review(snapshot, facts(), []),
    ):
        with pytest.raises(HTTPException) as exc:
            action()
        assert exc.value.status_code == 422
        assert exc.value.detail["code"] == "sync_limit_exceeded"
        assert "depth" in exc.value.detail["message"]


def test_prepare_output_refuses_deep_xml_before_copying_or_changing_the_plan():
    from app.services.archimate.sync_apply import prepare_output
    from tests.services.test_archimate_sync_preview import XML

    xml = nested_xml(XML, "e")
    snapshot = parse_sync_snapshot(xml)
    plan = SimpleNamespace(operations=[])
    with pytest.raises(HTTPException) as exc:
        prepare_output(snapshot, plan, {}, xml)
    assert exc.value.status_code == 422
    assert exc.value.detail["code"] == "sync_limit_exceeded"
    assert snapshot.elements["e"].name == "Old"


def test_native_remap_refuses_deep_xml_without_mutating_the_import_row():
    from app.services.workspace_io.remap import IdMap, RemapContext, rewrite_native_diagram

    xml = nested_xml(MULTIVIEW.read_text(encoding="utf-8"), "id-multi-actor")
    row = {"kind": "archimate", "data": {"xml": xml, "card_refs": ["original"]}}
    before = deepcopy(row)
    with pytest.raises(ValueError, match="depth"):
        rewrite_native_diagram(row, RemapContext(ids=IdMap()))
    assert row == before


def test_ordinary_nested_xml_remains_rewritable():
    xml = nested_xml(MULTIVIEW.read_text(encoding="utf-8"), "id-multi-actor", depth=40)
    snapshot = parse_sync_snapshot(xml)
    check_sync_limits(snapshot)
    result = parse_sync_snapshot(with_sync_link(snapshot, "id-multi-r1", None))
    assert result.nodes.keys() == snapshot.nodes.keys()


@pytest.mark.parametrize("depth,denied", [(252, False), (253, True)])
def test_rewrite_depth_boundary_counts_the_whole_document(depth, denied):
    xml = nested_xml(MULTIVIEW.read_text(encoding="utf-8"), "id-multi-actor", depth=depth)
    snapshot = parse_sync_snapshot(xml)
    if denied:
        with pytest.raises(ValueError, match="depth"):
            snapshot.to_xml()
    else:
        assert parse_sync_snapshot(snapshot.to_xml()).nodes.keys() == snapshot.nodes.keys()
