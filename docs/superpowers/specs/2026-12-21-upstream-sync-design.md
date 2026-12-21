# AREA · Upstream sync through 2.247.1

**Working draft · 21 December 2026.** The owner approved decision 1 only. The remaining topics, the complete specification and the implementation plan each await review. No upstream code has been merged for this draft.

| Reference | Revision |
| --- | --- |
| AREA 2.249.0 | [dda65449f](https://github.com/TommasoChi/turbo-ea/commit/dda65449f9d25279607b4fd03dede604aea70461) |
| Last integrated upstream | `44ad51e20` |
| Upstream 2.247.1 | [12 commits through c9145875a](https://github.com/vincentmakes/turbo-ea/compare/44ad51e20...c9145875a) |

Preserve AREA customisations and existing data. Evaluate subsequent upstream commits separately. Version numbers refer to the respective repositories.

## 1. Required stakeholder roles and Data Quality

**Decision C · approved.** Keep AREA’s weighted Data Quality score. Whenever a card is about to be approved, refuse approval if any required stakeholder role lacks an eligible holder. This check applies even with the required-fields switch off, no minimum score and zero stakeholder weight.

### What changes

- Use the active role definitions for the card type. Each unarchived required role needs at least one directly assigned user whose account is active and whose access has no expiry or expires strictly after the check. Inherited permissions and organisation visibility do not fill a role. A second eligible holder suffices if another is ineligible. A person may cover several roles. Preserve existing rules for assigning and replacing holders, including position-specific rules.
- Read current assignments and eligibility when checking readiness and again when approving. A cached percentage cannot establish eligibility. Return every missing required role through the existing approval reasons, with its stable key and translated label where available. Do not expose user details. A missing role must block independently of the optional scoring policy.
- Keep the same backend decision for readiness, individual approval, bulk approval and any caller requesting initial approved status. Apply it consistently to the existing UI, API and MCP paths. Respect each caller’s visibility, authorisation and failure handling. A refused approval must not emit a successful approval event. No new endpoints, tools or approval rights.
- Keep the existing rules for saving drafts, rejecting, resetting and previously approved cards. This check alone does not revoke a past approval. Once all required roles are covered, the other approval checks still apply.

### Agent's calls · contract details for review

- Reuse upstream’s additive entry in `missing_required_fields` with `kind=stakeholder_role`, the role key, label (fallback to key), `section=null` and stored translations (empty object when absent). Preserve these fields through response validation, OpenAPI and TypeScript. Existing field entries default to `kind=field`. Distinguish a role from a field with the same key. Show the translated role name and link to Stakeholders in the existing approval menu.
- Keep the existing approval errors. Mandatory links or tag groups take precedence (`approval_blocked_mandatory_missing`), otherwise report `approval_blocked_policy` for missing roles. Include all applicable reasons. Readiness reports completeness separately from authority. Reject an unauthorised approval without revealing hidden data. Check role coverage even on the current fast path that skips optional score checks.
- For an authorised single approval, preserve the current status on refusal. For bulk creation with requested `APPROVED`, preserve [per-row handling](../../../backend/app/services/card_write_service.py). Save each refused card as `DRAFT` with the requested status, reason and missing roles. Leave eligible rows independent. Keep the existing MCP tools `transition_card_lifecycle` and `create_cards_bulk` and their error and result formats. Check `approval_refused` in the transition preview and confirmation and `approval_blocked` on the downgraded bulk row. Check a mixed batch and one role sharing a key with a custom field.

### Approval menu · owner decision

Reuse the upstream approval menu for missing stakeholder roles without a dedicated mockup. This decision covers the stakeholder flow only.

For visual acceptance, capture the menu, missing-role refusal and successful retry after assignment with synthetic data on an isolated stack, in both themes on desktop and, where supported, mobile. Confirm that the role link takes the user to Stakeholders, the score stays weighted and only a successful transition sends the usual notification.

### What stays the same

AREA gives the stakeholder group **one weighted contribution**. If required roles exist, all must have eligible holders to earn that contribution. One missing role and three missing roles lose the same weight. Weight zero excludes the contribution from the calculation. The breakdown still identifies missing roles. With no required roles, retain the existing `counts_for_quality` behaviour. Other causes of zero quality, including empty mandatory custom fields, retain their current semantics.

Reuse [AREA’s role flag from migration 206](../../../backend/alembic/versions/206_required_stakeholder_roles.py) and the existing per-type settings. Keep `is_required` as the single source of truth. Preserve configured values and administrator overrides. Upstream migration 190 adds `required` for the same purpose. AREA already uses [190 for document permissions](../../../backend/alembic/versions/190_document_comment_permissions.py). Exclude that duplicate upstream migration and column. This decision needs no additional database flag. Preserve the existing migration chain and verify upgrade and fresh installation.

### Acceptance examples

Assume an authorised approver and no other blockers unless stated. The sample Application has 80 points from completed fields and links and 20 possible points for stakeholders. Its required roles are Responsible, Technical Application Owner, Business Application Owner and Cost Controller. These are factory defaults. The live configuration governs each card.

| Situation | Expected quality | Approval |
| --- | --- | --- |
| All four roles covered | 100% | Allowed |
| Cost Controller missing, threshold 70% | 80% | Blocked, identify Cost Controller |
| Two roles missing, both optional approval checks off | 80% | Blocked, identify both roles |
| Only holder inactive or access expires at the time of approval | 80% | Blocked, identify the affected role |
| Stakeholder weight set to zero, one role missing, all other factors complete | 100% | Blocked |
| Missing role filled between attempts | 100% | Allowed after rechecking other conditions |
| Role archived, all remaining required roles covered | 100% | Archived role does not block |
| No required roles | Existing weighted calculation | No additional blocker |
| Complete roles, missing mandatory relation or insufficient permissions | Existing calculation | Existing refusal still applies |

Also verify an expiry between readiness and approval, multiple holders, translated reasons, consistent results across callers and unchanged scores in reports and dashboards. For an already approved card, losing a holder does not by itself trigger a status transition. Check both the calculated breakdown and the persisted score after the normal recalculation.

Engineering references include the [scorer](../../../backend/app/services/data_quality.py), [eligibility predicate](../../../backend/app/core/user_eligibility.py), [approval gate](../../../backend/app/services/approval_gate.py), [holder protection](../../../backend/app/services/stakeholder_service.py) and [score tests](../../../backend/tests/services/test_data_quality.py). Upstream’s [scorer](https://github.com/vincentmakes/turbo-ea/blob/c9145875a/backend/app/services/data_quality.py) zeroes the entire score. Its [approval evaluation](https://github.com/vincentmakes/turbo-ea/blob/c9145875a/backend/app/services/approval_gate.py) checks missing roles only with an active policy. Preserve decision C in both places.

## 2. Description, Lifecycle and Subtype · open for discussion

The [upstream metamodel editor](https://github.com/vincentmakes/turbo-ea/blob/c9145875a/docs/admin/metamodel.it.md#required-built-in-attributes) has three independent switches per card type, all off by default. Description needs non-blank text. Lifecycle needs at least one phase date. A subtype selection applies only to types with subtypes. Hiding Description or Lifecycle suspends the corresponding requirement.

AREA currently weights Description and Lifecycle. Subtype has no separate score. [Upstream](https://github.com/vincentmakes/turbo-ea/blob/c9145875a/backend/app/services/data_quality.py#L521-L539) sets the entire score to zero for a missing required built-in, even at zero weight. Its [approval check](https://github.com/vincentmakes/turbo-ea/blob/c9145875a/backend/app/services/approval_gate.py#L210-L231) blocks for these omissions only when the required-fields rule or a minimum score is active.

**Open decision.** Should AREA retain the current weights and always block approval for a missing applicable required built-in, as agreed for stakeholder roles in section 1? No change to custom fields is proposed.

## Other open topics

| # | To assess before approval |
| --- | --- |
| 3 | History and recalculation after user deletion and stakeholder imports. Preserve AREA permissions and local recalculation. |
| 4 | Self-built extensions, publisher trust, Store and Community. Decide whether to enable any external catalogue access. |
| 5 | UI SDK 1.48 and existing AREA extension contracts. |
| 6 | Session activity, Last Login and safeguards for administrator changes. |
| 7 | Dependency versions, typing, mutation coverage, Docker Scout, PR template, manual and translations. Verify existing fixes before importing changes. |

The feature map below covers decision 1. Expand it with each subsequent decision. Review mockup needs for any additional interface changes separately.

## Feature map coverage

[Capability relationships](../../../.claude/rules/feature-map.md) for cards, card page, stakeholders and quality. Additional platform checks follow the same contract.

| Feature | Related feature | What changes, or why nothing |
| --- | --- | --- |
| 1 Cards & inventory | 10 Costs | Approval does not edit cost items or their visibility. |
| 1 Cards & inventory | 27 Calculations | Keep calculation triggers independent of approval refusals. |
| 1 Cards & inventory | 8 Data quality & flags | Preserve the score and evaluate missing roles separately. |
| 1 Cards & inventory | 6 Org chart & cones | Retain organisation scope and visibility checks. |
| 1 Cards & inventory | 17 Data Modeller | No changes to archive or deletion flows. |
| 1 Cards & inventory | 12 PPM / Initiatives | Initiative dates stay under PPM control. |
| 1 Cards & inventory | 29 Notifications | Do not announce a refused approval as successful. |
| 1 Cards & inventory | 42 Extensions | Preserve extension fields and lifecycle definitions. |
| 1 Cards & inventory | 4 Relations | Keep mandatory relation checks in addition to the role check. |
| 1 Cards & inventory | 9 Global search | No search ranking changes. |
| 1 Cards & inventory | 35 Audit & history | No approval history entry for a transition that did not occur. |
| 2 Card page | 13 BPM | Process flow approval remains separate. |
| 2 Card page | 12 PPM / Initiatives | Use the same card decision when opened from an initiative. |
| 2 Card page | 23 ADR & SoAW | Decision and work statement tabs remain independent. |
| 2 Card page | 24 Risk Register | No risk changes. |
| 2 Card page | 25 TurboLens & Compliance | No changes to compliance findings. |
| 2 Card page | 21 Reports | Dependency rendering remains unchanged. |
| 2 Card page | 10 Costs | No cost values in refusal details. |
| 2 Card page | 11 Licensing | Retain licensing access checks. |
| 2 Card page | 26 EOL | Keep EOL indicators independent. |
| 2 Card page | 8 Data quality & flags | Preserve the weighted breakdown while explaining the approval refusal. |
| 2 Card page | 27 Calculations | Keep calculated fields read-only. |
| 2 Card page | 30 Live updates | Re-evaluate current eligibility even if the page is stale. |
| 2 Card page | 4/5/7/28/29/31/35 Relations, Stakeholders, Tags, Todos, Comments, Resources, History | Use existing stakeholder assignments and preserve the other sections. |
| 2 Card page | 42 Extensions | Extension tabs retain their current contract. |
| 3 Metamodel admin | 8 Data quality & flags | Keep weight configuration and normal rescoring. |
| 3 Metamodel admin | 5 Stakeholders | Reuse the existing required-role switch and stored values. |
| 4 Relations | 8 Data quality & flags | Keep the scoring of applicable relations. |
| 4 Relations | 1 Cards & inventory | Lifecycle maintenance does not initiate a new approval. |
| 5 Stakeholders | 8 Data quality & flags | Rescore after changes and recheck the missing roles before approval. |
| 5 Stakeholders | 6 Org chart & cones | Preserve existing position and assignment rules. |
| 5 Stakeholders | 33 Users & auth | Preserve role permissions and validate account state and expiry. |
| 6 Org chart & cones | 1 Cards & inventory | Cone changes do not bypass visibility checks. |
| 7 Tags | 8 Data quality & flags | Preserve tag scoring and mandatory groups. |
| 8 Data quality & flags | 5 Stakeholders | Use eligible holders of unarchived required roles. |
| 8 Data quality & flags | 3 Metamodel admin | Keep the configured weight, including zero. |
| 9 Global search | 1 Cards & inventory | Opening a card through search grants no approval rights. |
| 10 Costs | 2 Card page | The same readiness applies from the cost panel. |
| 12 PPM / Initiatives | 1 Cards & inventory | Keep initiative writes independent of card approval. |
| 12 PPM / Initiatives | 2 Card page | The embedded page uses the shared decision. |
| 15 Catalogues & principles | 1 Cards & inventory | Existing catalogue creation defaults remain unchanged. |
| 17 Data Modeller | 1 Cards & inventory | Ordinary modelling writes do not request approval. |
| 21 Reports | 8 Data quality & flags | Reports retain the weighted score. |
| 22 Dashboards | 8 Data quality & flags | Quality aggregates retain existing percentages. |
| 22 Dashboards | 1 Cards & inventory | Workspace listings keep current visibility. |
| 25 TurboLens & Compliance | 1 Cards & inventory | Ordinary card writes remain separate from approval. |
| 26 EOL | 8 Data quality & flags | Preserve flag definitions. |
| 27 Calculations | 8 Data quality & flags | Preserve rescoring after calculations. |
| 28 Surveys & Todos | 5 Stakeholders | Survey targeting keeps existing role semantics. |
| 28 Surveys & Todos | 1 Cards & inventory | Survey updates do not grant approval. |
| 28 Surveys & Todos | 8 Data quality & flags | Preserve stale-card rules. |
| 30 Live updates | 1 Cards & inventory | No new events or subscriptions. |
| 32 Web portals | 5 Stakeholders | Portal filters remain unchanged. |
| 33 Users & auth | 8 Data quality & flags | Preserve rescoring on user changes and check expiry at decision time. |
| 41 AI & ServiceNow | 1 Cards & inventory | Existing integrations cannot bypass approval checks. |
| 42 Extensions | 1 Cards & inventory | Retain extension grants and prevent any approval bypass. |
| 36 Workspace transfer | 5 Stakeholders | Retain AREA role settings without a second stored flag. |
| 38 Excel | 1 Cards | Preserve import behaviour and existing approval boundaries. |
| 39 REST | 1 Cards | Keep existing clients compatible and document any reason payload changes. |
| 43 MCP | 1 Cards | Surface blocking role names through existing tools without a second policy. |
| 40 Locales | 5 Stakeholders | Reuse translated role labels with the existing fallback. |
| 45 Manual | 8 Data quality | Explain why a high score can coexist with a blocked approval. |
