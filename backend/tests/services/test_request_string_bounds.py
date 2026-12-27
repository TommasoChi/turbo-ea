"""Bounds documented on the string branch must agree with the stored field."""

import pytest
from pydantic import ValidationError
from sqlalchemy import String

from app.main import app
from app.models.base import Base
from app.schemas.card import CardCreate, CardUpdate
from app.schemas.eol_custom import EolCustomCycleCreate, EolCustomProductUpdate
from app.schemas.ppm import PpmTaskUpdate


def _string_length(model: str, field: str) -> int:
    schema = app.openapi()["components"]["schemas"][model]["properties"][field]
    branch = next(item for item in schema.get("anyOf", [schema]) if item["type"] == "string")
    length = branch["maxLength"]
    assert isinstance(length, int)
    return length


# Only direct projections. Some similarly named fields are synthesized or have
# an independent format limit. Keep the expected lengths in SQLAlchemy.
@pytest.mark.parametrize(
    ("table", "models", "fields"),
    [
        (
            "cards",
            "CardCreate CardBulkCreateItem CardResponse",
            "type name subtype alias external_id parent_label",
        ),
        (
            "cards",
            "CardUpdate CardBulkFields",
            "name subtype alias external_id parent_label status",
        ),
        (
            "cards",
            "CardResponse",
            "approval_status reference lifecycle_stage status created_via updated_via",
        ),
        (
            "cards",
            "ArchiveImpactCardRef ArchiveImpactChild DescendantRelationRow",
            "name type subtype",
        ),
        (
            "cards",
            "CardQueryMatchCard OrganizationConeRootResponse InheritedPermissionPosition",
            "name",
        ),
        ("bookmarks", "BookmarkCreate BookmarkUpdate", "name card_type visibility"),
        ("documents", "DocumentCreate DocumentUpdate", "name type"),
        ("file_attachments", "FileAttachmentUpdate ResourceOut", "name category"),
        ("tags", "TagUpdate TagRef", "name color"),
        ("tag_groups", "TagGroupUpdate ApprovalMissingTagGroup", "name"),
        ("cards", "CardRef", "type name subtype"),
        ("cards", "ReportRow", "type name alias"),
        ("cards", "ProviderCandidateOut ReportAggregate", "name"),
        ("users", "LeaderboardUser", "display_name"),
        (
            "stakeholders",
            "StakeholderCreate StakeholderBulkOperation StakeholderRef StakeholderReplaceResponse",
            "role",
        ),
        ("todos", "TodoUpdate", "status"),
        ("web_portals", "WebPortalCreate WebPortalUpdate", "name slug card_type view access_mode"),
        ("saved_reports", "SavedReportCreate SavedReportUpdate", "name visibility"),
        ("saved_reports", "SavedReportCreate", "report_type"),
        ("diagrams", "DiagramCreate DiagramUpdate", "name kind"),
        ("diagrams", "DiagramCreate", "viewpoint_key"),
        ("diagram_groups", "GroupCreate GroupUpdate", "name color"),
        ("diagram_versions", "DiagramVersionSummary DiagramVersionDetail", "saved_via"),
        (
            "enterprise_objects",
            "EnterpriseObjectCreate EnterpriseObjectPatch",
            "name icon color layer",
        ),
        ("enterprise_objects", "EnterpriseObjectCreate", "key"),
        ("enterprise_object_card_mappings", "CardMappingCreate", "card_type_key"),
        ("archimate_viewpoints", "ViewpointCreate ViewpointPatch", "name icon layer"),
        ("archimate_viewpoint_objects", "ViewpointObjectCreate", "enterprise_object_key"),
        ("archimate_viewpoint_examples", "ViewpointExampleCreate", "name"),
        ("ea_principles", "PrincipleUpdate", "title"),
        ("architecture_decisions", "ADRUpdate", "status"),
        ("card_type_categories", "CardTypeCategoryCreate CardTypeCategoryUpdate", "color"),
        ("statement_of_architecture_works", "SoAWCreate SoAWUpdate", "name status"),
        (
            "stakeholder_role_definitions",
            "StakeholderRoleCreate StakeholderRoleUpdate",
            "color label",
        ),
        ("roles", "RoleCreate RoleUpdate", "color label"),
        ("users", "UserCreate UserUpdate", "display_name role"),
        ("users", "UserBulkUpdateFields", "role"),
        ("surveys", "SurveyCreate SurveyUpdate", "name target_type_key"),
        (
            "compliance_findings",
            "ComplianceFindingCreate ComplianceFindingDetailUpdate ComplianceFindingOut",
            "category regulation regulation_article severity status",
        ),
        (
            "compliance_findings",
            "ComplianceFindingDecisionUpdate ComplianceFindingBulkDecisionUpdate "
            "ComplianceFindingOut",
            "decision",
        ),
        ("compliance_findings", "ComplianceFindingOut", "scope_type"),
        ("turbolens_assessments", "TurboLensAssessmentCreate TurboLensAssessmentUpdate", "title"),
        ("turbolens_analysis_runs", "TurboLensAnalysisRunOut SecurityScanRunOut", "status"),
        ("turbolens_vendor_analysis", "VendorAnalysisOut", "vendor_name category sub_category"),
        (
            "turbolens_vendor_hierarchy",
            "VendorHierarchyOut",
            "canonical_name vendor_type category sub_category",
        ),
        (
            "turbolens_duplicate_clusters",
            "DuplicateClusterOut TurboLensDuplicateStatusUpdate",
            "status",
        ),
        (
            "turbolens_modernization_assessments",
            "ModernizationOut",
            "target_type card_name modernization_type effort priority status",
        ),
        ("ppm_tasks", "PpmTaskCreate PpmTaskUpdate PpmTaskOut", "external_url external_ref"),
        ("ppm_wbs", "PpmWbsCreate PpmWbsUpdate PpmWbsOut", "external_url external_ref"),
        (
            "eol_custom_products",
            "EolCustomProductCreate EolCustomProductUpdate EolCustomProductOut",
            "title link eol_category",
        ),
        (
            "eol_custom_cycles",
            "EolCustomCycleCreate EolCustomCycleUpdate EolCustomCycleOut",
            "cycle latest",
        ),
        ("servicenow_connections", "ConnectionUpdate ConnectionOut", "name instance_url auth_type"),
        (
            "servicenow_mappings",
            "MappingUpdate MappingOut",
            "card_type_key snow_table sync_direction sync_mode",
        ),
        (
            "servicenow_field_mappings",
            "FieldMappingIn FieldMappingOut",
            "snow_field turbo_field transform_type",
        ),
        ("servicenow_sync_runs", "SyncRunOut", "direction status"),
        (
            "servicenow_staged_records",
            "app__api__v1__servicenow__StagedRecordOut",
            "action status snow_sys_id",
        ),
        (
            "staged_records",
            "app__api__v1__migration__StagedRecordOut",
            "source_type entity_kind action status",
        ),
        ("migrations", "MigrationOut", "name source_type file_hash snapshot_version status"),
        (
            "workspace_transfers",
            "WorkspaceTransferOut",
            "filename source_app_version format_version status",
        ),
        ("calculations", "CalculationResponse", "name target_type_key target_field_key"),
        (
            "audit_log",
            "AuditLogEntryOut",
            "category action outcome actor_email subject_email "
            "target_type target_id target_label ip user_agent origin impersonated_role",
        ),
        ("cost_item_types", "CostItemTypeOut", "key label"),
        ("license_types", "LicenseTypeOut", "metric_key key label"),
        ("license_metrics", "LicenseMetricOut", "key label"),
        ("automations_rules", "RuleOut", "name subject_type template_key last_outcome"),
        ("automations_runs", "RunOut", "subject_type subject_name trigger_kind state"),
        ("risk_mitigation_tasks", "MitigationTaskOut", "reference title"),
        ("risks", "RiskOut", "reference title source_ref created_via updated_via"),
        ("mutation_batches", "MutationBatchOut", "tool_name origin"),
        ("events", "MutationBatchEvent", "event_type entity_type"),
    ],
)
def test_openapi_documents_column_length(table: str, models: str, fields: str):
    columns = Base.metadata.tables[table].c
    for model in models.split():
        for field in fields.split():
            column_type = columns[field].type
            assert isinstance(column_type, String), (model, field)
            assert _string_length(model, field) == column_type.length, (model, field)


@pytest.mark.parametrize("model", ["DashboardCreate", "DashboardUpdate"])
def test_role_list_keeps_item_and_collection_limits(model: str):
    field = app.openapi()["components"]["schemas"][model]["properties"]["allowed_roles"]
    roles = next(item for item in field.get("anyOf", [field]) if item["type"] == "array")
    assert roles["maxItems"] == 50
    assert roles["items"]["maxLength"] == 50


def test_storage_metadata_does_not_change_request_parsing():
    name = "x" * 501
    assert CardCreate.model_validate({"type": "Application", "name": name}).name == name
    assert CardUpdate.model_validate({"alias": None}).model_dump(exclude_unset=True) == {
        "alias": None
    }
    assert CardUpdate.model_validate({}).model_dump(exclude_unset=True) == {}


def test_normalized_values_keep_their_existing_validation():
    label = "a" * 200
    assert PpmTaskUpdate.model_validate({"external_ref": f" {label} "}).external_ref == label
    with pytest.raises(ValidationError, match="Display name must be at most 200"):
        PpmTaskUpdate.model_validate({"external_ref": label + "x"})
    assert _string_length("EolCustomProductUpdate", "description") == 5000
    with pytest.raises(ValidationError, match="must be at most 5000"):
        EolCustomProductUpdate(description="x" * 5001)


def test_date_aliases_and_boolean_milestones_remain_distinct():
    assert _string_length("EolCustomCycleCreate", "releaseDate") == 10
    assert _string_length("EolCustomCycleCreate", "eol") == 10
    cycle = EolCustomCycleCreate.model_validate(
        {"cycle": "1", "releaseDate": "2026-03-04", "eol": False}
    )
    assert cycle.release_date == "2026-03-04"
    assert cycle.eol is False


@pytest.mark.parametrize(
    "model",
    [
        "ApprovalMissingTagGroup",
        "ArchiveImpactCardRef",
        "ArchiveImpactChild",
        "ArchiveImpactRelatedCard",
        "RestoreImpactPassenger",
        "CardQueryMatchCard",
        "DescendantRelationVia",
        "DescendantRelationRow",
        "CostItemTypeOut",
        "LicenseMetricOut",
        "LicenseTypeOut",
        "LeaderboardUser",
        "ProviderCandidateOut",
        "ReportRow",
        "ReportAggregate",
        "StakeholderReplaceResponse",
    ],
)
def test_serialized_row_ids_document_canonical_uuid_length(model: str):
    assert _string_length(model, "id") == 36


def test_bulk_archive_documents_input_and_output_uuid_lengths():
    schemas = app.openapi()["components"]["schemas"]
    output = schemas["CardBulkArchiveResponse"]["properties"]["archived_card_ids"]
    assert output["items"]["maxLength"] == 36
    request = schemas["CardBulkArchiveRequest"]["properties"]["card_ids"]
    assert request["maxItems"] == 10_000
    assert request["items"]["maxLength"] == 45


def test_dashboard_serializes_card_keys_labels_and_calendar_days():
    assert _string_length("DashboardPoint", "card") == 36
    assert _string_length("DashboardCalendarRow", "key") == 10
    schema = app.openapi()["components"]["schemas"]["DashboardPointsResponse"]
    labels = schema["properties"]["labels"]["additionalProperties"]
    name_type = Base.metadata.tables["cards"].c.name.type
    assert isinstance(name_type, String)
    assert labels["maxLength"] == name_type.length
