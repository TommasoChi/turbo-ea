"""Read authorized facts in batches, then plan an explicit native Sync selection.

The planner never modifies an ORM object or the Exchange tree. Apply must load
fresh facts under its locks and compare the resulting fingerprint before writing.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, NoReturn, cast
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import and_, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import Card
from app.models.diagram import Diagram
from app.models.relation import Relation
from app.models.relation_type import RelationType
from app.models.user import User
from app.schemas.archimate_ldv import LdvScope
from app.schemas.archimate_sync import (
    ArchimateSyncPreviewRequest,
    ArchimateSyncPreviewResponse,
    SyncAction,
    SyncChoice,
    SyncIssue,
    SyncOperation,
    SyncSummary,
)
from app.services.archimate.ldv_creation import (
    relation_outcome,
    require_creation_viewpoint,
    require_module,
    viewpoint_catalogue,
)
from app.services.archimate.ldv_mapping import load_ldv_scopes, resolve_ldv_shape
from app.services.archimate.native_data import stored_version
from app.services.archimate.permissions import require_archimate_permission
from app.services.archimate.sync_access import (
    NativeReferences,
    authorize_snapshot,
    load_snapshot_references,
)
from app.services.archimate.sync_exchange import (
    NativeRelationship,
    SyncSnapshot,
    check_sync_limits,
)
from app.services.archimate.sync_revision import check_revision, content_digest
from app.services.archimate.sync_save import (
    authorize_stored_profile,
    native_card_ids,
    parse_save_snapshots,
)
from app.services.archimate.taxonomy import is_relationship_allowed
from app.services.bo_relationship_constants import ER_RELATION
from app.services.card_read_scope import CardReadScope
from app.services.card_write_service import (
    orient_er_attributes,
    relation_attributes_for_write,
    validate_new_relation_endpoints,
)
from app.services.cost_field_filter import cost_field_keys_from_relation_schema
from app.services.lifecycle import lifecycle_in_effect, lifecycle_in_effect_sql
from app.services.permission_service import PermissionService, effective_role_key
from app.services.relation_attributes import public_relation_attributes
from app.services.relation_cardinality import CapacityTuple, validate_capacity
from app.services.relation_orientation import oriented


@dataclass(frozen=True)
class RelationFact:
    id: UUID
    type: str
    source_id: UUID
    target_id: UUID
    attributes: dict
    lifecycle: dict

    @property
    def identity(self) -> tuple[str, UUID, UUID]:
        return self.type, self.source_id, self.target_id


@dataclass(frozen=True)
class SyncFacts:
    diagram_id: UUID
    cards: dict[UUID, Card]
    scopes: list[LdvScope]
    allowed_element_types: frozenset[str]
    reference_day: date
    relation_types: dict[str, RelationType] = field(default_factory=dict)
    relations: dict[UUID, RelationFact] = field(default_factory=dict)
    occupied: list[CapacityTuple] = field(default_factory=list)
    manageable_card_ids: frozenset[UUID] = frozenset()
    cost_read_ids: frozenset[UUID] = frozenset()
    cost_write_ids: frozenset[UUID] = frozenset()
    actor_context: dict = field(default_factory=dict)
    organization_admin: bool = False
    snapshot_digest: str | None = None


@dataclass(frozen=True)
class PlannedRelation:
    subject_ids: tuple[str, ...]
    type_key: str
    source_id: UUID
    target_id: UUID
    attributes: dict
    existing_id: UUID | None


@dataclass(frozen=True)
class SyncPlan:
    operations: list[SyncOperation]
    issues: list[SyncIssue]
    summary: SyncSummary
    review_fingerprint: str
    relations: tuple[PlannedRelation, ...] = ()


def canonical_hash(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()


def operation_id(diagram_id: UUID, subject_id: str, action: str) -> str:
    return canonical_hash(
        {"diagram_id": str(diagram_id), "subject_id": subject_id, "action": action}
    )


def invalid_choice() -> NoReturn:
    raise HTTPException(422, "sync_invalid_operation")


def _choices(
    snapshot: SyncSnapshot, choices: Sequence[SyncChoice]
) -> dict[tuple[str, str], SyncChoice]:
    result: dict[tuple[str, str], SyncChoice] = {}
    relationship_subjects: set[str] = set()
    for choice in choices:
        key = (choice.subject_id, choice.action)
        if key in result:
            invalid_choice()
        if choice.action == "refresh_name":
            node = snapshot.nodes.get(choice.subject_id)
            if (
                node is None
                or node.view_id != snapshot.first_view_id
                or node.subject_id not in snapshot.elements
            ):
                invalid_choice()
        elif choice.action == "remap_element":
            if choice.subject_id not in snapshot.first_view_element_ids:
                invalid_choice()
        elif (
            choice.subject_id not in snapshot.first_view_relationship_ids
            or choice.subject_id in relationship_subjects
        ):
            invalid_choice()
        else:
            relationship_subjects.add(choice.subject_id)
        result[key] = choice
    return result


def _operation(
    facts: SyncFacts, subject: str, action: SyncAction, choices: dict, **values
) -> SyncOperation:
    return SyncOperation(
        operation_id=operation_id(facts.diagram_id, subject, action),
        subject_id=subject,
        action=action,
        selected=(subject, action) in choices,
        **values,
    )


def _schema(rt: RelationType, source_id: UUID, facts: SyncFacts) -> list[dict]:
    hidden = cost_field_keys_from_relation_schema(rt.attributes_schema)
    fields = rt.attributes_schema or []
    if source_id not in facts.cost_read_ids:
        fields = [f for f in fields if f.get("key") not in hidden]
    # The same projection hides the reserved BO ownership attribute.
    allowed = public_relation_attributes(rt.key, {f.get("key"): True for f in fields}) or {}
    return [dict(f) for f in fields if f.get("key") in allowed]


def _select_value_valid(definition: dict, value: object) -> bool:
    options = {o.get("key") if isinstance(o, dict) else o for o in definition.get("options", [])}
    if definition["type"] == "multiple_select":
        return isinstance(value, list) and all(isinstance(v, str) and v in options for v in value)
    return isinstance(value, str) and value in options


def _attribute_value_valid(definition: dict, value: object) -> bool:
    if definition.get("type") == "boolean" and value is not None:
        return isinstance(value, bool)
    if value is None or value == "" or value == []:
        return not definition.get("required", False)
    kind = definition.get("type")
    if kind in ("number", "cost", "percentage"):
        return (
            not isinstance(value, bool)
            and isinstance(value, (int, float))
            and (kind != "percentage" or 0 <= value <= 100)
        )
    if kind in ("text", "multiline_text", "url", "date"):
        return _text_value_valid(kind, value)
    if kind in ("single_select", "multiple_select"):
        return _select_value_valid(definition, value)
    return True


def _text_value_valid(kind: str, value: object) -> bool:
    if not isinstance(value, str):
        return False
    if kind == "url":
        return value.strip().startswith(("http://", "https://", "mailto:"))
    if kind == "date":
        try:
            return date.fromisoformat(value).isoformat() == value
        except ValueError:
            return False
    return True


def _validate_attributes(schema: list[dict], attributes: dict) -> bool:
    definitions = {f.get("key"): f for f in schema}
    return not (attributes.keys() - definitions.keys()) and all(
        (
            key not in attributes
            or definition.get("type") != "boolean"
            or isinstance(attributes[key], bool)
        )
        and _attribute_value_valid(definition, attributes.get(key))
        for key, definition in definitions.items()
    )


def _meaning(native: NativeRelationship) -> dict:
    return dict(
        relationship_type=native.type,
        source=native.source,
        target=native.target,
        access_type=native.access_type,
        is_directed=native.is_directed or False,
    )


def _same_card_native_ends(
    native: NativeRelationship,
    rt: RelationType,
    shapes: dict[str, str],
    kind: str | None,
) -> tuple[str, str]:
    refs = (native.source, native.target)
    if kind is not None and is_relationship_allowed(shapes[refs[0]], shapes[refs[1]], kind):
        return refs
    return refs[::-1] if kind != "Access" and rt.archimate_reversed else refs


def _candidate(
    snapshot: SyncSnapshot,
    facts: SyncFacts,
    native: NativeRelationship,
    rt: RelationType,
    shapes: dict[str, str],
    attributes: dict,
) -> tuple[dict, tuple[UUID, UUID]] | None:
    source_el, target_el = (
        snapshot.elements.get(native.source),
        snapshot.elements.get(native.target),
    )
    if source_el is None or target_el is None:
        return None
    drawn_source, drawn_target = source_el.card_id, target_el.card_id
    if drawn_source is None or drawn_target is None:
        return None
    if drawn_source not in facts.cards or drawn_target not in facts.cards:
        return None
    source, target = oriented(
        rt,
        drawn_source,
        drawn_target,
        facts.cards[drawn_source].type,
        facts.cards[drawn_target].type,
    )
    if (facts.cards[source].type, facts.cards[target].type) != (
        rt.source_type_key,
        rt.target_type_key,
    ):
        return None
    # For self-type pairs the mapping's reversal, rather than a type heuristic,
    # determines the stored axis.
    reversed_native = rt.archimate_type != "Access" and bool(rt.archimate_reversed)
    if rt.source_type_key == rt.target_type_key and reversed_native:
        source, target = target, source
    row = RelationFact(UUID(int=0), rt.key, source, target, attributes, {})
    shape_by_card = {
        drawn_source: shapes[native.source],
        drawn_target: shapes[native.target],
    }
    _, native_source, native_target, kind, access = relation_outcome(
        rt, cast("Relation", row), facts.cards, shape_by_card
    )
    if kind is None:
        return None
    source_ref = native.source if native_source == source_el.card_id else native.target
    target_ref = native.target if native_target == target_el.card_id else native.source
    if drawn_source == drawn_target:
        source_ref, target_ref = _same_card_native_ends(native, rt, shapes, kind)
    meaning = dict(
        relationship_type=kind,
        source=source_ref,
        target=target_ref,
        access_type=access,
        is_directed=False,
    )
    if not is_relationship_allowed(shapes[source_ref], shapes[target_ref], kind):
        return None
    return meaning, (source, target)


@dataclass
class _Review:
    snapshot: SyncSnapshot
    facts: SyncFacts
    choices: Sequence[SyncChoice]
    selected: dict[tuple[str, str], SyncChoice]
    operations: list[SyncOperation] = field(default_factory=list)
    shapes: dict[str, str] = field(default_factory=dict)
    tuples: dict[tuple[str, UUID, UUID], PlannedRelation] = field(default_factory=dict)
    relation_index: dict[tuple[str, UUID, UUID], RelationFact] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.relation_index = {
            _tuple_identity(row.type, row.source_id, row.target_id): row
            for row in sorted(
                self.facts.relations.values(), key=lambda row: str(row.id), reverse=True
            )
        }

    def _names(self) -> None:
        for node in sorted(self.snapshot.nodes.values(), key=lambda n: n.id):
            if (
                node.view_id != self.snapshot.first_view_id
                or node.subject_id not in self.snapshot.elements
            ):
                continue
            element = self.snapshot.elements[node.subject_id]
            card = self.facts.cards.get(element.card_id) if element.card_id else None
            if card is None:
                continue
            appearance = (
                self.snapshot.appearance.get("views", {})
                .get(node.view_id, {})
                .get("nodes", {})
                .get(node.id, {})
            )
            displayed = appearance.get("localName", element.name)
            if displayed != card.name or (node.id, "refresh_name") in self.selected:
                self.operations.append(
                    _operation(
                        self.facts,
                        node.id,
                        "refresh_name",
                        self.selected,
                        before={"name": displayed},
                        proposed={"name": card.name},
                    )
                )

    def _elements(self) -> None:
        for subject in sorted(self.snapshot.first_view_element_ids):
            element = self.snapshot.elements[subject]
            card = self.facts.cards.get(element.card_id) if element.card_id else None
            if card is None:
                continue
            resolved = resolve_ldv_shape(card.type, card.subtype, self.facts.scopes)
            eligible = sorted(
                {c.element_type for c in resolved.candidates} & self.facts.allowed_element_types
            )
            requires_choice = resolved.element_type not in eligible
            choice = self.selected.get((subject, "remap_element"))
            if choice and choice.element_type is not None and choice.element_type not in eligible:
                invalid_choice()
            proposed = (
                choice.element_type
                if choice and choice.element_type
                else resolved.element_type
                if not requires_choice
                else None
            )
            blocked = (
                "no_eligible_shape"
                if not eligible
                else "shape_choice_required"
                if proposed is None
                else None
            )
            if subject in self.snapshot.other_view_element_ids and proposed != element.type:
                blocked = "shared_object"
            if proposed != element.type or choice is not None or requires_choice:
                op = _operation(
                    self.facts,
                    subject,
                    "remap_element",
                    self.selected,
                    before={"element_type": element.type, "name": card.name},
                    proposed={"element_type": proposed},
                    eligible_element_types=eligible,
                    requires_choice=requires_choice,
                    blocked_reason=blocked,
                )
                self.operations.append(op)
                if op.selected and not blocked and proposed:
                    self.shapes[subject] = proposed

    def _relationships(self) -> None:
        for subject in sorted(self.snapshot.first_view_relationship_ids):
            native = self.snapshot.relationships[subject]
            if native.sync_link and native.sync_link.intent == "diagram-only":
                continue
            if native.relation_id is not None:
                self._linked(native)
            else:
                self._unlinked(native)

    def _linked(self, native: NativeRelationship) -> None:
        linked = self.facts.relations.get(native.relation_id) if native.relation_id else None
        if linked and not self._link_identity_matches(native, linked):
            linked = None
        before = _meaning(native)
        self.operations.append(
            _operation(
                self.facts,
                native.id,
                "detach_reference",
                self.selected,
                before=before if linked else {"status": "unavailable"},
                proposed={"intent": "diagram-only"},
            )
        )
        if linked is None:
            return
        rt = self.facts.relation_types.get(linked.type)
        candidate = self._linked_meaning(native, rt, linked) if rt and not rt.is_hidden else None
        blocked = None if candidate else "unmapped_relationship"
        proposed = candidate[0] if candidate else {}
        if not lifecycle_in_effect(linked.lifecycle, on=self.facts.reference_day):
            blocked = "relation_not_effective"
        if native.id in self.snapshot.other_view_relationship_ids and proposed != before:
            blocked = "shared_object"
        if blocked or proposed != before or (native.id, "remap_relationship") in self.selected:
            self.operations.append(
                _operation(
                    self.facts,
                    native.id,
                    "remap_relationship",
                    self.selected,
                    before=before,
                    proposed=proposed,
                    blocked_reason=blocked,
                )
            )

    def _link_identity_matches(self, native: NativeRelationship, linked: RelationFact) -> bool:
        endpoints = [self.snapshot.elements.get(key) for key in (native.source, native.target)]
        ids = [el.card_id for el in endpoints if el and el.card_id]
        return native.relation_type == linked.type and sorted(ids, key=str) == sorted(
            (linked.source_id, linked.target_id),
            key=str,
        )

    def _linked_meaning(self, native: NativeRelationship, rt: RelationType, linked: RelationFact):
        refs = (native.source, native.target)
        endpoints = [self.snapshot.elements.get(key) for key in refs]
        ids = [element.card_id for element in endpoints if element and element.card_id]
        if sorted(ids, key=str) != sorted((linked.source_id, linked.target_id), key=str):
            return None
        shapes = {cid: self.shapes[ref] for cid, ref in zip(ids, refs, strict=True)}
        _, source, target, kind, access = relation_outcome(
            rt,
            cast("Relation", linked),
            self.facts.cards,
            shapes,
        )
        # One card can back both subjects; their ordered native shapes remain distinct.
        if source == target:
            source_ref, target_ref = _same_card_native_ends(native, rt, self.shapes, kind)
        else:
            source_ref = refs[0] if ids[0] == source else refs[1]
            target_ref = refs[1] if ids[1] == target else refs[0]
        if kind is None or not is_relationship_allowed(
            self.shapes[source_ref],
            self.shapes[target_ref],
            kind,
        ):
            return None
        return (
            dict(
                relationship_type=kind,
                source=source_ref,
                target=target_ref,
                access_type=access,
                is_directed=False,
            ),
            (linked.source_id, linked.target_id),
        )

    def _resolve(self, native: NativeRelationship, rt: RelationType, attrs: dict):
        return _candidate(self.snapshot, self.facts, native, rt, self.shapes, attrs)

    def _options(self, native: NativeRelationship, choice: SyncChoice | None):
        candidates: list[dict] = []
        data = {}
        for rt in sorted(self.facts.relation_types.values(), key=lambda r: r.key):
            if rt.is_hidden:
                continue
            attrs = (
                (choice.attributes or {}) if choice and choice.relation_type_key == rt.key else {}
            )
            result = self._resolve(native, rt, attrs)
            if result is None:
                continue
            meaning, ends = result
            existing = self.relation_index.get(_tuple_identity(rt.key, *ends))
            if existing is not None:
                result = self._linked_meaning(native, rt, existing)
                if result is None:
                    continue
                meaning, ends = result
            elif rt.key == ER_RELATION:
                _, source, target = _tuple_identity(rt.key, *ends)
                axis = RelationFact(UUID(int=0), rt.key, source, target, {}, {})
                result = self._linked_meaning(native, rt, axis)
                if result is None:
                    continue
                meaning, ends = result
            if meaning["relationship_type"] != native.type:
                continue
            data[rt.key] = meaning, ends, existing
            candidates.append(
                dict(
                    relation_type_key=rt.key,
                    label=rt.label,
                    source_id=str(ends[0]),
                    target_id=str(ends[1]),
                    source_name=self.facts.cards[ends[0]].name,
                    target_name=self.facts.cards[ends[1]].name,
                    attributes_schema=_schema(rt, ends[0], self.facts),
                    relation_id=str(existing.id) if existing else None,
                    attributes=existing.attributes if existing else {},
                    meaning=meaning,
                )
            )
        return candidates, data

    def _unlinked(self, native: NativeRelationship) -> None:
        self.operations.append(
            _operation(
                self.facts,
                native.id,
                "keep_diagram_only",
                self.selected,
                before=_meaning(native),
                proposed={"intent": "diagram-only"},
            )
        )
        choice = next(
            (
                c
                for (s, a), c in self.selected.items()
                if s == native.id and a in ("create_relation", "link_existing")
            ),
            None,
        )
        candidates, candidate_data = self._options(native, choice)
        chosen = (
            choice.relation_type_key
            if choice
            else candidates[0]["relation_type_key"]
            if len(candidates) == 1
            else None
        )
        if choice and chosen not in candidate_data:
            invalid_choice()
        actions = {
            "link_existing" if item[2] else "create_relation" for item in candidate_data.values()
        }
        for action in sorted(actions or {"create_relation"}):
            matching = [
                c
                for c in candidates
                if (c["relation_id"] is not None) == (action == "link_existing")
            ]
            data = candidate_data.get(chosen) if chosen else None
            if data and (data[2] is not None) != (action == "link_existing"):
                data = None
            self._relation_operation(native, action, matching, chosen, choice, data)

    def _relation_operation(self, native, action, matching, chosen, choice, data) -> None:
        blocked: str | None = (
            "relation_type_choice_required" if matching else "no_eligible_relation_type"
        )
        proposed: dict[str, Any] = {}
        if data:
            meaning, ends, existing = data
            proposed = dict(
                meaning,
                relation_type_key=chosen,
                source_id=str(ends[0]),
                target_id=str(ends[1]),
                relation_id=str(existing.id) if existing else None,
                attributes=existing.attributes
                if existing
                else (choice.attributes or {} if choice else {}),
            )
            if chosen == ER_RELATION and not existing:
                drawn = self._resolve(native, self.facts.relation_types[chosen], {})
                if drawn:
                    axis = RelationFact(UUID(int=0), chosen, ends[0], ends[1], {}, {})
                    proposed["attributes"] = (
                        orient_er_attributes(
                            chosen,
                            cast("Relation", axis),
                            drawn[1][0],
                            proposed["attributes"],
                        )
                        or {}
                    )
            blocked = self._relation_reason(native, chosen, data, proposed["attributes"])
        op = _operation(
            self.facts,
            native.id,
            action,
            self.selected,
            before=_meaning(native),
            proposed=proposed,
            blocked_reason=blocked,
            relation_candidates=matching,
        )
        self.operations.append(op)
        if op.selected and data and not blocked:
            self._collect(op, chosen, data, proposed["attributes"])

    def _relation_reason(self, native, chosen, data, attributes) -> str | None:
        meaning, ends, existing = data
        if any(self.facts.cards[cid].status != "ACTIVE" for cid in ends):
            return "sync_card_archived"
        if existing and not lifecycle_in_effect(existing.lifecycle, on=self.facts.reference_day):
            return "relation_not_effective"
        if native.id in self.snapshot.other_view_relationship_ids and meaning != _meaning(native):
            return "shared_object"
        if existing:
            return None
        return self._creation_reason(self.facts.relation_types[chosen], ends, attributes)

    def _creation_reason(self, rt, ends, attributes) -> str | None:
        if not set(ends) <= self.facts.manageable_card_ids:
            return "relation_permission_denied"
        if (
            any(self.facts.cards[cid].type == "Organization" for cid in ends)
            and not self.facts.organization_admin
        ):
            return "organization_permission_denied"
        cost_keys = cost_field_keys_from_relation_schema(rt.attributes_schema)
        required_cost = any(
            f.get("key") in cost_keys and f.get("required") for f in rt.attributes_schema or []
        )
        if (cost_keys.intersection(attributes) or required_cost) and ends[
            0
        ] not in self.facts.cost_write_ids:
            return "cost_write_denied"
        if (
            rt.archimate_type == "Access"
            and rt.archimate_access == "crud"
            and not ({"crudRead", "crudCreate", "crudUpdate", "crudDelete"} & attributes.keys())
        ):
            return "access_attributes_required"
        if not _validate_attributes(_schema(rt, ends[0], self.facts), attributes):
            return "invalid_attributes"
        try:
            relation_attributes_for_write(rt.key, attributes)
            validate_new_relation_endpoints(rt.key, *ends)
        except HTTPException:
            return "invalid_relation"
        return None

    def _collect(self, op, chosen, data, attributes) -> None:
        _, ends, existing = data
        key = (chosen, *ends)
        prior = self.tuples.get(key)
        if prior and prior.attributes != attributes:
            op.blocked_reason = "conflicting_attributes"
            for other in self.operations:
                if other.selected and other.subject_id in prior.subject_ids:
                    other.blocked_reason = "conflicting_attributes"
            return
        self.tuples[key] = PlannedRelation(
            (*(prior.subject_ids if prior else ()), op.subject_id),
            chosen,
            ends[0],
            ends[1],
            attributes,
            existing.id if existing else None,
        )

    def _dependencies(self) -> None:
        # A selected shape cannot silently invalidate an incident unselected line.
        for native in self.snapshot.relationships.values():
            rel_op = next(
                (op for op in self.operations if op.subject_id == native.id and op.selected),
                None,
            )
            meaning = (
                rel_op.proposed
                if rel_op
                and rel_op.action in ("remap_relationship", "link_existing", "create_relation")
                else _meaning(native)
            )
            source, target = meaning.get("source"), meaning.get("target")
            if (
                source in self.shapes
                and target in self.shapes
                and not is_relationship_allowed(
                    self.shapes[source],
                    self.shapes[target],
                    meaning.get("relationship_type", native.type),
                )
            ):
                for op in self.operations:
                    if op.selected and (
                        op.subject_id in (native.source, native.target)
                        or op.subject_id == native.id
                    ):
                        op.blocked_reason = "dependent_relationship"

    def _capacity(self) -> None:
        creates = [
            CapacityTuple(
                p.type_key,
                p.source_id,
                p.target_id,
                self.facts.relation_types[p.type_key].cardinality,
            )
            for p in self.tuples.values()
            if p.existing_id is None
        ]
        overfull = {row.identity for row in validate_capacity(self.facts.occupied, creates)}
        for key in overfull:
            for op in self.operations:
                if op.selected and op.subject_id in self.tuples[key].subject_ids:
                    op.blocked_reason = "cardinality_exceeded"

    def _finish(self) -> SyncPlan:
        known = {(o.subject_id, o.action) for o in self.operations}
        if self.selected.keys() - known:
            invalid_choice()
        issues = [
            SyncIssue(code=op.blocked_reason, subject_ids=[op.subject_id])
            for op in self.operations
            if op.selected and op.blocked_reason
        ]
        accepted = [op for op in self.operations if op.selected and not op.blocked_reason]
        planned = tuple(
            p
            for p in self.tuples.values()
            if all(
                not o.blocked_reason
                for o in self.operations
                if o.selected and o.subject_id in p.subject_ids
            )
        )
        summary = SyncSummary(
            selected=len(self.selected),
            blocked=len(issues),
            creations=sum(p.existing_id is None for p in planned),
            links=sum(op.action == "link_existing" for op in accepted),
            diagram_changes=sum(_diagram_change(op) for op in accepted),
        )
        fingerprint = canonical_hash(
            dict(
                diagram_id=str(self.facts.diagram_id),
                actor=self.facts.actor_context,
                snapshot_sha256=self.facts.snapshot_digest
                or hashlib.sha256(self.snapshot.to_xml().encode()).hexdigest(),
                choices=[
                    c.model_dump(mode="json")
                    for c in sorted(self.choices, key=lambda c: (c.subject_id, c.action))
                ],
                operations=[o.model_dump(mode="json") for o in self.operations if o.selected],
                evidence=self._evidence(),
                reference_day=self.facts.reference_day.isoformat(),
            )
        )
        return SyncPlan(self.operations, issues, summary, fingerprint, planned)

    def _evidence(self) -> list[dict]:
        evidence = []
        for choice in sorted(self.choices, key=lambda c: (c.subject_id, c.action)):
            subject = choice.subject_id
            if choice.action == "refresh_name":
                node = self.snapshot.nodes[subject]
                if node.subject_id is None:
                    invalid_choice()
                subject = node.subject_id
            element = self.snapshot.elements.get(subject)
            card = self.facts.cards.get(element.card_id) if element and element.card_id else None
            if card and choice.action == "remap_element":
                matching = [s for s in self.facts.scopes if s.card_type_key == card.type]
                scope = next((s for s in matching if s.card_subtype_key == card.subtype), None)
                scope = scope or next((s for s in matching if s.card_subtype_key is None), None)
                evidence.append(
                    dict(
                        card_id=str(card.id),
                        type=card.type,
                        subtype=card.subtype,
                        status=card.status,
                        mapping=scope.model_dump(mode="json") if scope else None,
                    )
                )
            elif card and choice.action == "refresh_name":
                evidence.append(
                    dict(
                        card_id=str(card.id),
                        type=card.type,
                        subtype=card.subtype,
                        status=card.status,
                    )
                )
            native = self.snapshot.relationships.get(subject)
            if native:
                evidence.append(self._relationship_evidence(native, choice))
        return evidence

    def _relationship_evidence(self, native: NativeRelationship, choice: SyncChoice) -> dict:
        linked = self.facts.relations.get(native.relation_id) if native.relation_id else None
        if linked and not self._link_identity_matches(native, linked):
            linked = None
        key = choice.relation_type_key or (linked.type if linked else None)
        rt = self.facts.relation_types.get(key) if key else None
        endpoints = [self.snapshot.elements.get(e) for e in (native.source, native.target)]
        cards = [self.facts.cards.get(e.card_id) for e in endpoints if e and e.card_id]
        return dict(
            cards=[
                dict(id=str(c.id), type=c.type, subtype=c.subtype, status=c.status)
                for c in cards
                if c
            ],
            mapping=dict(
                key=rt.key,
                cardinality=rt.cardinality,
                kind=rt.archimate_type,
                reversed=rt.archimate_reversed,
                access=rt.archimate_access,
                source_type=rt.source_type_key,
                target_type=rt.target_type_key,
            )
            if rt
            else None,
            effective=lifecycle_in_effect(linked.lifecycle, on=self.facts.reference_day)
            if linked
            else None,
        )


def build_review(
    snapshot: SyncSnapshot, facts: SyncFacts, choices: Sequence[SyncChoice]
) -> SyncPlan:
    check_sync_limits(snapshot)
    review = _Review(
        snapshot,
        facts,
        choices,
        _choices(snapshot, choices),
        shapes={key: element.type for key, element in snapshot.elements.items()},
    )
    review._names()
    review._elements()
    review._relationships()
    review._dependencies()
    review._capacity()
    return review._finish()


def _diagram_change(op: SyncOperation) -> bool:
    if op.action in ("create_relation", "link_existing"):
        return False
    if op.action == "remap_element":
        return op.before.get("element_type") != op.proposed.get("element_type")
    return op.before != op.proposed


def _tuple_identity(type_key: str, source: UUID, target: UUID) -> tuple[str, UUID, UUID]:
    if type_key == ER_RELATION and str(source) > str(target):
        return type_key, target, source
    return type_key, source, target


def _review_pairs(snapshot: SyncSnapshot) -> set[tuple[UUID, UUID]]:
    pairs = set()
    for key in snapshot.first_view_relationship_ids:
        native = snapshot.relationships[key]
        source, target = snapshot.elements.get(native.source), snapshot.elements.get(native.target)
        if source and target and source.card_id and target.card_id:
            pairs.add((source.card_id, target.card_id))
            pairs.add((target.card_id, source.card_id))
    return pairs


async def load_sync_facts(
    db: AsyncSession,
    user: User,
    diagram: Diagram,
    snapshot: SyncSnapshot,
    *,
    scope: CardReadScope | None = None,
    references: NativeReferences | None = None,
    snapshot_digest: str | None = None,
) -> SyncFacts:
    await require_module(db)
    catalogue, tabs, permissions = await viewpoint_catalogue(db, user)
    if diagram.viewpoint_key:
        viewpoint = require_creation_viewpoint(diagram.viewpoint_key, catalogue, tabs, permissions)
        allowed = frozenset(viewpoint.allowed_object_keys)
    else:
        from app.services.archimate.taxonomy import ALL_ELEMENT_TYPES

        allowed = frozenset(ALL_ELEMENT_TYPES)
    scope = scope or await CardReadScope.load(db, user, fresh=True, include_subtype_denials=True)
    references = references or await load_snapshot_references(db, [snapshot])
    await authorize_snapshot(db, user, snapshot, scope=scope, references=references)
    cards = references.cards
    types = {
        rt.key: rt
        for rt in await db.scalars(select(RelationType).execution_options(populate_existing=True))
    }
    ids = set(cards)
    # All dates are evaluated against this one clock, including slot occupancy.
    today = datetime.now(UTC).date()
    pairs = _review_pairs(snapshot)
    rows = (
        list(
            await db.scalars(
                select(Relation)
                .where(
                    Relation.source_id.in_(ids),
                    Relation.target_id.in_(ids),
                    or_(
                        Relation.id.in_(snapshot.inventory_relation_ids),
                        tuple_(Relation.source_id, Relation.target_id).in_(sorted(pairs, key=str)),
                    ),
                )
                .execution_options(populate_existing=True)
            )
        )
        if pairs or snapshot.inventory_relation_ids
        else []
    )
    constrained = {rt.key for rt in types.values() if rt.cardinality in ("1:n", "1:1")}
    target_constrained = {rt.key for rt in types.values() if rt.cardinality == "1:1"}
    occupied = []
    if constrained and ids:
        slot_rows = await db.execute(
            select(Relation.type, Relation.source_id, Relation.target_id).where(
                Relation.type.in_(constrained),
                lifecycle_in_effect_sql(Relation, today=today),
                or_(
                    Relation.source_id.in_(ids),
                    and_(Relation.type.in_(target_constrained), Relation.target_id.in_(ids)),
                ),
            )
        )
        occupied = [
            CapacityTuple(slot.type, slot.source_id, slot.target_id, types[slot.type].cardinality)
            for slot in slot_rows
        ]
    cost_read = await PermissionService.card_ids_with_cost_access(db, user, ids)
    cost_write = await PermissionService.card_ids_with_cost_edit_access(db, user, ids)
    manageable = await PermissionService.card_ids_with_permission(
        db,
        user,
        {cid: (c.type, c.subtype) for cid, c in cards.items()},
        "relations.manage",
        "card.manage_relations",
    )
    if not await PermissionService.has_app_permission(db, user, "relations.manage", fresh=True):
        manageable = set()
    relations = {}
    for row in rows:
        rt = types.get(row.type)
        if rt is None:
            continue
        if {row.source_id, row.target_id} <= ids:
            hidden = (
                cost_field_keys_from_relation_schema(rt.attributes_schema)
                if row.source_id not in cost_read
                else frozenset()
            )
            attrs = public_relation_attributes(row.type, row.attributes, hidden) or {}
            relations[row.id] = RelationFact(
                row.id, row.type, row.source_id, row.target_id, attrs, dict(row.lifecycle or {})
            )
    return SyncFacts(
        diagram.id,
        cards,
        await load_ldv_scopes(db),
        allowed,
        today,
        types,
        relations,
        occupied,
        frozenset(manageable),
        frozenset(cost_read),
        frozenset(cost_write),
        {
            "actor_id": str(getattr(user, "_real_user_id", None) or user.id),
            "effective_actor_id": str(user.id),
            "effective_role_key": effective_role_key(user),
        },
        effective_role_key(user) == "admin",
        snapshot_digest,
    )


@dataclass(frozen=True)
class SyncDocument:
    xml: str
    digest: str


@dataclass(frozen=True)
class PreparedSyncReview:
    document: SyncDocument
    stored: SyncSnapshot
    snapshot: SyncSnapshot


class SyncReadChangedError(Exception):
    """The document changed during its off-transaction parse; reread it."""


async def _review_diagram(
    db: AsyncSession,
    user: User,
    diagram_id: UUID,
    *,
    before_profile_check: Callable[[], Awaitable[None]] | None = None,
) -> Diagram:
    diagram = await db.scalar(
        select(Diagram)
        .where(Diagram.id == diagram_id, Diagram.kind == "archimate")
        .execution_options(populate_existing=True)
    )
    if diagram is None:
        raise HTTPException(404, "Diagram not found")
    await require_archimate_permission(db, user, diagram.viewpoint_key, "manage")
    await require_archimate_permission(db, user, diagram.viewpoint_key, "view")
    await require_module(db)
    if diagram.archimate_version != "3.2":
        await authorize_stored_profile(db, user, diagram, before_profile_check=before_profile_check)
    return diagram


async def read_sync_document(
    db: AsyncSession,
    user: User,
    diagram_id: UUID,
    *,
    before_profile_check: Callable[[], Awaitable[None]] | None = None,
) -> SyncDocument:
    diagram = await _review_diagram(db, user, diagram_id, before_profile_check=before_profile_check)
    return SyncDocument(
        (diagram.data or {}).get("xml", ""),
        content_digest(diagram, await native_card_ids(db, diagram_id)),
    )


def parse_review_document(
    document: SyncDocument, body: ArchimateSyncPreviewRequest
) -> PreparedSyncReview:
    stored, snapshot = parse_save_snapshots(document.xml, body.snapshot_xml)
    return PreparedSyncReview(document, stored, snapshot)


async def prepare_sync_review(
    db: AsyncSession,
    user: User,
    diagram_id: UUID,
    body: ArchimateSyncPreviewRequest,
    prepared: PreparedSyncReview,
) -> tuple[Diagram, SyncSnapshot, SyncFacts, SyncPlan]:
    diagram = await _review_diagram(db, user, diagram_id)
    current = content_digest(diagram, await native_card_ids(db, diagram.id))
    if current != prepared.document.digest:
        raise SyncReadChangedError
    stored, snapshot = prepared.stored, prepared.snapshot
    references = await load_snapshot_references(db, [stored])
    scope = await CardReadScope.load(db, user, fresh=True, include_subtype_denials=True)
    await authorize_snapshot(db, user, stored, scope=scope, references=references)
    stored_version(diagram)
    check_revision(diagram, current, body.expected_digest)
    if prepared.document.xml != body.snapshot_xml:
        raise HTTPException(422, "sync_invalid_reference")
    check_sync_limits(snapshot)
    facts = await load_sync_facts(
        db,
        user,
        diagram,
        snapshot,
        scope=scope,
        references=references,
        snapshot_digest=hashlib.sha256(body.snapshot_xml.encode("utf-8")).hexdigest(),
    )
    return diagram, snapshot, facts, build_review(snapshot, facts, body.choices)


async def preview_archimate_diagram_sync(
    db: AsyncSession,
    user: User,
    diagram_id: UUID,
    body: ArchimateSyncPreviewRequest,
    prepared: PreparedSyncReview,
) -> ArchimateSyncPreviewResponse:
    _, _, _, plan = await prepare_sync_review(db, user, diagram_id, body, prepared)
    return ArchimateSyncPreviewResponse(
        diagram_id=diagram_id,
        expected_digest=body.expected_digest,
        review_fingerprint=plan.review_fingerprint,
        operations=plan.operations,
        issues=plan.issues,
        summary=plan.summary,
    )
