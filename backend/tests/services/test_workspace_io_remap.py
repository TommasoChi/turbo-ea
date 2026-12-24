"""Pure tests for the workspace-transfer id translation (#1246).

Every rule in ``remap.py`` is exercised here without a database; the round-trip
tests prove the wiring end to end.
"""

from __future__ import annotations

import copy
import uuid

import pytest

from app.services.bo_relationship_constants import (
    APPLICATION_RELATION,
    APPLICATION_TYPE,
    BO_RELATIONSHIP_KIND,
    BO_TYPE,
    ER_RELATION,
)
from app.services.compliance_scanner import compute_finding_key
from app.services.workspace_io import remap as rm

OLD_A = "aaaaaaaa-0000-0000-0000-000000000001"
OLD_B = "aaaaaaaa-0000-0000-0000-000000000002"
OLD_C = "aaaaaaaa-0000-0000-0000-000000000003"
NEW_A = "bbbbbbbb-0000-0000-0000-000000000001"
NEW_B = "bbbbbbbb-0000-0000-0000-000000000002"
NEW_C = "bbbbbbbb-0000-0000-0000-000000000003"
OLD_REL = "cccccccc-0000-0000-0000-000000000001"
NEW_REL = "dddddddd-0000-0000-0000-000000000001"
OLD_TAG = "eeeeeeee-0000-0000-0000-000000000001"
NEW_TAG = "ffffffff-0000-0000-0000-000000000001"


def _ids() -> rm.IdMap:
    ids = rm.IdMap()
    ids.record(rm.CARDS, OLD_A, NEW_A)
    ids.record(rm.CARDS, OLD_B, NEW_B)
    ids.record(rm.RELATIONS, OLD_REL, NEW_REL)
    ids.record(rm.TAGS, OLD_TAG, NEW_TAG)
    return ids


def _ctx(**kw) -> rm.RemapContext:
    return rm.RemapContext(ids=kw.pop("ids", _ids()), **kw)


def test_bo_snapshot_keeps_verified_links_before_their_nodes_are_accepted():
    old_link, new_link = str(uuid.uuid4()), str(uuid.uuid4())
    ids = _ids()
    ids.record(rm.CARDS, OLD_C, NEW_C)
    ids.record(rm.RELATIONS, old_link, new_link)
    ctx = _ctx(
        ids=ids,
        card_types={NEW_A: BO_TYPE, NEW_B: BO_TYPE, NEW_C: APPLICATION_TYPE},
        relation_details={
            NEW_REL: (ER_RELATION, NEW_A, NEW_B),
            new_link: (APPLICATION_RELATION, NEW_C, NEW_A),
        },
    )
    row = {
        "kind": BO_RELATIONSHIP_KIND,
        "data": {
            "nodes": {},
            "edges": {
                OLD_REL: {"id": OLD_REL, "source": OLD_A, "target": OLD_B, "cardinality": "1:n"}
            },
            "application_links": {
                old_link: {
                    "id": old_link,
                    "object_id": OLD_A,
                    "application": {"id": OLD_C, "name": "CRM"},
                    "is_master": True,
                }
            },
            "positions": {},
        },
    }
    tally = rm.rewrite_diagram_row(row, ctx)

    assert row["data"]["nodes"] == {}
    assert row["data"]["edges"] == {
        NEW_REL: {"id": NEW_REL, "source": NEW_A, "target": NEW_B, "cardinality": "1:n"}
    }
    assert row["data"]["application_links"] == {
        new_link: {
            "id": new_link,
            "object_id": NEW_A,
            "application": {"id": NEW_C, "name": "CRM"},
            "is_master": True,
        }
    }
    assert tally.counts == {rm.REMAPPED: 2}


def test_bo_snapshot_preserves_valid_nodes_and_positions_after_rejected_entries():
    ctx = _ctx(card_types={NEW_A: BO_TYPE, NEW_B: APPLICATION_TYPE})
    revision = str(uuid.uuid4())
    row = {
        "data": {
            "snapshot_revision": revision,
            "nodes": {
                OLD_B: {"id": OLD_B, "name": "Wrong card type"},
                OLD_C: {"id": OLD_C, "name": "Missing card"},
                OLD_A: {"id": OLD_A, "name": "Customer"},
            },
            "positions": {OLD_B: {"x": 1, "y": 2}, OLD_A: {"x": 3.5, "y": -2}},
        }
    }

    tally = rm.rewrite_bo_snapshot(row, ctx)

    assert row["data"]["nodes"] == {NEW_A: {"id": NEW_A, "name": "Customer"}}
    assert row["data"]["positions"] == {NEW_A: {"x": 3.5, "y": -2}}
    imported_revision = uuid.UUID(row["data"]["snapshot_revision"])
    assert imported_revision.version == 4
    assert str(imported_revision) != revision
    assert tally.counts == {rm.UNRESOLVED: 3, rm.REMAPPED: 1}
    assert tally.messages == ["BO diagram reference not found on destination"] * 3


@pytest.mark.parametrize(
    ("cardinality", "reversed_cardinality"), [("1:n", "n:1"), ("n:1", "1:n"), ("1:1", "1:1")]
)
def test_bo_snapshot_flips_asymmetric_cardinality_in_destination_direction(
    cardinality, reversed_cardinality
):
    ctx = _ctx(
        card_types={NEW_A: BO_TYPE, NEW_B: BO_TYPE},
        relation_details={NEW_REL: (ER_RELATION, NEW_B, NEW_A)},
    )
    row = {
        "data": {"edges": {OLD_REL: {"source": OLD_A, "target": OLD_B, "cardinality": cardinality}}}
    }

    assert rm.rewrite_bo_snapshot(row, ctx).counts == {rm.REMAPPED: 1}
    assert row["data"]["edges"] == {
        NEW_REL: {
            "id": NEW_REL,
            "source": NEW_B,
            "target": NEW_A,
            "cardinality": reversed_cardinality,
        }
    }


def test_bo_snapshot_rejects_unverified_edges_and_application_links_before_valid_ones():
    old_app, new_app = str(uuid.uuid4()), str(uuid.uuid4())
    old_link, new_link = str(uuid.uuid4()), str(uuid.uuid4())
    ids = _ids()
    ids.record(rm.CARDS, old_app, new_app)
    ids.record(rm.CARDS, OLD_C, NEW_C)
    ids.record(rm.RELATIONS, old_link, new_link)
    ctx = _ctx(
        ids=ids,
        card_types={NEW_A: BO_TYPE, NEW_B: BO_TYPE, NEW_C: BO_TYPE, new_app: APPLICATION_TYPE},
        relation_details={
            NEW_REL: (ER_RELATION, NEW_A, NEW_B),
            new_link: (APPLICATION_RELATION, new_app, NEW_A),
        },
    )
    edges = {}
    for details, source, target in [
        (None, OLD_A, OLD_B),
        ((APPLICATION_RELATION, NEW_A, NEW_B), OLD_A, OLD_B),
        ((ER_RELATION, NEW_A, NEW_C), OLD_A, OLD_B),
        ((ER_RELATION, NEW_A, NEW_B), old_app, OLD_B),
        ((ER_RELATION, NEW_A, NEW_B), OLD_A, old_app),
    ]:
        old, new = str(uuid.uuid4()), str(uuid.uuid4())
        ids.record(rm.RELATIONS, old, new)
        if details is not None:
            ctx.relation_details[new] = details
        edges[old] = {"source": source, "target": target}
    edges[str(uuid.uuid4())] = {"source": OLD_A, "target": OLD_B}
    edges[OLD_REL] = {"source": OLD_A, "target": OLD_B}

    links = {}
    for details, obj, app in [
        ((APPLICATION_RELATION, new_app, NEW_A), OLD_A, OLD_B),
        ((APPLICATION_RELATION, new_app, NEW_A), old_app, old_app),
        ((APPLICATION_RELATION, new_app, NEW_B), OLD_A, old_app),
        ((ER_RELATION, new_app, NEW_A), OLD_A, old_app),
    ]:
        old, new = str(uuid.uuid4()), str(uuid.uuid4())
        ids.record(rm.RELATIONS, old, new)
        ctx.relation_details[new] = details
        links[old] = {"object_id": obj, "application": {"id": app}}
    links[str(uuid.uuid4())] = {"object_id": OLD_A, "application": {"id": old_app}}
    links[old_link] = {"object_id": OLD_A, "application": {"id": old_app, "name": "CRM"}}
    row = {"data": {"edges": edges, "application_links": links}}

    tally = rm.rewrite_bo_snapshot(row, ctx)

    assert set(row["data"]["edges"]) == {NEW_REL}
    assert row["data"]["application_links"] == {
        new_link: {
            "id": new_link,
            "object_id": NEW_A,
            "application": {"id": new_app, "name": "CRM"},
        }
    }
    assert tally.counts == {rm.UNRESOLVED: 11, rm.REMAPPED: 2}


def test_bo_snapshot_remaps_route_only_and_geometry_only_links_in_destination_direction():
    old_route, new_route = str(uuid.uuid4()), str(uuid.uuid4())
    old_geometry, new_geometry = str(uuid.uuid4()), str(uuid.uuid4())
    ids = _ids()
    ids.record(rm.RELATIONS, old_route, new_route)
    ids.record(rm.RELATIONS, old_geometry, new_geometry)
    ctx = _ctx(
        ids=ids,
        card_types={NEW_A: BO_TYPE, NEW_B: BO_TYPE},
        relation_details={
            NEW_REL: (ER_RELATION, NEW_B, NEW_A),
            new_route: (ER_RELATION, NEW_A, NEW_B),
            new_geometry: (ER_RELATION, NEW_B, NEW_A),
        },
        source_er_ends={old_route: (NEW_A, NEW_B), old_geometry: (NEW_A, NEW_B)},
    )
    geometry = {
        "source": {"x": 1, "y": 2},
        "target": {"x": 3, "y": 4},
        "bends": [{"x": 5, "y": 6}, {"x": 7, "y": 8}],
    }
    row = {
        "data": {
            "edges": {OLD_REL: {"source": OLD_A, "target": OLD_B}},
            "edge_routes": {OLD_REL: "orthogonal", old_route: "straight"},
            "edge_geometry": {old_geometry: geometry},
        }
    }

    tally = rm.rewrite_bo_snapshot(row, ctx)

    assert row["data"]["edge_routes"] == {NEW_REL: "orthogonal", new_route: "straight"}
    assert row["data"]["edge_geometry"] == {
        new_geometry: {
            "source": geometry["target"],
            "target": geometry["source"],
            "bends": geometry["bends"][::-1],
        }
    }
    assert tally.counts == {rm.REMAPPED: 3}


def test_bo_snapshot_drops_layout_for_unverified_relation_ends():
    ctx = _ctx(
        card_types={NEW_A: BO_TYPE, NEW_B: BO_TYPE},
        relation_details={NEW_REL: (ER_RELATION, NEW_A, NEW_B)},
        source_er_ends={OLD_REL: (NEW_A, NEW_B)},
    )
    routes = {OLD_REL: "straight"}
    for details, ends in [
        ((ER_RELATION, NEW_A, NEW_B), (NEW_A, NEW_C)),
        ((ER_RELATION, NEW_A, NEW_B), (NEW_B, NEW_C)),
        ((APPLICATION_RELATION, NEW_A, NEW_B), (NEW_A, NEW_B)),
        (None, (NEW_A, NEW_B)),
        ((ER_RELATION, NEW_A, NEW_B), None),
    ]:
        old, new = str(uuid.uuid4()), str(uuid.uuid4())
        ctx.ids.record(rm.RELATIONS, old, new)
        routes[old] = "orthogonal"
        if details is not None:
            ctx.relation_details[new] = details
        if ends is not None:
            ctx.source_er_ends[old] = ends
    routes[str(uuid.uuid4())] = "straight"
    row = {
        "data": {
            # Reject this visible edge and its route even though the bundle relation is valid.
            "edges": {OLD_REL: {"source": OLD_A, "target": OLD_C}},
            "edge_routes": routes,
        }
    }

    tally = rm.rewrite_bo_snapshot(row, ctx)

    assert row["data"]["edges"] == {}
    assert "edge_routes" not in row["data"]
    assert tally.counts == {rm.UNRESOLVED: 8}


# ── canonical_uuid / IdMap ──────────────────────────────────────────────────


def test_canonical_uuid_accepts_only_the_dashed_form_and_lowercases_it():
    assert rm.canonical_uuid(OLD_A.upper()) == OLD_A
    assert rm.canonical_uuid(f"  {OLD_A} ") == OLD_A
    assert rm.canonical_uuid(uuid.UUID(OLD_A)) == OLD_A
    assert rm.canonical_uuid(None) is None
    assert rm.canonical_uuid("") is None
    assert rm.canonical_uuid("__empty__") is None
    assert rm.canonical_uuid("Process_1") is None
    assert rm.canonical_uuid(OLD_A.replace("-", "")) is None
    assert rm.canonical_uuid(f"{OLD_A}x") is None
    assert rm.canonical_uuid(f"x{OLD_A}") is None


def test_an_id_map_records_once_and_ignores_invalid_ids():
    ids = rm.IdMap()
    ids.record(rm.CARDS, OLD_A.upper(), NEW_A.upper())
    ids.record(rm.CARDS, OLD_A, NEW_B)  # first mapping wins
    ids.record(rm.CARDS, None, NEW_C)
    ids.record(rm.CARDS, OLD_C, "not-an-id")
    assert ids.cards == {OLD_A: NEW_A}
    assert ids.lookup(rm.CARDS, OLD_A.upper()) == NEW_A
    assert ids.lookup(rm.CARDS, OLD_C) is None
    assert ids.lookup(rm.CARDS, "nope") is None


def test_an_id_map_keeps_one_table_per_kind():
    ids = _ids()
    assert ids.table(rm.CARDS) is ids.cards
    assert ids.table(rm.RELATIONS) is ids.relations
    assert ids.table(rm.TAGS) is ids.tags
    assert ids.table(rm.USERS) is ids.users
    assert rm.USERS == "users"
    assert ids.lookup(rm.RELATIONS, OLD_A) is None
    assert ids.lookup(rm.TAGS, OLD_TAG) == NEW_TAG
    with pytest.raises(ValueError):
        ids.table("documents")


# ── RewriteTally ────────────────────────────────────────────────────────────


def test_a_tally_counts_merges_and_caps_its_messages():
    a = rm.RewriteTally()
    a.bump(rm.REMAPPED)
    a.bump(rm.REMAPPED, 2)
    for i in range(rm.MAX_MESSAGES + 5):
        a.note(f"m{i}")
    assert a.counts == {rm.REMAPPED: 3}
    assert len(a.messages) == rm.MAX_MESSAGES
    b = rm.RewriteTally()
    b.bump(rm.UNRESOLVED)
    b.note("from b")
    b.merge(a)
    assert b.counts == {rm.UNRESOLVED: 1, rm.REMAPPED: 3}
    assert b.messages[0] == "from b"
    assert len(b.messages) == rm.MAX_MESSAGES


def test_a_tally_has_changed_only_when_an_id_moved():
    t = rm.RewriteTally()
    assert not t.changed()
    t.bump(rm.UNRESOLVED)
    assert not t.changed()
    t.bump(rm.RELINKED_BY_NAME)
    assert t.changed()
    t2 = rm.RewriteTally()
    t2.bump(rm.REMAPPED)
    assert t2.changed()


# ── building the map ────────────────────────────────────────────────────────


def test_a_sheet_carries_source_ids_when_its_header_has_the_column():
    assert rm.bundle_carries_source_ids([{"name": "x", "source_id": None}])
    assert not rm.bundle_carries_source_ids([{"name": "x"}])
    assert rm.bundle_carries_source_ids([])  # nothing to map, nothing to fall back for


def test_backfill_maps_only_unmapped_rows_that_resolve():
    ids = rm.IdMap()
    ids.record(rm.CARDS, OLD_A, NEW_A)
    seen = []

    def resolve(row):
        seen.append(row["name"])
        return {"B": uuid.UUID(NEW_B)}.get(row["name"])

    rows = [
        {"name": "A", "source_id": OLD_A},  # already mapped — not resolved again
        {"name": "B", "source_id": OLD_B},
        {"name": "C", "source_id": OLD_C},  # does not resolve
        {"name": "D", "source_id": None},  # nothing to map
    ]
    rm.backfill(rows, ids, rm.CARDS, resolve)
    assert ids.cards == {OLD_A: NEW_A, OLD_B: NEW_B}
    assert seen == ["B", "C"]


def test_legacy_called_processes_map_through_their_reference():
    ids = rm.IdMap()
    ids.record(rm.CARDS, OLD_C, NEW_C)
    calls = []

    def resolve(ctype, ref):
        calls.append((ctype, ref))
        return {"Credit": uuid.UUID(NEW_A)}.get(ref)

    rows = [
        {
            "called_element": OLD_A,
            "business_process_id__ref": "Credit",
            "business_process_id__type": "BusinessProcess",
        },
        {"called_element": "Process_9", "business_process_id__ref": "X"},  # foreign
        {"called_element": OLD_B, "business_process_id__type": "BusinessProcess"},  # no ref
        {"called_element": OLD_B, "business_process_id__ref": "Gone"},  # no type
        {
            "called_element": OLD_B,
            "business_process_id__ref": "Gone",
            "business_process_id__type": "BusinessProcess",
        },
        {
            "called_element": OLD_C,  # already mapped
            "business_process_id__ref": "Credit",
            "business_process_id__type": "BusinessProcess",
        },
    ]
    rm.harvest_legacy_process_refs(rows, ids, resolve)
    assert ids.cards == {OLD_A: NEW_A, OLD_C: NEW_C}
    assert calls == [("BusinessProcess", "Credit"), ("BusinessProcess", "Gone")]


# ── primitives ──────────────────────────────────────────────────────────────


def test_map_id_translates_counts_and_leaves_everything_else():
    tally = rm.RewriteTally()
    table = _ids().cards
    assert rm.map_id(OLD_A, table, tally) == NEW_A
    assert rm.map_id(OLD_A.upper(), table, tally) == NEW_A
    assert rm.map_id(OLD_C, table, tally) == OLD_C  # unmapped — kept, counted
    assert rm.map_id(None, table, tally) is None
    assert rm.map_id("__empty__", table, tally) == "__empty__"
    assert tally.counts == {rm.REMAPPED: 2, rm.UNRESOLVED: 1}


def test_an_identity_mapping_is_not_counted_as_remapped():
    tally = rm.RewriteTally()
    assert rm.map_id(NEW_A, {NEW_A: NEW_A}, tally) == NEW_A
    assert tally.counts == {}


def test_list_and_dict_mappers_keep_shape_and_pass_malformed_values_through():
    tally = rm.RewriteTally()
    table = _ids().cards
    assert rm.map_id_list([OLD_A, "__empty__", OLD_B], table, tally) == [
        NEW_A,
        "__empty__",
        NEW_B,
    ]
    assert rm.map_id_list([], table, tally) == []
    assert rm.map_id_list(None, table, tally) is None
    assert rm.map_id_list("x", table, tally) == "x"
    assert rm.map_dict_values({"relX": [OLD_A], "relY": []}, table, tally) == {
        "relX": [NEW_A],
        "relY": [],
    }
    assert rm.map_dict_values(["x"], table, tally) == ["x"]
    assert tally.counts == {rm.REMAPPED: 3}


# ── DrawIO ──────────────────────────────────────────────────────────────────


def _cell(cell_id, card_id, card_type="Application", name="App", **extra):
    attrs = " ".join(f'{k}="{v}"' for k, v in extra.items())
    return (
        f'<object label="{name}" cardId="{card_id}" cardType="{card_type}" id="{cell_id}" '
        f'{attrs}><mxCell vertex="1" parent="1"/></object>'
    )


def _edge(edge_id, rel_id, source, target, rel_type="relAppToApp"):
    return (
        f'<object label="uses" relationType="{rel_type}" relationId="{rel_id}" id="{edge_id}">'
        f'<mxCell edge="1" parent="1" source="{source}" target="{target}"/></object>'
    )


def _model(*cells):
    return '<mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>' + (
        "".join(cells) + "</root></mxGraphModel>"
    )


def test_drawio_ids_are_rewritten_and_nothing_else_changes():
    xml = _model(
        _cell("v1", OLD_A),
        _cell("v2", OLD_B),
        '<object label="New" cardId="pending-1" id="v3"><mxCell vertex="1"/></object>',
        f'<object xcardId="{OLD_A}" id="v4"><mxCell vertex="1"/></object>',
        _edge("e1", OLD_REL, "v1", "v2"),
    )
    tally = rm.RewriteTally()
    out = rm.rewrite_drawio_xml(xml, _ids().cards, _ids().relations, tally)
    expected = (
        xml.replace(f'cardId="{OLD_A}" cardType', f'cardId="{NEW_A}" cardType')
        .replace(f'cardId="{OLD_B}"', f'cardId="{NEW_B}"')
        .replace(f'relationId="{OLD_REL}"', f'relationId="{NEW_REL}"')
    )
    assert out == expected
    assert f'xcardId="{OLD_A}"' in out
    assert 'cardId="pending-1"' in out
    assert tally.counts == {rm.REMAPPED: 3}


def test_an_unmapped_drawio_id_is_kept_and_counted():
    tally = rm.RewriteTally()
    xml = _model(_cell("v1", OLD_C))
    assert rm.rewrite_drawio_xml(xml, _ids().cards, {}, tally) == xml
    assert tally.counts == {rm.UNRESOLVED: 1}


def test_a_relation_id_is_looked_up_among_relations_not_cards():
    tally = rm.RewriteTally()
    xml = f'<object relationId="{OLD_A}"/>'
    assert rm.rewrite_drawio_xml(xml, _ids().cards, {}, tally) == xml
    assert tally.counts == {rm.UNRESOLVED: 1}


def test_compressed_payloads_are_recognised():
    assert rm.is_compressed_drawio('<mxfile><diagram id="p">7ZhNb</diagram></mxfile>')
    assert rm.is_compressed_drawio('<diagram name="x">\n  7ZhNb</diagram>')
    assert not rm.is_compressed_drawio('<mxfile><diagram id="p"><mxGraphModel/></diagram>')
    assert not rm.is_compressed_drawio("<mxGraphModel/>")


def test_a_cell_name_is_its_card_name_else_the_first_line_of_its_label():
    assert rm.cell_display_name("  SAP  ", "ignored") == "SAP"
    assert rm.cell_display_name(None, "Plain") == "Plain"
    assert rm.cell_display_name("", "<b>SAP &amp; Co</b><br>Cost: 3") == "SAP & Co"
    assert rm.cell_display_name("   ", "<div>  </div><div>Second</div>") == "Second"
    assert rm.cell_display_name(None, "Line<BR/>Next") == "Line"
    assert rm.cell_display_name(None, "<p>First</p>Next") == "First"
    assert rm.cell_display_name(None, None) == ""


def test_a_scan_reads_card_cells_and_relation_edges():
    xml = _model(
        _cell("v1", OLD_A.upper(), "Application", "Billing", cardName="Billing"),
        '<UserObject label="&lt;b&gt;HR&lt;/b&gt;" cardId="'
        + OLD_B
        + '" cardType="Organization"><mxCell id="inner-2" vertex="1"/></UserObject>',
        '<object label="free" id="v3"><mxCell vertex="1"/></object>',
        _edge("e1", OLD_REL, "v1", "inner-2", "relAppToOrg"),
        f'<object relationId="{OLD_REL}" relationType="x" source="a" target="b"/>',
    )
    scan = rm.scan_drawio_cells(xml)
    assert scan is not None
    assert scan.cards == [
        rm.DrawioCardCell(("v1",), OLD_A, "Application", "Billing"),
        rm.DrawioCardCell(("inner-2",), OLD_B, "Organization", "HR"),
    ]
    assert scan.edges == [
        rm.DrawioEdge(OLD_REL, "relAppToOrg", "v1", "inner-2"),
        rm.DrawioEdge(OLD_REL, "x", "a", "b"),
    ]


def test_a_cell_registers_both_its_outer_and_inner_ids():
    xml = (
        f'<root><object cardId="{OLD_A}" id="outer"><mxCell id="inner"/></object>'
        f'<object cardId="{OLD_B}" cardType="T"/></root>'
    )
    scan = rm.scan_drawio_cells(xml)
    assert scan.cards == [
        rm.DrawioCardCell(("outer", "inner"), OLD_A, "", ""),
        rm.DrawioCardCell((), OLD_B, "T", ""),
    ]


def test_malformed_xml_does_not_scan():
    assert rm.scan_drawio_cells("<mxGraphModel><root>") is None


def _legacy_ctx(**kw):
    return rm.RemapContext(ids=rm.IdMap(), legacy=True, **kw)


def test_legacy_cells_relink_by_type_and_name():
    scan = rm.DrawioScan(
        cards=[
            rm.DrawioCardCell(("v1",), OLD_A, "Application", "Billing"),
            rm.DrawioCardCell(("v1b",), OLD_A, "Application", "Billing"),  # same card twice
            rm.DrawioCardCell(("v2",), OLD_B, "Application", "Ghost"),
        ]
    )
    ctx = _legacy_ctx(cards_by_type_name={("Application", "billing"): [NEW_A]})
    tally = rm.RewriteTally()
    assert rm.infer_legacy_card_ids(scan, ctx, set(), tally) == {OLD_A: NEW_A}
    assert tally.counts == {rm.RELINKED_BY_NAME: 1, rm.UNRESOLVED: 1}
    assert tally.messages == ["diagram card 'Ghost' (Application) not found"]


def test_legacy_name_matches_are_typed():
    scan = rm.DrawioScan(cards=[rm.DrawioCardCell(("v1",), OLD_A, "Organization", "Billing")])
    ctx = _legacy_ctx(cards_by_type_name={("Application", "billing"): [NEW_A]})
    assert rm.infer_legacy_card_ids(scan, ctx, set(), rm.RewriteTally()) == {}


def test_legacy_ambiguity_is_settled_by_the_diagrams_own_cards():
    scan = rm.DrawioScan(
        cards=[
            rm.DrawioCardCell(("v1",), OLD_A, "Application", "CRM"),
            rm.DrawioCardCell(("v2",), OLD_B, "Application", "ERP"),
            rm.DrawioCardCell(("v3",), OLD_C, "Application", "Ledger"),
        ]
    )
    ctx = _legacy_ctx(
        cards_by_type_name={
            ("Application", "crm"): [NEW_A, NEW_C],
            ("Application", "erp"): [NEW_B, NEW_C],
            ("Application", "ledger"): [NEW_A, NEW_B],
        }
    )
    tally = rm.RewriteTally()
    found = rm.infer_legacy_card_ids(scan, ctx, {NEW_A, NEW_B}, tally)
    # CRM narrows to NEW_A, ERP to NEW_B; Ledger keeps two candidates.
    assert found == {OLD_A: NEW_A, OLD_B: NEW_B}
    assert tally.counts == {rm.RELINKED_BY_NAME: 2, rm.AMBIGUOUS: 1}
    assert tally.messages == ["diagram card 'Ledger' (Application) matches several cards"]


def test_legacy_ambiguity_with_no_hint_is_reported_not_guessed():
    scan = rm.DrawioScan(cards=[rm.DrawioCardCell(("v1",), OLD_A, "Application", "CRM")])
    ctx = _legacy_ctx(cards_by_type_name={("Application", "crm"): [NEW_A, NEW_C]})
    tally = rm.RewriteTally()
    assert rm.infer_legacy_card_ids(scan, ctx, set(), tally) == {}
    assert tally.counts == {rm.AMBIGUOUS: 1}


def test_legacy_cells_that_already_resolve_are_left_alone():
    scan = rm.DrawioScan(
        cards=[
            rm.DrawioCardCell(("v1",), NEW_A, "Application", "Billing"),
            rm.DrawioCardCell(("v2",), OLD_B, "Application", "Billing"),
        ]
    )
    ids = rm.IdMap()
    ids.record(rm.CARDS, OLD_B, NEW_B)
    ctx = rm.RemapContext(
        ids=ids,
        legacy=True,
        live_card_ids={NEW_A},
        cards_by_type_name={("Application", "billing"): [NEW_C]},
    )
    tally = rm.RewriteTally()
    assert rm.infer_legacy_card_ids(scan, ctx, set(), tally) == {}
    assert tally.counts == {}


def test_legacy_edges_relink_through_their_endpoints_in_either_direction():
    scan = rm.DrawioScan(
        cards=[
            rm.DrawioCardCell(("v1", "v1i"), OLD_A, "Application", "A"),
            rm.DrawioCardCell(("v2",), OLD_B, "Application", "B"),
        ],
        edges=[
            rm.DrawioEdge(OLD_REL, "relAppToApp", "v1i", "v2"),
            rm.DrawioEdge(OLD_REL, "relAppToApp", "v1", "v2"),  # same edge id again
            rm.DrawioEdge(OLD_C, "relAppToApp", "v2", "v1"),  # drawn backwards
            rm.DrawioEdge(OLD_TAG, "relOther", "v1", "v2"),  # no such relation
            rm.DrawioEdge(OLD_B, "relAppToApp", "v1", "nowhere"),
            rm.DrawioEdge(NEW_REL, "relAppToApp", "v1", "v2"),  # already live
        ],
    )
    other_rel = "dddddddd-0000-0000-0000-000000000002"
    ctx = _legacy_ctx(
        relations_by_ends={
            ("relAppToApp", NEW_A, NEW_B): NEW_REL,
            ("relAppToApp", NEW_B, NEW_C): other_rel,
        }
    )
    tally = rm.RewriteTally()
    found = rm.infer_legacy_relation_ids(scan, {OLD_A: NEW_A, OLD_B: NEW_B}, ctx, tally)
    assert found == {OLD_REL: NEW_REL, OLD_C: NEW_REL}
    assert tally.counts == {rm.RELINKED_BY_NAME: 2, rm.UNRESOLVED: 2}


def test_legacy_edges_prefer_the_relations_own_direction():
    scan = rm.DrawioScan(
        cards=[
            rm.DrawioCardCell(("v1",), OLD_A, "Application", "A"),
            rm.DrawioCardCell(("v2",), OLD_B, "Application", "B"),
        ],
        edges=[rm.DrawioEdge(OLD_REL, "relAppToApp", "v1", "v2")],
    )
    backwards = "dddddddd-0000-0000-0000-000000000009"
    ctx = _legacy_ctx(
        relations_by_ends={
            ("relAppToApp", NEW_B, NEW_A): backwards,
            ("relAppToApp", NEW_A, NEW_B): NEW_REL,
        }
    )
    found = rm.infer_legacy_relation_ids(scan, {OLD_A: NEW_A, OLD_B: NEW_B}, ctx, rm.RewriteTally())
    assert found == {OLD_REL: NEW_REL}


def test_a_diagram_row_is_rewritten_and_its_card_refs_recomputed():
    data = {
        "xml": _model(_cell("v1", OLD_A), _edge("e1", OLD_REL, "v1", "v1")),
        "thumbnail": "data:image/png;base64,AA",
        "card_refs": [OLD_A],
    }
    kwargs = {"id": uuid.uuid4(), "data": data}
    tally = rm.rewrite_diagram_row(kwargs, _ctx())
    assert f'cardId="{NEW_A}"' in data["xml"]
    assert f'relationId="{NEW_REL}"' in data["xml"]
    assert OLD_A not in data["xml"]
    assert data["card_refs"] == [NEW_A]
    assert data["thumbnail"] == "data:image/png;base64,AA"
    assert tally.counts == {rm.REMAPPED: 2}


def test_card_refs_are_only_written_when_the_diagram_had_them():
    data = {"xml": _model(_cell("v1", OLD_A))}
    rm.rewrite_diagram_row({"id": None, "data": data}, _ctx())
    assert "card_refs" not in data


def test_a_diagram_without_xml_is_left_alone():
    for data in (None, "x", {}, {"xml": ""}, {"xml": None}):
        assert rm.rewrite_diagram_row({"data": data}, _ctx()).counts == {}


def test_a_compressed_diagram_is_counted():
    data = {"xml": '<mxfile><diagram id="p">7ZhNb</diagram></mxfile>'}
    tally = rm.rewrite_diagram_row({"data": data}, _ctx())
    assert tally.counts == {rm.COMPRESSED: 1}


def test_a_legacy_diagram_relinks_by_name_using_its_own_hints():
    diagram_id = uuid.uuid4()
    xml = _model(
        _cell("v1", OLD_A, name="CRM"),
        _cell("v2", OLD_B, name="ERP"),
        _cell("v3", OLD_C, name="Ghost"),
        _edge("e1", OLD_REL, "v1", "v2"),
    )
    ctx = _legacy_ctx(
        cards_by_type_name={
            ("Application", "crm"): [NEW_A, NEW_C],
            ("Application", "erp"): [NEW_B],
        },
        relations_by_ends={("relAppToApp", NEW_A, NEW_B): NEW_REL},
        diagram_card_hints={str(diagram_id): {NEW_A}},
    )
    data = {"xml": xml}
    tally = rm.rewrite_diagram_row({"id": diagram_id, "data": data}, ctx)
    assert f'cardId="{NEW_A}"' in data["xml"]
    assert f'cardId="{NEW_B}"' in data["xml"]
    assert f'cardId="{OLD_C}"' in data["xml"]  # not found — left as it was
    assert f'relationId="{NEW_REL}"' in data["xml"]
    # Ghost is counted once, by the fallback — not again by the rewrite.
    assert tally.counts == {rm.RELINKED_BY_NAME: 3, rm.UNRESOLVED: 1}


def test_a_legacy_edge_between_a_relinked_and_a_live_card_resolves():
    xml = _model(
        _cell("v1", OLD_A, name="CRM"), _cell("v2", NEW_B), _edge("e1", OLD_REL, "v1", "v2")
    )
    ctx = _legacy_ctx(
        cards_by_type_name={("Application", "crm"): [NEW_A]},
        live_card_ids={NEW_B},
        relations_by_ends={("relAppToApp", NEW_A, NEW_B): NEW_REL},
    )
    data = {"xml": xml}
    rm.rewrite_diagram_row({"data": data}, ctx)
    assert f'relationId="{NEW_REL}"' in data["xml"]


def test_an_unparseable_legacy_diagram_is_counted_and_kept():
    data = {"xml": "<mxGraphModel><root>" + f'<object cardId="{OLD_A}">'}
    tally = rm.rewrite_diagram_row({"data": data}, _legacy_ctx())
    assert tally.counts == {rm.UNPARSEABLE: 1}
    assert OLD_A in data["xml"]


# ── BPM ─────────────────────────────────────────────────────────────────────


def test_bpmn_references_to_cards_are_rewritten_and_foreign_ones_kept():
    xml = (
        f'<bpmn:callActivity id="c1" calledElement="{OLD_A}"/>'
        f'<bpmn:task id="t1" turboea:processRef="{OLD_B}"/>'
        f'<bpmn:task id="t2" x:processRef="{OLD_C}"/>'
        '<bpmn:callActivity id="c2" calledElement="Proc_Other"/>'
        f'<bpmn:participant id="p" processRef="{OLD_A}"/>'
        f'<bpmn:task id="t3" xcalledElement="{OLD_A}"/>'
    )
    tally = rm.RewriteTally()
    out = rm.rewrite_bpmn_xml(xml, _ids(), tally)
    assert f'calledElement="{NEW_A}"' in out
    assert f'turboea:processRef="{NEW_B}"' in out
    assert f'x:processRef="{OLD_C}"' in out  # unmapped
    assert 'calledElement="Proc_Other"' in out
    assert f'processRef="{OLD_A}"/>' in out.split("participant")[1]
    assert f'xcalledElement="{OLD_A}"' in out
    assert tally.counts == {rm.REMAPPED: 2, rm.UNRESOLVED: 1}


def test_bpmn_rewrite_passes_non_text_through():
    tally = rm.RewriteTally()
    assert rm.rewrite_bpmn_xml(None, _ids(), tally) is None
    assert rm.rewrite_bpmn_xml("", _ids(), tally) == ""


def test_draft_links_are_translated_and_explicit_clears_survive():
    links = {
        "Task_1": {
            "application_id": OLD_A,
            "data_object_id": None,
            "it_component_id": OLD_B,
            "business_process_id": OLD_C,
            "organization_ids": [OLD_A, OLD_B],
            "custom_fields": {"note": OLD_A},
        },
        "Task_2": {"organization_ids": []},
        "Task_3": "garbage",
    }
    tally = rm.RewriteTally()
    out = rm.rewrite_draft_element_links(links, _ids(), tally)
    assert out == {
        "Task_1": {
            "application_id": NEW_A,
            "data_object_id": None,
            "it_component_id": NEW_B,
            "business_process_id": OLD_C,
            "organization_ids": [NEW_A, NEW_B],
            "custom_fields": {"note": OLD_A},
        },
        "Task_2": {"organization_ids": []},
        "Task_3": "garbage",
    }
    assert links["Task_1"]["application_id"] == OLD_A  # input untouched
    assert tally.counts == {rm.REMAPPED: 4, rm.UNRESOLVED: 1}
    assert rm.rewrite_draft_element_links(None, _ids(), tally) is None


def test_process_rows_rewrite_their_xml_links_and_called_element():
    kw = {"bpmn_xml": f'<x calledElement="{OLD_A}"/>'}
    assert rm.rewrite_process_diagram_row(kw, _ctx()).counts == {rm.REMAPPED: 1}
    assert kw["bpmn_xml"] == f'<x calledElement="{NEW_A}"/>'

    kw = {
        "bpmn_xml": f'<x turboea:processRef="{OLD_B}"/>',
        "draft_element_links": {"T": {"application_id": OLD_A}},
    }
    assert rm.rewrite_flow_version_row(kw, _ctx()).counts == {rm.REMAPPED: 2}
    assert kw["bpmn_xml"] == f'<x turboea:processRef="{NEW_B}"/>'
    assert kw["draft_element_links"] == {"T": {"application_id": NEW_A}}

    kw = {"bpmn_xml": "<x/>"}
    rm.rewrite_flow_version_row(kw, _ctx())
    assert "draft_element_links" not in kw

    kw = {"called_element": OLD_A}
    assert rm.rewrite_process_element_row(kw, _ctx()).counts == {rm.REMAPPED: 1}
    assert kw["called_element"] == NEW_A
    kw = {"called_element": "Process_1"}
    assert rm.rewrite_process_element_row(kw, _ctx()).counts == {}
    assert kw["called_element"] == "Process_1"


# ── saved reports, surveys, portals, bookmarks ─────────────────────────────


def test_every_report_key_that_holds_an_id_is_translated():
    config = {
        "center": OLD_A,
        "scopeIds": [OLD_A],
        "rowScopeIds": [OLD_B],
        "colScopeIds": [OLD_A, OLD_B],
        "filterOrgs": [OLD_B],
        "filterCtxs": [OLD_A, "__empty__"],
        "relToggledIds": [OLD_B],
        "relationFilters": {"relAppToOrg": [OLD_B]},
        "tagFilterIds": [OLD_TAG],
        "tagFilters": {"group": [OLD_TAG]},
        "drillStack": [{"cardId": OLD_A, "cardName": "A"}, {"cardName": "no id"}, "x"],
        "cardTypeKey": "Application",
        "attrFilters": {"status": [OLD_A]},
    }
    tally = rm.RewriteTally()
    out = rm.rewrite_saved_report_config(config, _ids(), tally)
    assert out == {
        "center": NEW_A,
        "scopeIds": [NEW_A],
        "rowScopeIds": [NEW_B],
        "colScopeIds": [NEW_A, NEW_B],
        "filterOrgs": [NEW_B],
        "filterCtxs": [NEW_A, "__empty__"],
        "relToggledIds": [NEW_B],
        "relationFilters": {"relAppToOrg": [NEW_B]},
        "tagFilterIds": [NEW_TAG],
        "tagFilters": {"group": [NEW_TAG]},
        "drillStack": [{"cardId": NEW_A, "cardName": "A"}, {"cardName": "no id"}, "x"],
        "cardTypeKey": "Application",
        # Not a named key — but a mapped id is a mapped id wherever it sits.
        "attrFilters": {"status": [NEW_A]},
    }
    assert config["center"] == OLD_A  # input untouched
    assert tally.counts == {rm.REMAPPED: 13}


def test_lifecycle_relation_toggles_are_card_ids():
    """``relToggledIds`` lists the Lifecycle report's cards whose relation rows
    were folded the other way. A named card-id key, so an id with no mapping
    is counted unresolved rather than walked past, and a tag id is never
    looked up in the tag table for it."""
    assert "relToggledIds" in rm.REPORT_CARD_ID_LIST_KEYS
    tally = rm.RewriteTally()
    out = rm.rewrite_saved_report_config(
        {"relToggledIds": [OLD_A, OLD_TAG], "relExpandAll": True}, _ids(), tally
    )
    assert out == {"relToggledIds": [NEW_A, OLD_TAG], "relExpandAll": True}
    assert tally.counts == {rm.REMAPPED: 1, rm.UNRESOLVED: 1}


def test_added_filter_fields_are_field_keys_never_rewritten():
    """``filterFields`` names metamodel field keys ("Add filter", #1425). A key
    that happens to spell a mapped id is still a key: the walk leaves it alone,
    counts nothing, and the rest of the config translates as before."""
    tally = rm.RewriteTally()
    config = {"filterFields": [OLD_A, OLD_TAG, "risk"], "scopeIds": [OLD_A]}
    out = rm.rewrite_saved_report_config(config, _ids(), tally)
    assert out == {"filterFields": [OLD_A, OLD_TAG, "risk"], "scopeIds": [NEW_A]}
    assert tally.counts == {rm.REMAPPED: 1}
    assert "filterFields" in rm.REPORT_KNOWN_KEYS


def test_field_conditions_are_typed_values_never_rewritten():
    """``attrConditions`` holds what a person typed (#1425). A needle that
    spells a mapped id is still text: neither the report walk nor the portal
    row's ``card_filters`` rewrite touches it. The map is chained so a value
    walked once too often would show."""
    ids = _ids()
    ids.record(rm.CARDS, NEW_A, NEW_C)
    tally = rm.RewriteTally()
    conditions = {"code": {"contains": OLD_A}, "ref": {"contains": NEW_A}, "n": {"min": 1}}
    config = {"attrConditions": conditions, "scopeIds": [OLD_A]}
    out = rm.rewrite_saved_report_config(config, ids, tally)
    assert out == {"attrConditions": conditions, "scopeIds": [NEW_A]}
    assert tally.counts == {rm.REMAPPED: 1}
    assert "attrConditions" in rm.REPORT_KNOWN_KEYS

    kw = {
        "filters": {
            "card_filters": {
                "attrConditions": {"code": {"contains": OLD_A}},
                "relationFilters": {"Organization": [OLD_A]},
            }
        }
    }
    assert rm.rewrite_portal_row(kw, _ctx(ids=ids)).counts == {rm.REMAPPED: 1}
    assert kw["filters"] == {
        "card_filters": {
            "attrConditions": {"code": {"contains": OLD_A}},
            "relationFilters": {"Organization": [NEW_A]},
        }
    }


def test_card_and_tag_ids_are_looked_up_in_their_own_tables():
    tally = rm.RewriteTally()
    out = rm.rewrite_saved_report_config(
        {"scopeIds": [OLD_TAG], "tagFilterIds": [OLD_A]}, _ids(), tally
    )
    assert out == {"scopeIds": [OLD_TAG], "tagFilterIds": [OLD_A]}
    assert tally.counts == {rm.UNRESOLVED: 2}


def test_a_report_without_config_keys_or_config_is_untouched():
    assert rm.rewrite_saved_report_config({"view": "chart"}, _ids(), rm.RewriteTally()) == {
        "view": "chart"
    }
    assert rm.rewrite_saved_report_config(None, _ids(), rm.RewriteTally()) is None
    kw = {"name": "x"}
    assert rm.rewrite_saved_report_row(kw, _ctx()).counts == {}
    assert kw == {"name": "x"}
    kw = {"config": {"center": OLD_A}}
    rm.rewrite_saved_report_row(kw, _ctx())
    assert kw == {"config": {"center": NEW_A}}


def test_survey_portal_and_bookmark_filters_are_translated():
    kw = {
        "target_filters": {
            "card_ids": [OLD_A],
            "related_ids": [OLD_B],
            "tag_ids": [OLD_TAG],
            "relation_type_key": "relAppToOrg",
        }
    }
    assert rm.rewrite_survey_row(kw, _ctx()).counts == {rm.REMAPPED: 3}
    assert kw["target_filters"] == {
        "card_ids": [NEW_A],
        "related_ids": [NEW_B],
        "tag_ids": [NEW_TAG],
        "relation_type_key": "relAppToOrg",
    }
    kw = {"filters": {"tag_ids": [OLD_TAG], "card_ids": [OLD_A]}}
    rm.rewrite_portal_row(kw, _ctx())
    assert kw["filters"] == {"tag_ids": [NEW_TAG], "card_ids": [NEW_A]}
    kw = {
        "filters": {
            "approval_statuses": ["APPROVED"],
            "card_filters": {
                "relationFilters": {"Organization": [OLD_A, "__empty__"]},
                "tagFilterIds": [OLD_TAG],
                "subtypeFilters": ["micro"],
            },
        }
    }
    assert rm.rewrite_portal_row(kw, _ctx()).counts == {rm.REMAPPED: 2}
    assert kw["filters"] == {
        "approval_statuses": ["APPROVED"],
        "card_filters": {
            "relationFilters": {"Organization": [NEW_A, "__empty__"]},
            "tagFilterIds": [NEW_TAG],
            "subtypeFilters": ["micro"],
        },
    }
    kw = {"filters": {"tagIds": [OLD_TAG], "relations": {"relX": ["Some App"]}}}
    rm.rewrite_bookmark_row(kw, _ctx())
    assert kw["filters"] == {"tagIds": [NEW_TAG], "relations": {"relX": ["Some App"]}}


def test_a_portal_filter_id_is_translated_exactly_once():
    """A chained map — the target's new id is also another source id — shows
    whether a value is walked again after its named rewrite: it must not be,
    or the card filter set and the legacy tags would point one hop too far."""
    ids = _ids()
    ids.record(rm.CARDS, NEW_A, NEW_C)
    ids.record(rm.TAGS, NEW_TAG, OLD_C)
    kw = {
        "filters": {
            "tag_ids": [OLD_TAG],
            "card_filters": {
                "relationFilters": {"Organization": [OLD_A]},
                "tagFilterIds": [OLD_TAG],
            },
        }
    }
    assert rm.rewrite_portal_row(kw, _ctx(ids=ids)).counts == {rm.REMAPPED: 3}
    assert kw["filters"] == {
        "tag_ids": [NEW_TAG],
        "card_filters": {
            "relationFilters": {"Organization": [NEW_A]},
            "tagFilterIds": [NEW_TAG],
        },
    }


OLD_TAG_2 = "eeeeeeee-0000-0000-0000-000000000002"
NEW_TAG_2 = "ffffffff-0000-0000-0000-000000000002"
UNKNOWN_TAG = "eeeeeeee-0000-0000-0000-000000000099"


def _tag_ids() -> rm.IdMap:
    ids = _ids()
    ids.record(rm.TAGS, OLD_TAG_2, NEW_TAG_2)
    return ids


def test_query_tags_are_translated_at_every_node_and_an_unknown_one_dropped():
    query = {
        "type": "Organization",
        "where": {"tags": [OLD_TAG.upper()], "subtype": ["bu"]},
        "related": [
            {
                "relation": "relOrgToApp",
                "type": "Application",
                "where": {"tags": [UNKNOWN_TAG, OLD_TAG_2]},
                "related": [
                    {
                        "relation": "relAppToITC",
                        "type": "ITComponent",
                        "where": {"lifecycle_phase": ["active"]},
                    }
                ],
            }
        ],
    }
    kw = {"name": "x", "query": query}
    tally = rm.rewrite_bookmark_row(kw, _ctx(ids=_tag_ids()))
    assert tally.counts == {rm.REMAPPED: 2, rm.UNRESOLVED: 1}
    assert kw == {
        "name": "x",
        "query": {
            "type": "Organization",
            "where": {"tags": [NEW_TAG], "subtype": ["bu"]},
            "related": [
                {
                    "relation": "relOrgToApp",
                    "type": "Application",
                    "where": {"tags": [NEW_TAG_2]},
                    "related": [
                        {
                            "relation": "relAppToITC",
                            "type": "ITComponent",
                            "where": {"lifecycle_phase": ["active"]},
                        }
                    ],
                }
            ],
        },
    }
    # The input is not mutated: the rewrite builds a new tree.
    assert query["where"]["tags"] == [OLD_TAG.upper()]


def test_a_query_tag_list_emptied_by_the_drop_goes_and_its_empty_where_with_it():
    ids = _tag_ids()
    tally = rm.RewriteTally()
    out = rm.rewrite_card_query_ids(
        {
            "type": "Application",
            "where": {"tags": [UNKNOWN_TAG, "not-an-id"]},
            "related": [
                {
                    "relation": "relAppToITC",
                    "type": "ITComponent",
                    "where": {"tags": [UNKNOWN_TAG], "subtype": ["saas"]},
                }
            ],
        },
        ids,
        tally,
    )
    assert out == {
        "type": "Application",
        "related": [
            {"relation": "relAppToITC", "type": "ITComponent", "where": {"subtype": ["saas"]}}
        ],
    }
    assert tally.counts == {rm.UNRESOLVED: 3}


def test_a_query_tag_that_maps_to_itself_is_kept_and_not_counted():
    ids = rm.IdMap()
    ids.record(rm.TAGS, OLD_TAG, OLD_TAG)
    tally = rm.RewriteTally()
    out = rm.rewrite_card_query_ids({"type": "A", "where": {"tags": [OLD_TAG]}}, ids, tally)
    assert out == {"type": "A", "where": {"tags": [OLD_TAG]}}
    assert tally.counts == {}


def test_a_query_with_no_tags_or_a_malformed_shape_is_untouched():
    ids = _tag_ids()
    for value in (
        None,
        "junk",
        ["junk"],
        {"type": "A"},
        {"type": "A", "where": {"subtype": ["x"]}},
        {"type": "A", "where": "junk", "related": "junk"},
        {"type": "A", "where": {"tags": "junk"}},
        {"type": "A", "related": ["junk", {"type": "B", "where": None}]},
    ):
        tally = rm.RewriteTally()
        assert rm.rewrite_card_query_ids(value, ids, tally) == value
        assert tally.counts == {}
    kw = {"query": None, "filters": {"tagIds": [OLD_TAG]}}
    rm.rewrite_bookmark_row(kw, _ctx())
    assert kw == {"query": None, "filters": {"tagIds": [NEW_TAG]}}


def test_query_cards_are_translated_at_two_nodes_and_an_unknown_one_dropped():
    query = {
        "type": "Organization",
        "where": {"cards": [OLD_A.upper()], "include_descendants": True, "tags": [OLD_TAG]},
        "related": [
            {
                "relation": "relOrgToApp",
                "type": "Application",
                "where": {"cards": [OLD_C, OLD_B], "include_descendants": True},
            }
        ],
    }
    kw = {"name": "x", "query": query}
    tally = rm.rewrite_bookmark_row(kw, _ctx())
    # OLD_A, OLD_TAG and OLD_B remapped; OLD_C has no target.
    assert tally.counts == {rm.REMAPPED: 3, rm.UNRESOLVED: 1}
    assert kw == {
        "name": "x",
        "query": {
            "type": "Organization",
            "where": {"cards": [NEW_A], "include_descendants": True, "tags": [NEW_TAG]},
            "related": [
                {
                    "relation": "relOrgToApp",
                    "type": "Application",
                    "where": {"cards": [NEW_B], "include_descendants": True},
                }
            ],
        },
    }
    assert query["where"]["cards"] == [OLD_A.upper()]


def test_a_query_card_list_emptied_by_the_drop_takes_include_descendants_with_it():
    tally = rm.RewriteTally()
    out = rm.rewrite_card_query_ids(
        {
            "type": "Application",
            "where": {"cards": [OLD_C], "include_descendants": True},
            "related": [
                {
                    "relation": "relAppToITC",
                    "type": "ITComponent",
                    "where": {
                        "cards": ["not-an-id"],
                        "include_descendants": True,
                        "subtype": ["saas"],
                    },
                },
                {
                    "relation": "relAppToOrg",
                    "type": "Organization",
                    "where": {"cards": [OLD_B, OLD_C], "include_descendants": False},
                },
            ],
        },
        _ids(),
        tally,
    )
    assert out == {
        "type": "Application",
        "related": [
            {"relation": "relAppToITC", "type": "ITComponent", "where": {"subtype": ["saas"]}},
            {
                "relation": "relAppToOrg",
                "type": "Organization",
                "where": {"cards": [NEW_B], "include_descendants": False},
            },
        ],
    }
    assert tally.counts == {rm.UNRESOLVED: 3, rm.REMAPPED: 1}


def test_a_negated_hop_that_loses_every_pick_is_removed_whole():
    """Left in place, "has none of these cards" would become "has no card of
    that type at all" — far narrower. Removing the hop (subtree included)
    widens the view instead."""
    tally = rm.RewriteTally()
    out = rm.rewrite_card_query_ids(
        {
            "type": "Organization",
            "related": [
                {
                    "relation": "relOrgToApp",
                    "type": "Application",
                    "negate": True,
                    "where": {"cards": [OLD_C], "include_descendants": True},
                    "related": [{"relation": "relAppToITC", "type": "ITComponent"}],
                },
                {"relation": "relOrgToInit", "type": "Initiative", "where": {"subtype": ["x"]}},
            ],
        },
        _ids(),
        tally,
    )
    assert out == {
        "type": "Organization",
        "related": [
            {"relation": "relOrgToInit", "type": "Initiative", "where": {"subtype": ["x"]}}
        ],
    }
    assert tally.counts == {rm.UNRESOLVED: 1}


def test_a_lone_negated_hop_that_loses_every_pick_takes_related_with_it():
    tally = rm.RewriteTally()
    out = rm.rewrite_card_query_ids(
        {
            "type": "Organization",
            "where": {"subtype": ["x"]},
            "related": [
                {
                    "relation": "relOrgToApp",
                    "type": "Application",
                    "negate": True,
                    "where": {"cards": ["not-an-id"]},
                }
            ],
        },
        _ids(),
        tally,
    )
    assert out == {"type": "Organization", "where": {"subtype": ["x"]}}
    assert tally.counts == {rm.UNRESOLVED: 1}


def test_a_negated_hop_with_a_surviving_pick_is_kept():
    tally = rm.RewriteTally()
    hop = {
        "relation": "relOrgToApp",
        "type": "Application",
        "negate": True,
        "where": {"cards": [OLD_C, OLD_B]},
    }
    out = rm.rewrite_card_query_ids({"type": "Organization", "related": [hop]}, _ids(), tally)
    assert out == {
        "type": "Organization",
        "related": [{**hop, "where": {"cards": [NEW_B]}}],
    }
    assert tally.counts == {rm.UNRESOLVED: 1, rm.REMAPPED: 1}


def test_a_positive_hop_that_loses_every_pick_keeps_the_hop_without_the_condition():
    tally = rm.RewriteTally()
    out = rm.rewrite_card_query_ids(
        {
            "type": "Organization",
            "related": [
                {"relation": "relOrgToApp", "type": "Application", "where": {"cards": [OLD_C]}},
                {
                    "relation": "relOrgToInit",
                    "type": "Initiative",
                    "negate": False,
                    "where": {"cards": [OLD_C]},
                },
            ],
        },
        _ids(),
        tally,
    )
    assert out == {
        "type": "Organization",
        "related": [
            {"relation": "relOrgToApp", "type": "Application"},
            {"relation": "relOrgToInit", "type": "Initiative", "negate": False},
        ],
    }
    assert tally.counts == {rm.UNRESOLVED: 2}


def test_a_negated_hop_losing_only_its_tags_is_kept():
    tally = rm.RewriteTally()
    out = rm.rewrite_card_query_ids(
        {
            "type": "Organization",
            "related": [
                {
                    "relation": "relOrgToApp",
                    "type": "Application",
                    "negate": True,
                    "where": {"tags": [UNKNOWN_TAG]},
                }
            ],
        },
        _ids(),
        tally,
    )
    assert out == {
        "type": "Organization",
        "related": [{"relation": "relOrgToApp", "type": "Application", "negate": True}],
    }
    assert tally.counts == {rm.UNRESOLVED: 1}


def test_a_negate_flag_on_the_start_node_never_drops_the_query():
    tally = rm.RewriteTally()
    out = rm.rewrite_card_query_ids(
        {"type": "A", "negate": True, "where": {"cards": [OLD_C]}}, _ids(), tally
    )
    assert out == {"type": "A", "negate": True}
    assert tally.counts == {rm.UNRESOLVED: 1}


def test_an_empty_related_list_stays_empty():
    tally = rm.RewriteTally()
    out = rm.rewrite_card_query_ids({"type": "A", "related": []}, _ids(), tally)
    assert out == {"type": "A", "related": []}


def test_an_emptied_tag_list_keeps_include_descendants_for_the_cards_left():
    tally = rm.RewriteTally()
    out = rm.rewrite_card_query_ids(
        {
            "type": "A",
            "where": {"tags": [UNKNOWN_TAG], "cards": [OLD_A], "include_descendants": True},
        },
        _ids(),
        tally,
    )
    assert out == {"type": "A", "where": {"cards": [NEW_A], "include_descendants": True}}
    assert tally.counts == {rm.UNRESOLVED: 1, rm.REMAPPED: 1}


def test_a_query_card_that_maps_to_itself_is_kept_and_not_counted():
    ids = rm.IdMap()
    ids.record(rm.CARDS, OLD_A, OLD_A)
    tally = rm.RewriteTally()
    out = rm.rewrite_card_query_ids({"type": "A", "where": {"cards": [OLD_A]}}, ids, tally)
    assert out == {"type": "A", "where": {"cards": [OLD_A]}}
    assert tally.counts == {}


def test_a_query_card_id_is_not_looked_up_in_the_tag_map_nor_a_tag_in_the_card_map():
    tally = rm.RewriteTally()
    out = rm.rewrite_card_query_ids(
        {"type": "A", "where": {"cards": [OLD_TAG, OLD_A], "tags": [OLD_A, OLD_TAG]}},
        _ids(),
        tally,
    )
    assert out == {"type": "A", "where": {"cards": [NEW_A], "tags": [NEW_TAG]}}
    assert tally.counts == {rm.UNRESOLVED: 2, rm.REMAPPED: 2}


def test_a_query_with_junk_cards_or_an_empty_where_is_untouched():
    for value in (
        {"type": "A", "where": {"cards": "junk", "include_descendants": True}},
        {"type": "A", "where": {}},
    ):
        tally = rm.RewriteTally()
        assert rm.rewrite_card_query_ids(value, _ids(), tally) == value
        assert tally.counts == {}


def test_filter_rows_without_their_column_or_with_junk_are_untouched():
    for fn, col in (
        (rm.rewrite_survey_row, "target_filters"),
        (rm.rewrite_portal_row, "filters"),
        (rm.rewrite_bookmark_row, "filters"),
        (rm.rewrite_bookmark_row, "query"),
    ):
        kw = {"name": "x"}
        assert fn(kw, _ctx()).counts == {}
        assert kw == {"name": "x"}
        kw = {col: None}
        fn(kw, _ctx())
        assert kw == {col: None}


# ── todos, compliance findings ─────────────────────────────────────────────


def test_card_ids_in_links_are_translated_and_other_ids_kept():
    survey = "99999999-0000-0000-0000-000000000001"
    ids = _ids()
    cases = {
        f"/cards/{OLD_A}": f"/cards/{NEW_A}",
        f"/cards/{OLD_A}?tab=2": f"/cards/{NEW_A}?tab=2",
        f"/ppm/{OLD_B}?tab=tasks": f"/ppm/{NEW_B}?tab=tasks",
        f"/surveys/{survey}/respond/{OLD_A}": f"/surveys/{survey}/respond/{NEW_A}",
        f"/grc/risks/{survey}": f"/grc/risks/{survey}",
        "/todos": "/todos",
    }
    for before, after in cases.items():
        assert rm.rewrite_link(before, ids, rm.RewriteTally()) == after


def test_an_unmapped_card_link_is_counted_but_an_unknown_module_id_is_not():
    tally = rm.RewriteTally()
    assert rm.rewrite_link(f"/cards/{OLD_C}", _ids(), tally) == f"/cards/{OLD_C}"
    assert tally.counts == {rm.UNRESOLVED: 1}
    tally = rm.RewriteTally()
    rm.rewrite_link(f"/grc/risks/{OLD_C}", _ids(), tally)
    assert tally.counts == {}
    tally = rm.RewriteTally()
    rm.rewrite_link(f"/ppm/{OLD_C}", _ids(), tally)
    assert tally.counts == {rm.UNRESOLVED: 1}


def test_link_rewrite_passes_non_text_through():
    assert rm.rewrite_link(None, _ids(), rm.RewriteTally()) is None
    assert rm.rewrite_link("", _ids(), rm.RewriteTally()) == ""
    kw = {"title": "x"}
    assert rm.rewrite_todo_row(kw, _ctx()).counts == {}
    kw = {"link": f"/cards/{OLD_A}"}
    assert rm.rewrite_todo_row(kw, _ctx()).counts == {rm.REMAPPED: 1}
    assert kw == {"link": f"/cards/{NEW_A}"}


def test_a_finding_key_is_recomputed_for_the_card_it_now_belongs_to():
    new_card = uuid.UUID(NEW_A)
    kw = {
        "scope_type": "card",
        "card_id": new_card,
        "regulation": "gdpr",
        "regulation_article": "Art. 30",
        "finding_key": compute_finding_key("card", OLD_A, "gdpr", "Art. 30"),
    }
    tally = rm.refresh_finding_key_row(kw, _ctx())
    assert kw["finding_key"] == compute_finding_key("card", new_card, "gdpr", "Art. 30")
    assert tally.counts == {rm.REMAPPED: 1}
    again = rm.refresh_finding_key_row(kw, _ctx())  # already right: nothing to do
    assert again.counts == {}
    assert rm.refresh_finding_key_row({"card_id": new_card}, _ctx()).counts == {}


def test_relation_answers_in_survey_responses_are_translated():
    kw = {
        "responses": {
            "relAppToOrg": {
                "current_value": [{"id": OLD_A, "name": "Sales"}],
                "new_value": [OLD_B, {"id": OLD_C, "name": "Gone"}, {"name": "no id"}],
                "confirmed": True,
            },
            "criticality": {"current_value": "high", "new_value": ["a", "b"]},
            "note": "junk",
        }
    }
    tally = rm.rewrite_survey_response_row(kw, _ctx())
    assert kw["responses"] == {
        "relAppToOrg": {
            "current_value": [{"id": NEW_A, "name": "Sales"}],
            "new_value": [NEW_B, {"id": OLD_C, "name": "Gone"}, {"name": "no id"}],
            "confirmed": True,
        },
        "criticality": {"current_value": "high", "new_value": ["a", "b"]},
        "note": "junk",
    }
    assert tally.counts == {rm.REMAPPED: 2, rm.UNRESOLVED: 1}
    empty = {"responses": None}
    assert rm.rewrite_survey_response_row(empty, _ctx()).counts == {}
    assert empty == {"responses": None}
    partial = {"responses": {"f": {"confirmed": False}}}
    rm.rewrite_survey_response_row(partial, _ctx())
    assert partial == {"responses": {"f": {"confirmed": False}}}


def test_a_legacy_diagram_counts_what_the_map_alone_translated():
    """A legacy bundle's ids come from the map too (harvested called
    processes, a backfilled row); the rewrite must report them or the heal
    path cannot tell the row changed."""
    ids = rm.IdMap()
    ids.record(rm.CARDS, OLD_A, NEW_A)
    ctx = rm.RemapContext(ids=ids, legacy=True)
    data = {"xml": _model(_cell("v1", OLD_A))}
    tally = rm.rewrite_diagram_row({"data": data}, ctx)
    assert f'cardId="{NEW_A}"' in data["xml"]
    assert tally.counts == {rm.REMAPPED: 1}
    assert tally.changed()


def test_a_mapped_id_is_replaced_wherever_a_config_holds_it():
    """A key no report has today still translates; an unknown UUID is not an
    id the walk can name, so it is neither touched nor counted."""
    unknown = "12345678-1234-1234-1234-123456789abc"
    tally = rm.RewriteTally()
    config = {
        "focusIds": [OLD_A, unknown],
        "nested": {"deeper": {"card": OLD_B.upper()}},
        "tag": OLD_TAG,
        OLD_A: "a key is never an id",
        "n": 3,
        "flag": None,
    }
    out = rm.rewrite_saved_report_config(config, _ids(), tally)
    assert out == {
        "focusIds": [NEW_A, unknown],
        "nested": {"deeper": {"card": NEW_B}},
        "tag": NEW_TAG,
        OLD_A: "a key is never an id",
        "n": 3,
        "flag": None,
    }
    assert tally.counts == {rm.REMAPPED: 3}
    assert rm.replace_mapped_ids(OLD_A, (_ids().cards,), rm.RewriteTally()) == NEW_A
    assert rm.replace_mapped_ids(7, (_ids().cards,), rm.RewriteTally()) == 7


def test_a_filter_key_no_one_listed_still_translates():
    kw = {"target_filters": {"owner_card_ids": [OLD_A]}}
    assert rm.rewrite_survey_row(kw, _ctx()).counts == {rm.REMAPPED: 1}
    assert kw["target_filters"] == {"owner_card_ids": [NEW_A]}


def test_a_legacy_diagram_reports_the_maps_moves_apart_from_its_own():
    """A diagram holding one card the map knows twice and one the name
    fallback places: remapped counts the map's two occurrences, relinked the
    fallback's one cell, and nothing twice."""
    ids = rm.IdMap()
    ids.record(rm.CARDS, OLD_A, NEW_A)
    ctx = rm.RemapContext(
        ids=ids, legacy=True, cards_by_type_name={("Application", "erp"): [NEW_B]}
    )
    data = {"xml": _model(_cell("v1", OLD_A), _cell("v2", OLD_A), _cell("v3", OLD_B, name="ERP"))}
    tally = rm.rewrite_diagram_row({"data": data}, ctx)
    assert tally.counts == {rm.REMAPPED: 2, rm.RELINKED_BY_NAME: 1}
    assert data["xml"].count(f'cardId="{NEW_A}"') == 2
    assert f'cardId="{NEW_B}"' in data["xml"]
    assert rm.count_mapped_drawio_ids(data["xml"], ids.cards, {}) == 0


def test_stakeholder_answers_in_survey_responses_are_left_as_they_are():
    # A stakeholder answer lists people. Its ids are user ids — even one that
    # happens to equal a mapped card id must never be rewritten into a card.
    people = [{"id": OLD_A, "display_name": "Ada"}, OLD_B]
    kw = {
        "responses": {
            "sh:observer": {"current_value": list(people), "new_value": list(people)},
            "relAppToOrg": {"new_value": [OLD_A]},
        }
    }
    tally = rm.rewrite_survey_response_row(kw, _ctx())
    assert kw["responses"]["sh:observer"] == {"current_value": people, "new_value": people}
    assert kw["responses"]["relAppToOrg"] == {"new_value": [NEW_A]}
    assert tally.counts == {rm.REMAPPED: 1}


def test_a_stacked_query_is_rewritten_on_every_line():
    """``all_of`` / ``any_of``: every line under the per-line rules — ids
    remapped, unknown ones dropped, a negated hop whose picks all vanished
    removed (on the second line) — and no line ever removed."""
    query = {
        "any_of": [
            {
                "all_of": [
                    {"type": "Application", "where": {"cards": [OLD_A], "tags": [OLD_TAG]}},
                    {
                        "type": "Application",
                        "related": [
                            {
                                "relation": "relAppToITC",
                                "type": "ITComponent",
                                "where": {"cards": [OLD_C]},
                                "negate": True,
                            },
                            {
                                "relation": "relAppToITC",
                                "type": "ITComponent",
                                "where": {"subtype": ["saas"]},
                            },
                        ],
                    },
                ]
            },
            {
                "type": "Organization",
                "related": [
                    {
                        "relation": "relOrgToApp",
                        "type": "Application",
                        "where": {"cards": [OLD_B, OLD_C], "tags": [UNKNOWN_TAG]},
                    }
                ],
            },
            {"type": "Initiative", "where": {"cards": [OLD_C], "include_descendants": True}},
        ]
    }
    kw = {"name": "x", "query": query}
    tally = rm.rewrite_bookmark_row(kw, _ctx())
    # OLD_A, OLD_TAG, OLD_B remapped; OLD_C three times and UNKNOWN_TAG unresolved.
    assert tally.counts == {rm.REMAPPED: 3, rm.UNRESOLVED: 4}
    assert kw == {
        "name": "x",
        "query": {
            "any_of": [
                {
                    "all_of": [
                        {"type": "Application", "where": {"cards": [NEW_A], "tags": [NEW_TAG]}},
                        {
                            "type": "Application",
                            "related": [
                                {
                                    "relation": "relAppToITC",
                                    "type": "ITComponent",
                                    "where": {"subtype": ["saas"]},
                                }
                            ],
                        },
                    ]
                },
                {
                    "type": "Organization",
                    "related": [
                        {
                            "relation": "relOrgToApp",
                            "type": "Application",
                            "where": {"cards": [NEW_B]},
                        }
                    ],
                },
                {"type": "Initiative"},
            ]
        },
    }
    assert query["any_of"][0]["all_of"][0]["where"]["cards"] == [OLD_A]


def test_a_top_level_all_of_is_rewritten_line_by_line():
    tally = rm.RewriteTally()
    out = rm.rewrite_card_query_ids(
        {
            "all_of": [
                {"type": "A", "where": {"cards": [OLD_B]}},
                {
                    "type": "A",
                    "related": [
                        {"relation": "r", "type": "B", "where": {"cards": [OLD_C]}, "negate": True}
                    ],
                },
            ]
        },
        _ids(),
        tally,
    )
    # The negated hop goes with its only pick; its line stays, hop-less.
    assert out == {"all_of": [{"type": "A", "where": {"cards": [NEW_B]}}, {"type": "A"}]}
    assert tally.counts == {rm.REMAPPED: 1, rm.UNRESOLVED: 1}


def test_a_malformed_stack_is_untouched():
    for value in (
        {"all_of": "junk"},
        {"any_of": ["junk", None]},
        {"any_of": [{"all_of": "junk"}, {"type": "A"}]},
    ):
        tally = rm.RewriteTally()
        assert rm.rewrite_card_query_ids(value, _ids(), tally) == value
        assert tally.counts == {}


def test_an_or_group_whose_start_picks_all_vanish_lists_its_whole_type():
    """Deliberate: the line keeps its place without the condition, so the
    ``any_of`` widens by every card of that type; the tally says why."""
    tally = rm.RewriteTally()
    out = rm.rewrite_card_query_ids(
        {
            "any_of": [
                {"type": "Application", "where": {"cards": [OLD_A]}},
                {
                    "type": "Organization",
                    "where": {"cards": [OLD_C], "include_descendants": True},
                    "related": [{"relation": "relOrgToApp", "type": "Application"}],
                },
            ]
        },
        _ids(),
        tally,
    )
    assert out == {
        "any_of": [
            {"type": "Application", "where": {"cards": [NEW_A]}},
            {
                "type": "Organization",
                "related": [{"relation": "relOrgToApp", "type": "Application"}],
            },
        ]
    }
    assert tally.counts == {rm.REMAPPED: 1, rm.UNRESOLVED: 1}


# ── matched columns (``via:<line>:<hop path>``) ─────────────────────────────

_VIA_COLUMNS = ["core_name", "via:0:1", "rel_Application", "via:1:0.0", 7]


def _negated_pick_view(pick: str) -> dict:
    """A view whose first hop is negated on ``pick``; ``via:0:1`` names the
    positive hop after it."""
    return {
        "name": "v",
        "columns": list(_VIA_COLUMNS),
        "query": {
            "any_of": [
                {
                    "type": "Organization",
                    "related": [
                        {
                            "relation": "relOrgToApp",
                            "type": "Application",
                            "negate": True,
                            "where": {"cards": [pick]},
                        },
                        {"relation": "relOrgToInit", "type": "Initiative"},
                    ],
                },
                {
                    "type": "Application",
                    "related": [
                        {
                            "relation": "relAppToITC",
                            "type": "ITComponent",
                            "related": [{"relation": "relItcToItc__out", "type": "ITComponent"}],
                        }
                    ],
                },
            ]
        },
    }


def test_a_dropped_hop_drops_the_views_matched_columns():
    """Removing the negated hop shifts ``via:0:1`` onto index 0: every
    matched column goes, the others stay in order."""
    kw = _negated_pick_view(OLD_C)
    rm.rewrite_bookmark_row(kw, _ctx())
    assert [h["relation"] for h in kw["query"]["any_of"][0]["related"]] == ["relOrgToInit"]
    assert kw["columns"] == ["core_name", "rel_Application", 7]


def test_matched_columns_stay_when_no_hop_is_dropped():
    kw = _negated_pick_view(OLD_A)
    rm.rewrite_bookmark_row(kw, _ctx())
    assert kw["query"]["any_of"][0]["related"][0]["where"] == {"cards": [NEW_A]}
    assert kw["columns"] == _VIA_COLUMNS


def test_a_dropped_hop_on_a_view_without_columns_adds_none():
    kw = _negated_pick_view(OLD_C)
    del kw["columns"]
    rm.rewrite_bookmark_row(kw, _ctx())
    assert "columns" not in kw


@pytest.mark.parametrize(
    ("query", "count"),
    [
        (None, 0),
        ("x", 0),
        ({"type": "A"}, 0),
        ({"type": "A", "related": [{"type": "B"}, {"type": "C", "related": [{}]}]}, 3),
        ({"all_of": [{"related": [{}]}, {"related": [{}, {}]}]}, 3),
        ({"any_of": [{"all_of": [{"related": [{}]}]}, {"related": [{"related": [{}]}]}]}, 3),
        ({"type": "A", "related": "x"}, 0),
    ],
)
def test_query_hop_count(query, count):
    assert rm.query_hop_count(query) == count


def test_without_via_columns_leaves_anything_but_a_list():
    assert rm.without_via_columns(None) is None
    assert rm.without_via_columns({"via:0:0": 1}) == {"via:0:0": 1}
    assert rm.without_via_columns(["via:0:0", "VIA:0:0", "x via:0:0"]) == ["VIA:0:0", "x via:0:0"]


# ── Decisions, SoAWs, their discussion and history: mention spans ───────────

OLD_USER = "12121212-0000-0000-0000-000000000001"
NEW_USER = "34343434-0000-0000-0000-000000000001"
DECISION = "56565656-0000-0000-0000-000000000001"


def _mention(kind: str, mention_id: str, text: str = "") -> str:
    return f'<span data-type="mention" data-kind="{kind}" data-id="{mention_id}">{text}</span>'


def _user_ids() -> rm.IdMap:
    ids = _ids()
    ids.record(rm.USERS, OLD_USER, NEW_USER)
    return ids


def test_mention_html_maps_cards_and_users_and_keeps_decisions():
    tally = rm.RewriteTally()
    html = (
        f"<p>{_mention('card', OLD_A, '@CRM')} {_mention('user', OLD_USER)} "
        f"{_mention('decision', DECISION)}</p>"
    )
    out = rm.rewrite_mention_html(html, _user_ids(), tally)
    assert out == (
        f"<p>{_mention('card', NEW_A, '@CRM')} {_mention('user', NEW_USER)} "
        f"{_mention('decision', DECISION)}</p>"
    )
    assert tally.counts == {"remapped": 2}


def test_mention_html_counts_unknown_cards_and_users_unresolved():
    tally = rm.RewriteTally()
    html = _mention("card", OLD_C) + _mention("user", OLD_USER)
    out = rm.rewrite_mention_html(html, _ids(), tally)
    assert out is html
    assert tally.counts == {"unresolved": 2}


@pytest.mark.parametrize("value", [None, 5, {"a": 1}, "<p>plain</p>"])
def test_mention_html_leaves_what_has_no_span(value):
    tally = rm.RewriteTally()
    assert rm.rewrite_mention_html(value, _ids(), tally) is value
    assert tally.counts == {}


def test_signatories_map_user_ids_and_keep_the_rest():
    tally = rm.RewriteTally()
    sigs = [
        {"user_id": OLD_USER, "display_name": "Ada", "status": "signed"},
        {"user_id": "demo-signer", "display_name": "Demo"},
        {"display_name": "No id"},
        "junk",
    ]
    assert rm.rewrite_signatories(sigs, _user_ids(), tally) == [
        {"user_id": NEW_USER, "display_name": "Ada", "status": "signed"},
        {"user_id": "demo-signer", "display_name": "Demo"},
        {"display_name": "No id"},
        "junk",
    ]
    assert tally.counts == {"remapped": 1}
    assert sigs[0]["user_id"] == OLD_USER


@pytest.mark.parametrize("value", [None, {"user_id": OLD_USER}, "x"])
def test_signatories_that_are_not_a_list_stay(value):
    assert rm.rewrite_signatories(value, _user_ids(), rm.RewriteTally()) is value


def test_rewrite_adr_row_covers_the_four_texts_and_the_signatories():
    kw = {
        "title": _mention("card", OLD_A),
        "context": _mention("card", OLD_A),
        "decision": f"<p>{_mention('user', OLD_USER)}</p>",
        "consequences": _mention("card", OLD_B),
        "alternatives_considered": None,
        "signatories": [{"user_id": OLD_USER, "display_name": "Ada"}],
    }
    tally = rm.rewrite_adr_row(kw, _ctx(ids=_user_ids()))
    assert kw == {
        "title": _mention("card", OLD_A),
        "context": _mention("card", NEW_A),
        "decision": f"<p>{_mention('user', NEW_USER)}</p>",
        "consequences": _mention("card", NEW_B),
        "alternatives_considered": None,
        "signatories": [{"user_id": NEW_USER, "display_name": "Ada"}],
    }
    assert tally.counts == {"remapped": 4}


def test_rewrite_adr_row_without_the_columns_adds_none():
    kw = {"title": "x"}
    assert rm.rewrite_adr_row(kw, _ctx()).counts == {}
    assert kw == {"title": "x"}


def test_rewrite_soaw_row_walks_each_section_content():
    kw = {
        "sections": {
            "1.1": {"content": _mention("card", OLD_A), "hidden": False},
            "custom_1": {"content": _mention("card", OLD_B), "title": "Mine"},
            "3.2": {"content": [[_mention("card", OLD_A)]]},
            "4.1": {"rows": [_mention("card", OLD_A)]},
            "5": "loose",
        },
        "signatories": [{"user_id": OLD_USER}],
    }
    tally = rm.rewrite_soaw_row(kw, _ctx(ids=_user_ids()))
    assert kw == {
        "sections": {
            "1.1": {"content": _mention("card", NEW_A), "hidden": False},
            "custom_1": {"content": _mention("card", NEW_B), "title": "Mine"},
            "3.2": {"content": [[_mention("card", OLD_A)]]},
            "4.1": {"rows": [_mention("card", OLD_A)]},
            "5": "loose",
        },
        "signatories": [{"user_id": NEW_USER}],
    }
    assert tally.counts == {"remapped": 3}


def test_soaw_sections_that_are_not_a_map_stay():
    assert rm.rewrite_soaw_sections(None, _ids(), rm.RewriteTally()) is None
    assert rm.rewrite_soaw_sections(["x"], _ids(), rm.RewriteTally()) == ["x"]


def test_rewrite_document_comment_row():
    kw = {"body": f"<p>{_mention('card', OLD_A)} {_mention('user', OLD_USER)}</p>"}
    tally = rm.rewrite_document_comment_row(kw, _ctx(ids=_user_ids()))
    assert kw == {"body": f"<p>{_mention('card', NEW_A)} {_mention('user', NEW_USER)}</p>"}
    assert tally.counts == {"remapped": 2}
    assert rm.rewrite_document_comment_row({}, _ctx()).counts == {}


def test_rewrite_document_history_row_walks_content_people_and_signatories():
    kw = {
        "content": {
            "title": "T",
            "decision": _mention("card", OLD_A),
            "sections": {"1.1": {"content": _mention("user", OLD_USER)}},
            "decision_makers": [{"user_id": OLD_USER, "name": "Ada"}, {"name": "Free"}],
            "participants": [{"user_id": None, "name": "Nobody"}],
        },
        "signatories": [{"user_id": OLD_USER, "display_name": "Ada"}],
    }
    tally = rm.rewrite_document_history_row(kw, _ctx(ids=_user_ids()))
    assert kw == {
        "content": {
            "title": "T",
            "decision": _mention("card", NEW_A),
            "sections": {"1.1": {"content": _mention("user", NEW_USER)}},
            "decision_makers": [{"user_id": NEW_USER, "name": "Ada"}, {"name": "Free"}],
            "participants": [{"user_id": None, "name": "Nobody"}],
        },
        "signatories": [{"user_id": NEW_USER, "display_name": "Ada"}],
    }
    assert tally.counts == {"remapped": 4}


def test_history_people_lists_map_users_and_keep_the_rest():
    out = rm.rewrite_history_content(
        {"participants": [{"user_id": OLD_USER, "name": "A"}, "x"], "n": 1},
        _user_ids(),
        rm.RewriteTally(),
    )
    assert out == {"participants": [{"user_id": NEW_USER, "name": "A"}, "x"], "n": 1}
    assert rm.rewrite_history_content(
        {"decision_makers": "odd"}, _user_ids(), rm.RewriteTally()
    ) == {"decision_makers": "odd"}
    # A ``user_id`` outside the people lists is not a person: left as it is.
    other = {"people": [{"user_id": OLD_USER}]}
    assert rm.rewrite_history_content(other, _user_ids(), rm.RewriteTally()) == other


@pytest.mark.parametrize("value", [None, [], "x"])
def test_history_content_that_is_not_a_map_stays(value):
    assert rm.rewrite_history_content(value, _ids(), rm.RewriteTally()) is value


def test_users_are_backfilled_like_any_kind():
    ids = rm.IdMap()
    rows = [{"source_id": OLD_USER, "email": "a@x"}, {"source_id": None, "email": "b@x"}]
    rm.backfill(rows, ids, rm.USERS, lambda row: NEW_USER if row["email"] == "a@x" else None)
    assert ids.users == {OLD_USER: NEW_USER}


# ── Stakeholder filters: user ids (#1481) ──────────────────────────────────

USER_1 = "11111111-0000-0000-0000-000000000001"
USER_2 = "11111111-0000-0000-0000-000000000002"
CARD_1 = "22222222-0000-0000-0000-000000000001"
CARD_9 = "22222222-0000-0000-0000-000000000009"
SH_UNKNOWN_USER = "11111111-0000-0000-0000-000000000099"


def _stakeholder_user_ids() -> rm.IdMap:
    """A chained map across tables: user U1 → U2, and the CARD map also knows
    both U1 and U2. A value walked twice, or looked up in the card table,
    comes out as a card id instead of ``USER_2``."""
    ids = rm.IdMap()
    ids.record(rm.USERS, USER_1, USER_2)
    ids.record(rm.CARDS, USER_1, CARD_1)
    ids.record(rm.CARDS, USER_2, CARD_9)
    return ids


def test_a_report_stakeholder_filter_follows_its_user_once():
    tally = rm.RewriteTally()
    config = {"stakeholderFilters": {"owner": [USER_1, "__empty__", SH_UNKNOWN_USER]}}
    out = rm.rewrite_saved_report_config(config, _stakeholder_user_ids(), tally)
    assert out == {"stakeholderFilters": {"owner": [USER_2, "__empty__", SH_UNKNOWN_USER]}}
    # The sentinel is no id; the unknown user is counted like an unknown card.
    assert tally.counts == {rm.REMAPPED: 1, rm.UNRESOLVED: 1}
    assert "stakeholderFilters" in rm.REPORT_KNOWN_KEYS
    assert rm.REPORT_USER_ID_MAP_KEYS == ("stakeholderFilters",)


def test_a_portal_stakeholder_preset_follows_its_user_once():
    kw = {"filters": {"card_filters": {"stakeholderFilters": {"sponsor": [USER_1]}}}}
    assert rm.rewrite_portal_row(kw, _ctx(ids=_stakeholder_user_ids())).counts == {rm.REMAPPED: 1}
    assert kw["filters"] == {"card_filters": {"stakeholderFilters": {"sponsor": [USER_2]}}}


def test_a_bookmark_stakeholder_facet_follows_its_user_once():
    kw = {
        "filters": {
            "stakeholders": {"owner": [USER_1, "__empty__"], "lead": [SH_UNKNOWN_USER]},
            "tagIds": [],
        }
    }
    tally = rm.rewrite_bookmark_row(kw, _ctx(ids=_stakeholder_user_ids()))
    assert kw["filters"] == {
        "stakeholders": {"owner": [USER_2, "__empty__"], "lead": [SH_UNKNOWN_USER]},
        "tagIds": [],
    }
    assert tally.counts == {rm.REMAPPED: 1, rm.UNRESOLVED: 1}


def test_the_survey_filters_take_no_user_keys():
    """``stakeholders`` is a named key on bookmarks only: elsewhere it is an
    unknown key, walked against cards and tags."""
    kw = {"target_filters": {"stakeholders": {"owner": [USER_1]}}}
    rm.rewrite_survey_row(kw, _ctx(ids=_stakeholder_user_ids()))
    assert kw["target_filters"] == {"stakeholders": {"owner": [CARD_1]}}


# ── Strictness edges ────────────────────────────────────────────────────────

_PML_REFUSED = "^unresolved PML card reference$"


def test_a_provider_id_that_is_not_text_is_dropped():
    ctx = _ctx(provider_card_ids={NEW_A})
    kwargs = {"items": {"a": {"provider_id": uuid.UUID(OLD_A)}, "b": {"provider_id": ""}}}
    tally = rm.rewrite_card_costs_row(kwargs, ctx)
    assert kwargs["items"] == {"a": {}, "b": {}}
    assert tally.counts == {rm.UNRESOLVED: 1}


def test_an_empty_pml_reference_stays_empty_and_a_bad_one_is_refused():
    assert rm.pml_card_id("", _ctx(), rm.RewriteTally()) == ""
    for value in ("not-an-id", OLD_C):
        with pytest.raises(ValueError, match=_PML_REFUSED):
            rm.pml_card_id(value, _ctx(), rm.RewriteTally())


@pytest.mark.parametrize(
    "historical",
    ["12345678-1234-8234-8234-123456789abc", "504d4c48-1234-4234-8234-123456789abc"],
)
def test_only_a_reserved_historical_id_is_kept_as_it_is(historical):
    ctx = _ctx(pml_historical_card_ids={historical})
    target = rm.pml_card_id(historical, ctx, rm.RewriteTally())
    assert target != historical
    assert target.startswith("504d4c48-")


def test_pml_configuration_translates_card_references_only():
    config = {
        "fields": [
            {"key": "vendor", "kind": "card_reference", "default": OLD_A},
            {"key": "owner", "kind": "card_reference"},
            {"key": "note", "kind": "text", "default": "free text"},
            {
                "key": "calc",
                "kind": "number",
                "calculation": {
                    "inputs": {"v": "vendor", "n": "note"},
                    "rules": [
                        {
                            "when": {
                                "conditions": [
                                    {"input": "v", "value": OLD_A},
                                    {"input": "n", "value": "free text"},
                                    {"condition": {"input": "v", "value": OLD_B}},
                                    {"input": "v"},
                                ]
                            }
                        }
                    ],
                },
            },
        ]
    }
    result, tally = rm.rewrite_pml_field_configuration(config, _ctx())
    fields = result["fields"]
    assert fields[0]["default"] == NEW_A
    assert "default" not in fields[1]
    assert fields[2]["default"] == "free text"
    assert fields[3]["calculation"]["rules"][0]["when"]["conditions"] == [
        {"input": "v", "value": NEW_A},
        {"input": "n", "value": "free text"},
        {"condition": {"input": "v", "value": NEW_B}},
        {"input": "v"},
    ]
    assert tally.counts == {rm.REMAPPED: 3}


def test_a_pml_row_rewrites_only_the_card_fields_it_holds():
    config = {
        "fields": [
            {"key": "vendor", "kind": "card_reference"},
            {"key": "absent", "kind": "card_reference"},
            {"key": "note", "kind": "text"},
        ]
    }
    ctx = _ctx(pml_configs={"s": config})
    kwargs = {"_pml_section": "s", "field_values": {"vendor": OLD_A, "note": "free text"}}
    rm.rewrite_pml_row(kwargs, ctx)
    assert kwargs == {"field_values": {"vendor": NEW_A, "note": "free text"}}
    bare = {"field_values": {"note": "x"}}
    assert rm.rewrite_pml_row(bare, ctx).counts == {}


def test_query_hops_add_up_across_groups_and_the_start_card():
    query = {"all_of": [{"related": [{}]}], "related": [{}]}
    assert rm.query_hop_count(query) == 2


def test_a_native_diagram_without_xml_is_refused_as_invalid():
    with pytest.raises(ValueError, match="Invalid Exchange XML"):
        rm.rewrite_native_diagram({"data": {}}, _ctx())


def test_a_native_diagram_rewrites_past_entries_that_name_nothing():
    from app.services.archimate.exchange_properties import (
        CARD_ID_DEFINITION,
        RELATION_ID_DEFINITION,
        RELATION_TYPE_DEFINITION,
        SYNC_DEFINITIONS,
        SYNC_INTENT_DEFINITION,
    )
    from app.services.archimate.sync_exchange import parse_sync_snapshot

    def props(**values):
        body = "".join(
            f'<property propertyDefinitionRef="{ref}"><value>{value}</value></property>'
            for ref, value in values.items()
        )
        return f"<properties>{body}</properties>" if body else ""

    def element(ident, card):
        return (
            f'<element identifier="{ident}" xsi:type="BusinessActor"><name>{ident}</name>'
            f"{props(**({CARD_ID_DEFINITION: card} if card else {}))}</element>"
        )

    def relation(ident, rel):
        values = {
            RELATION_ID_DEFINITION: rel,
            RELATION_TYPE_DEFINITION: "relX",
            SYNC_INTENT_DEFINITION: "inventory",
        }
        return (
            f'<relationship identifier="{ident}" xsi:type="Association" source="e1" target="e2">'
            f"{props(**(values if rel else {}))}</relationship>"
        )

    definitions = "".join(
        f'<propertyDefinition identifier="{ref}" type="string"><name>{name}</name>'
        "</propertyDefinition>"
        for ref, name in {CARD_ID_DEFINITION: "card", **SYNC_DEFINITIONS}.items()
    )
    xml = (
        '<model xmlns="http://www.opengroup.org/xsd/archimate/3.0/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" identifier="m"><name>M</name>'
        "<elements>"
        + element("e0", None)
        + element("e1", OLD_A)
        + element("e2", OLD_C)
        + "</elements><relationships>"
        + relation("r0", None)
        + relation("r1", OLD_REL)
        + relation("r2", OLD_TAG)
        + f"</relationships><propertyDefinitions>{definitions}</propertyDefinitions></model>"
    )
    kwargs = {"data": {"xml": xml}}
    tally = rm.rewrite_native_diagram(kwargs, _ctx())
    assert tally.counts == {rm.REMAPPED: 2, rm.UNRESOLVED: 2}
    assert kwargs["data"]["card_refs"] == [NEW_A]
    snapshot = parse_sync_snapshot(kwargs["data"]["xml"])
    assert snapshot.elements["e1"].card_reference == NEW_A
    assert str(snapshot.relationships["r1"].relation_id) == NEW_REL


def test_an_edge_without_a_relation_type_scans_as_empty():
    xml = f'<root><object relationId="{OLD_REL}"/></root>'
    scan = rm.scan_drawio_cells(xml)
    assert scan is not None
    assert [e.relation_type for e in scan.edges] == [""]


def test_a_rule_definition_moves_its_known_ids_and_counts_the_unknown():
    card, tag, user = (str(uuid.uuid4()) for _ in range(3))
    new_card, new_tag, new_user = (str(uuid.uuid4()) for _ in range(3))
    lost = str(uuid.uuid4())
    definition = {
        "conditions": {
            "mode": "all",
            "members": [
                {"field": "change.parent_id", "op": "changed_to", "value": card},
                {"field": "change.tags", "op": "changed_from", "value": [tag, lost]},
                {"field": "stakeholders.owner", "op": "not_has_user", "value": user},
                {"field": "parent_id", "op": "is_empty"},
            ],
        },
        "actions": [
            {"kind": "set_parent", "target": {"kind": "card", "card_id": lost}},
            {"kind": "set_tags", "tag_ids": tag},
            {"kind": "notify", "recipients": [{"kind": "user", "user_id": lost}]},
            {"kind": "set_field", "value": card},
            {"kind": "set_parent", "target": {"kind": "card"}},
            {"kind": "create_todo", "assignee": {"kind": "user"}},
        ],
    }
    original = copy.deepcopy(definition)
    ctx = rm.RemapContext(
        ids=rm.IdMap(cards={card: new_card}, tags={tag: new_tag}, users={user: new_user})
    )
    kwargs = {"definition": definition}

    tally = rm.rewrite_automation_rule_row(kwargs, ctx)

    members = kwargs["definition"]["conditions"]["members"]
    actions = kwargs["definition"]["actions"]
    assert [m.get("value") for m in members] == [new_card, [new_tag, lost], new_user, None]
    assert actions[0]["target"]["card_id"] == lost
    assert actions[1]["tag_ids"] == new_tag
    assert actions[2]["recipients"][0]["user_id"] == lost
    assert actions[3]["value"] == new_card  # not a named place: the deep walk finds it
    assert actions[4:] == original["actions"][4:]  # no id to translate
    assert tally.counts == {rm.REMAPPED: 5, rm.UNRESOLVED: 3}
    assert definition == original


# The deep walk maps every known id but counts nothing: only a named place reports a lost one.
@pytest.mark.parametrize(
    "node",
    [
        {"kind": "set_tags", "tag_ids": [SH_UNKNOWN_USER]},
        {"field": "parent_id", "op": "is", "value": SH_UNKNOWN_USER},
        {"field": "change.parent_id", "op": "changed_to", "value": SH_UNKNOWN_USER},
        {"field": "tags", "op": "has_any", "value": [SH_UNKNOWN_USER]},
        {"field": "change.tags", "op": "changed_to", "value": [SH_UNKNOWN_USER]},
    ],
    ids=["tag_ids", "parent_id", "change.parent_id", "tags", "change.tags"],
)
def test_a_rule_counts_a_lost_id_in_each_named_place(node):
    kwargs = {"definition": {"members": [node]}}

    tally = rm.rewrite_automation_rule_row(kwargs, _ctx())

    assert kwargs["definition"] == {"members": [node]}
    assert tally.counts == {rm.UNRESOLVED: 1}


def test_a_rule_value_under_another_field_and_operator_is_not_read_as_a_user():
    node = {"field": "name", "op": "is", "value": SH_UNKNOWN_USER}
    kwargs = {"definition": {"members": [node]}}

    tally = rm.rewrite_automation_rule_row(kwargs, _ctx())

    assert kwargs["definition"] == {"members": [node]}
    assert tally.counts == {}
