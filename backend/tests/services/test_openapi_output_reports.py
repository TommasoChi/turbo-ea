"""Report metadata describes stored values and queries without revalidating responses."""

import pytest

from app.main import app
from app.schemas.cost_report import CostScopeResponse
from app.schemas.dashboard import DashboardCalendarResponse, LeaderboardResponse
from app.schemas.diagrams import DiagramVersionDetail
from app.schemas.integer_limits import output_range
from app.schemas.mutation_batch import MutationBatchListPage


def test_output_counts_preserve_full_precision_without_runtime_checks() -> None:
    total = CostScopeResponse.model_json_schema(mode="serialization")["properties"]["total"]
    assert total["minimum"] == 0
    assert total["maximum"] == 2**63 - 1
    assert total["format"] == "int64"
    assert CostScopeResponse(items=[], total=-1).total == -1


def test_revision_numbers_and_sizes_include_inherited_nullable_fields() -> None:
    props = DiagramVersionDetail.model_json_schema(mode="serialization")["properties"]
    restored, null = props["restored_from"]["anyOf"]
    assert null == {"type": "null"}
    for field in (props["version_no"], restored, props["page_count"], props["xml_chars"]):
        assert field["format"] == "int32"
        assert field["maximum"] == 2**31 - 1
    assert props["version_no"]["minimum"] == restored["minimum"] == 1
    assert props["page_count"]["minimum"] == props["xml_chars"]["minimum"] == 0


def test_echoed_limits_match_the_request_ranges_without_enforcing_them_again() -> None:
    board = LeaderboardResponse.model_json_schema(mode="serialization")["properties"]
    batch = MutationBatchListPage.model_json_schema(mode="serialization")["properties"]
    days = DashboardCalendarResponse.model_json_schema(mode="serialization")["properties"]["days"]
    for field, low, high in (
        (board["top"], 1, 50),
        (board["min_cards"], 1, 100),
        (days, 7, 366),
        (batch["page"], 1, 1_000_000),
        (batch["page_size"], 1, 200),
    ):
        assert (field["format"], field["minimum"], field["maximum"]) == ("int32", low, high)
    assert MutationBatchListPage(items=[], total=0, page=0, page_size=201).page_size == 201


def test_openapi_preserves_exact_integer_bounds_after_fastapi_conversion() -> None:
    total = app.openapi()["components"]["schemas"]["CostScopeResponse"]["properties"]["total"]
    assert total["minimum"] == 0
    assert total["maximum"] == 2**63 - 1
    assert "x-output-bounds" not in total


@pytest.mark.parametrize(("low", "high"), [(5, 4), (0, 2**63), (-(2**63) - 1, 0)])
def test_invalid_output_range_definitions_are_rejected(low: int, high: int) -> None:
    with pytest.raises(ValueError, match="signed 64-bit"):
        output_range(low, high)


def test_unbounded_values_are_not_declared_as_counts() -> None:
    schemas = app.openapi()["components"]["schemas"]
    for name, keys in (
        ("DashboardPlace", ("value",)),
        ("DashboardPoint", ("x", "y", "size")),
        ("ReportMetric", ("licensed_total", "actual_total")),
        ("MetricResultOut", ("licensed_total", "actual_total")),
        ("ImportIssueOut", ("row",)),
    ):
        for key in keys:
            field = schemas[name]["properties"][key]
            integer = next(s for s in field.get("anyOf", [field]) if s["type"] == "integer")
            assert {"minimum", "maximum", "format"}.isdisjoint(integer)
