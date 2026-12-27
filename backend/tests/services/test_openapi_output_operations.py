"""Response-only integer metadata for public, administrative and bulk operations."""

import pytest

from app.main import app
from app.schemas.adr import ADRImportResult


@pytest.mark.parametrize(
    ("model", "field", "format_", "minimum", "maximum"),
    [
        ("AuditLogPage", "page", "int32", 1, 1_000_000),
        ("AuditLogPage", "page_size", "int32", 1, 200),
        ("CalculationResponse", "execution_order", "int32", -(2**31), 2**31 - 1),
        ("RecalcFailureGroup", "count", "int64", 0, 2**63 - 1),
        ("StreamWatchResponse", "expires_in", "int32", 0, 300),
        ("CommunityItemOut", "size", "int32", 1, 20 * 1024 * 1024),
        ("McpSessionTokens", "expires_in", "int32", 0, 3600),
        ("MigrationOut", "file_size", "int64", 0, 2**63 - 1),
        ("PreviewPage", "offset", "int32", 0, 2**31 - 1),
        ("PreviewPage", "limit", "int32", 1, 10_000),
        ("ConnectionOut", "mapping_count", "int64", 0, 2**63 - 1),
        ("ADRImportResult", "row_index", "int64", -(2**53 - 1), 2**53 - 1),
        ("SyncSummary", "selected", "int64", 0, 2**63 - 1),
        ("SettingsOut", "max_cards_per_scan", "int32", 100, 20_000),
        ("SettingsOut", "notify_window_minutes", "int32", 0, 1440),
        ("BoApplicationPage", "total", "int64", 0, 2**63 - 1),
        ("BpmPublicStep", "sequence_order", "int32", -(2**31), 2**31 - 1),
        ("CardListResponse", "page_size", "int32", 1, 10_000),
        ("StakeholderBulkResult", "row_index", "int64", -(2**53 - 1), 2**53 - 1),
    ],
)
def test_output_integer_contract(model, field, format_, minimum, maximum):
    prop = app.openapi()["components"]["schemas"][model]["properties"][field]
    if "anyOf" in prop:
        assert {"type": "null"} in prop["anyOf"]
        prop = next(item for item in prop["anyOf"] if item["type"] == "integer")
    assert prop["type"] == "integer"
    assert prop["format"] == format_
    assert prop["minimum"] == minimum
    assert prop["maximum"] == maximum


def test_output_metadata_does_not_validate_a_historical_row_key():
    result = ADRImportResult(row_index=2**53, status="skipped")
    assert result.row_index == 2**53
