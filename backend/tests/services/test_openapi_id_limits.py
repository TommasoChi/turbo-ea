"""Contract for identifier lengths in request bodies and filters."""

from app.main import app


def _value(schema):
    return next(s for s in schema.get("anyOf", [schema]) if s.get("type") != "null")


def test_uuid_body_fields_and_list_members_allow_the_urn_length():
    schemas = app.openapi()["components"]["schemas"]
    fields = {
        "ADRCardLink": "card_id",
        "ADRCreate": "linked_card_ids linked_diagram_ids",
        "ADRDiagramLink": "diagram_id",
        "ADRPersonIn": "user_id",
        "ADRSignatureRequest": "user_ids",
        "ADRUpdate": "linked_card_ids linked_diagram_ids",
        "ApplyBody": "response_ids",
        "BookmarkShareEntry": "user_id",
        "CardArchiveRequest": "related_card_ids",
        "CardBulkArchiveRequest": "card_ids",
        "CardBulkCreateItem": "parent_id",
        "CardBulkFields": "parent_id",
        "CardBulkDeleteRequest": "card_ids",
        "CardBulkRestoreRequest": "card_ids",
        "CardBulkUpdate": "ids",
        "CardCreate": "parent_id",
        "CardDeleteRequest": "related_card_ids",
        "CardRestoreRequest": "also_restore_card_ids",
        "CardTagOperation": "card_id tag_ids",
        "CardUpdate": "parent_id",
        "ComplianceFindingBulkDecisionUpdate": "ids",
        "ComplianceFindingBulkDelete": "ids",
        "ComplianceFindingCreate": "card_id",
        "ComplianceFindingDetailUpdate": "card_id",
        "DiagramCreate": "card_ids",
        "DiagramGroupsUpdate": "group_ids",
        "DiagramUpdate": "card_ids",
        "ElementUpdate": (
            "application_id business_process_id data_object_id it_component_id organization_ids"
        ),
        "MappingCreate": "connection_id",
        "MessageFlowUpdate": "interface_id",
        "MitigationTaskCreate": "owner_id",
        "MitigationTaskUpdate": "owner_id",
        "PpmDependencyCreate": "pred_id succ_id",
        "PpmRiskCreate": "owner_id",
        "PpmRiskUpdate": "owner_id",
        "PpmTaskCreate": "assignee_id wbs_id",
        "PpmTaskUpdate": "assignee_id wbs_id",
        "PpmWbsCreate": "assignee_id parent_id",
        "PpmWbsUpdate": "assignee_id parent_id",
        "ProcessFlowVersionCreate": "based_on_id",
        "RelationCreate": "source_id target_id",
        "RelationRefInput": "id",
        "RiskCardLinkRequest": "card_ids",
        "RiskCreate": "owner_id card_ids",
        "RiskPromoteRequest": "owner_id",
        "RiskUpdate": "owner_id",
        "SignatureRequest": "user_ids",
        "SoAWCreate": "initiative_id",
        "SoAWUpdate": "initiative_id",
        "StakeholderBulkOperation": "card_id stakeholder_id user_id",
        "StakeholderCreate": "user_id",
        "TodoCreate": "assigned_to",
        "TodoUpdate": "assigned_to",
        "TurboLensArchitectRequest": "objectiveIds",
        "TurboLensCommitRequest": "assessmentId objectiveIds",
        "UserBulkDelete": "ids",
        "UserBulkUpdate": "ids",
        "app__api__v1__document_comments__CommentCreate": "parent_id",
        "app__schemas__common__CommentCreate": "parent_id",
    }
    for model, names in fields.items():
        for name in names.split():
            schema = _value(schemas[model]["properties"][name])
            item = schema.get("items", schema)
            assert item["type"] == "string", (model, name)
            assert item.get("maxLength") == 45, (model, name)


def test_special_identifier_list_bounds():
    spec = app.openapi()
    schemas = spec["components"]["schemas"]
    for model, name, limit in (
        ("ImportPrinciplesRequest", "catalogue_ids", 100),
        ("ImportRequest", "catalogue_ids", 100),
        ("ArchimateSyncApplyRequest", "selected_operation_ids", 64),
        ("TurboLensCommitRequest", "selectedCardIds", 500),
    ):
        item = schemas[model]["properties"][name]["items"]
        assert item["type"] == "string"
        assert item.get("maxLength") == limit, (model, name)

    tags = spec["paths"]["/api/v1/cards/{card_id}/tags"]["post"]["requestBody"]
    assert tags["content"]["application/json"]["schema"]["items"]["maxLength"] == 45


def test_repeated_risk_ids_and_comma_separated_queries():
    paths = app.openapi()["paths"]
    for route, name in (
        ("risks", "card_id"),
        ("risks/metrics", "card_id"),
        ("risks/mitigation-tasks/export", "card_id"),
        ("relations", "card_ids"),
        ("cards", "ids"),
        ("turbolens/architect/objective-dependencies", "objective_ids"),
    ):
        params = paths["/api/v1/" + route]["get"]["parameters"]
        param = next(p for p in params if p["in"] == "query" and p["name"] == name)
        schema = _value(param["schema"])
        if name == "card_id":
            assert schema["type"] == "array"
            assert schema["items"]["maxLength"] == 45
        else:
            assert schema["type"] == "string"
            assert schema["maxLength"] == 65535
