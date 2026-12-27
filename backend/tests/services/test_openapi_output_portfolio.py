"""Integer metadata for portfolio, resource and risk responses."""

import pytest

from app.main import app
from app.schemas.principle import PrincipleImportResult


@pytest.mark.parametrize(
    ("model", "path", "width", "low", "high"),
    [
        ("PpmTaskOut", "sort_order", "int32", -(2**31), 2**31 - 1),
        ("PpmBuildCostOut", "fiscal_year_start", "int32", 1, 12),
        ("PpmBuildCostOut", "page_size", "int32", 1, 10_000),
        ("PpmPublicDashboard", "health_schedule.additionalProperties", "int64", 0, 2**63 - 1),
        ("PrincipleImportResult", "row_index", "int64", 1 - 2**53, 2**53 - 1),
        ("RelationBulkResponse", "upserted", "int32", 0, 5000),
        ("ResourceListPage", "page_size", "int32", 1, 200),
        ("ResourceBulkDeleteResult", "deleted", "int32", 0, 500),
        ("RiskImportResponse", "skipped", "int32", 0, 2000),
        ("RiskListPage", "page", "int32", 1, 1_000_000),
        ("RiskMetricsOut", "initial_matrix.items.items", "int64", 0, 2**63 - 1),
        ("MitigationTaskOut", "lead_time_days", "int32", -(2**31), 2**31 - 1),
        ("SecurityOverviewOut", "compliance_scores.additionalProperties", "int32", 0, 100),
        ("ComplianceBundleOut", "score", "int32", 0, 100),
    ],
)
def test_response_integer_ranges(model: str, path: str, width: str, low: int, high: int) -> None:
    node = app.openapi()["components"]["schemas"][model]["properties"]
    for key in path.split("."):
        node = node[key]
    assert node["type"] == "integer"
    assert (node["format"], node["minimum"], node["maximum"]) == (width, low, high)


def test_documenting_echoed_row_keys_does_not_add_response_validation() -> None:
    result = PrincipleImportResult(row_index=2**53, status="failed")
    assert result.model_dump()["row_index"] == 2**53
