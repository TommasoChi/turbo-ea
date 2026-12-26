/**
 * One form per released action kind. A form edits the action as the server stores it (the parameters the
 * backend model names) and knows nothing else: no client-only key is ever added to an action.
 */
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import Chip from "@mui/material/Chip";
import FormControlLabel from "@mui/material/FormControlLabel";
import IconButton from "@mui/material/IconButton";
import MenuItem from "@mui/material/MenuItem";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import TagPicker from "@/components/TagPicker";
import { PHASES } from "@/lib/lifecyclePhases";
import type { AutomationAction, AutomationProblem, AutomationVocabulary, AutomationVocabularyField, TagGroup } from "@/types";
import { keeping, MAX_RECIPIENTS, newRecipient, rolePerson, SURVEY_SUBJECT } from "./actionModel";
import Glyph from "./Glyph";
import { isUnder } from "./ruleModel";
import { CardRefInput, DateSpecInput, PersonRefInput, TemplateInput, type Named, type RelationOption, type Variable } from "./refs";
import type { SummaryLabels } from "./summary";
import { ReminderLimits, SurveyScope } from "./SurveyForms";
import ValueInput, { type ValueInputProps } from "./ValueInput";
import WebhookForm from "./WebhookForm";

/** What the forms read from the vocabulary and the metamodel, for the rule's card type. */
export interface FormEnv {
  vocabulary: AutomationVocabulary;
  labels: SummaryLabels;
  subjectType: string;
  triggerKind: string;
  tagGroups: TagGroup[];
  /** The stakeholder roles of the rule's card type. */
  roles: Named[];
  hasHierarchy: boolean;
  subtypes: Named[];
  subtypesOf: (typeKey: string) => Named[];
  relations: RelationOption[];
  disabled: boolean;
  /** The problems of the rule: a field is painted red only when one sits under its own path. */
  problems?: AutomationProblem[];
}

type T = (key: string, values?: Record<string, string | number>) => string;

/** What every form is built from: the action, how to change it, and where it sits in the rule. */
interface Kit {
  action: AutomationAction;
  onChange: (action: AutomationAction) => void;
  env: FormEnv;
  /** `actions[2]`: each parameter is anchored under it, for the list of problems to find. */
  path: string;
  t: T;
}

const row = { display: "flex", gap: 1, flexWrap: "wrap", alignItems: "flex-start" } as const;
const column = { display: "flex", flexDirection: "column", gap: 1.5 } as const;

const set = (k: Kit, name: string, value: unknown) => k.onChange({ ...k.action, [name]: value });
const str = (k: Kit, name: string) => (typeof k.action[name] === "string" ? (k.action[name] as string) : "");

/** A parameter the vocabulary lists as required for this kind of action. */
const req = (k: Kit, name: string) => !!k.env.vocabulary.actions.find((a) => a.kind === k.action.kind)?.required.includes(name);
const bad = (k: Kit, name: string) => !!k.env.problems?.some((p) => isUnder(p.path, `${k.path}.${name}`));
/** What every labelled input of a parameter takes: its asterisk and its red. */
const flags = (k: Kit, name: string) => ({ required: req(k, name), error: bad(k, name) });

const at = (k: Kit, name: string, node: ReactNode) => (
  <Box data-problem-path={`${k.path}.${name}`} sx={{ minWidth: 0 }}>
    {node}
  </Box>
);

const variable = (t: T, path: string): Variable => ({ path, label: t(`var.${path.replace(/\./g, "_")}`) });

/** A summary is about several cards, so its title can name none of them. */
const SUMMARY_VARIABLES = ["rule.name", "count", "cards"];

/** The `{{…}}` values a text can use, by what starts the rule. A notification never names another card. */
function templateVariables({ vocabulary, labels, triggerKind, subjectType }: FormEnv, t: T, kind: string): Variable[] {
  const named = (path: string) => variable(t, path);
  if (kind === "send_survey") return ["rule.name", "today"].map(named);
  if (kind === "remind_survey") {
    return [named("rule.name"), { path: "count", label: t("var.count_requests") }, named("surveys"), named("today")];
  }
  if (subjectType === SURVEY_SUBJECT) {
    const own = vocabulary.fields.filter((f) => f.path !== "target_type").map((f) => `survey.${f.path}`);
    return ["rule.name", "today", ...own].map(named);
  }
  const paths = ["card.name", "card.reference", "card.phase", "card.data_quality"];
  if (triggerKind !== "schedule") paths.push("actor.name");
  paths.push("today", "rule.name");
  if (triggerKind === "card.updated") paths.push("change.field", "change.old", "change.new");
  if (triggerKind.startsWith("relation.") && kind !== "notify") paths.push("trigger.source_name", "trigger.target_name");
  if (triggerKind === "todo.completed") paths.push("trigger.todo");
  const own = vocabulary.fields
    .filter((f) => f.source === "attribute" || (f.group === "lifecycle" && f.path !== "lifecycle.phase"))
    .filter((f) => !f.cost && labels.fieldNames[f.path])
    .map((f) => ({ path: `card.${f.path}`, label: labels.fieldNames[f.path] }));
  return [...paths.map(named), ...own];
}

interface SelectProps {
  label: string;
  value: string;
  options: Named[];
  onChange: (key: string) => void;
  disabled: boolean;
  /** Leaves the choice empty on offer, named. */
  empty?: string;
  minWidth?: number;
  required?: boolean;
  error?: boolean;
}

function Select({ label, value, options, onChange, disabled, empty, minWidth = 220, required, error }: SelectProps) {
  const { t } = useTranslation("automations");
  // A value the list no longer holds stays on offer so the select never shows blank.
  const shown = keeping(
    options.map((o) => o.key),
    value,
  ).map((key) => options.find((o) => o.key === key) ?? { key, label: t("names.unavailable") });
  return (
    <TextField
      select
      size="small"
      label={label}
      value={value}
      required={required}
      error={error}
      disabled={disabled}
      onChange={(e) => onChange(e.target.value)}
      slotProps={{ select: { displayEmpty: empty !== undefined } }}
      sx={{ minWidth }}
    >
      {empty !== undefined && <MenuItem value="">{empty}</MenuItem>}
      {shown.map((o) => (
        <MenuItem key={o.key} value={o.key}>
          {o.label}
        </MenuItem>
      ))}
    </TextField>
  );
}

interface Opts {
  multiline?: boolean;
  helperText?: string;
  variables?: Variable[];
}
const template = (k: Kit, name: string, label: string, opts: Opts = {}) =>
  at(k, name, <TemplateInput value={k.action[name]} onChange={(v) => set(k, name, v)} label={label} disabled={k.env.disabled} {...flags(k, name)} variables={templateVariables(k.env, k.t, k.action.kind)} {...opts} />);

/** One person control, anchored at `name` under the action. */
const personAt = (k: Kit, name: string, value: unknown, onChange: (ref: unknown) => void, marks: { required: boolean; error: boolean }) =>
  at(
    k,
    name,
    <PersonRefInput
      value={value}
      onChange={onChange}
      path={`${k.path}.${name}`}
      {...marks}
      offered={k.env.vocabulary.person_refs}
      triggerKind={k.env.triggerKind}
      roles={k.env.roles}
      hasHierarchy={k.env.hasHierarchy}
      disabled={k.env.disabled}
    />,
  );
const person = (k: Kit, name: string) => personAt(k, name, k.action[name], (v) => set(k, name, v), flags(k, name));

function recipients(k: Kit) {
  const list = Array.isArray(k.action.recipients) ? (k.action.recipients as unknown[]) : [];
  const put = (next: unknown[]) => set(k, "recipients", next);
  const surveys = k.env.subjectType === SURVEY_SUBJECT;
  return at(
    k,
    "recipients",
    <Box sx={column}>
      {list.map((ref, i) => (
        // The rows hold no state of their own, so the position identifies them.
        <Box key={i} sx={row}>
          {personAt(k, `recipients[${i}]`, ref, (v) => put(list.map((r, j) => (j === i ? v : r))), { required: true, error: bad(k, `recipients[${i}]`) })}
          {!k.env.disabled && list.length > 1 && (
            <IconButton size="small" aria-label={k.t("actions.removePerson", { n: i + 1 })} onClick={() => put(list.filter((_, j) => j !== i))}>
              <Glyph icon="delete" size={18} />
            </IconButton>
          )}
        </Box>
      ))}
      {!k.env.disabled && (
        <Box>
          <Button size="small" startIcon={<Glyph icon="person_add" />} disabled={list.length >= MAX_RECIPIENTS} onClick={() => put([...list, newRecipient(surveys)])}>
            {k.t("actions.addPerson")}
          </Button>
        </Box>
      )}
    </Box>,
  );
}

function notify(k: Kit) {
  const surveys = k.env.subjectType === SURVEY_SUBJECT;
  const summary = surveys
    ? [variable(k.t, "rule.name"), { path: "count", label: k.t("var.count_surveys") }, variable(k.t, "surveys")]
    : SUMMARY_VARIABLES.map((p) => variable(k.t, p));
  return (
    <Box sx={column}>
      {surveys && (
        <Typography variant="body2" color="text.secondary">
          {k.t("survey.notifyOnly")}
        </Typography>
      )}
      {recipients(k)}
      {template(k, "title_template", k.t("actions.notifyTitle"))}
      {template(k, "message_template", k.t("actions.notifyMessage"), { multiline: true })}
      <Typography variant="body2" color="text.secondary">
        {k.t(surveys ? "survey.summaryHint" : "actions.summaryHint")}
      </Typography>
      {template(k, "summary_title_template", k.t("actions.summaryTitle"), { variables: summary })}
      {!surveys && hint(k)}
    </Box>
  );
}

const card = (k: Kit, name: string, allowed: string[] | undefined, cardType: string | undefined) =>
  at(
    k,
    name,
    <CardRefInput
      value={k.action[name]}
      onChange={(v) => set(k, name, v)}
      path={`${k.path}.${name}`}
      {...flags(k, name)}
      offered={k.env.vocabulary.card_refs}
      allowed={allowed}
      triggerKind={k.env.triggerKind}
      relations={k.env.relations}
      hasHierarchy={k.env.hasHierarchy}
      cardType={cardType}
      cardNames={k.env.labels.cardNames}
      disabled={k.env.disabled}
    />,
  );

const date = (k: Kit, name: string, label?: string, allowNone?: boolean, held: unknown = k.action[name]) =>
  at(k, name, <DateSpecInput value={held} onChange={(v) => set(k, name, v)} label={label} allowNone={allowNone} disabled={k.env.disabled} {...flags(k, name)} />);

const choice = (k: Kit, name: string, label: string, options: Named[], more: { minWidth?: number } = {}) =>
  at(k, name, <Select label={label} value={str(k, name)} options={options} onChange={(v) => set(k, name, v)} disabled={k.env.disabled} {...flags(k, name)} {...more} />);

const MODES: Record<string, [string, string][]> = {
  set_name: [
    ["replace", "mode.replace"],
    ["prefix", "mode.nameBefore"],
    ["suffix", "mode.nameAfter"],
  ],
  set_description: [
    ["replace", "mode.replace"],
    ["prepend", "mode.textBefore"],
    ["append", "mode.textAfter"],
  ],
  set_tags: [
    ["add", "tagsMode.add"],
    ["remove", "tagsMode.remove"],
    ["replace", "tagsMode.replace"],
  ],
};
const mode = (k: Kit) => choice(k, "mode", k.t("actions.how"), MODES[String(k.action.kind)].map(([key, text]) => ({ key, label: k.t(text) })));

const relationSelect = (k: Kit, onPick: (key: string) => void) =>
  at(k, "relation_type", <Select label={k.t("actions.relation")} value={str(k, "relation_type")} options={k.env.relations} onChange={onPick} disabled={k.env.disabled} minWidth={260} {...flags(k, "relation_type")} />);

/** An owner is optional: a switch turns the choice of person on and off. */
function owner(k: Kit) {
  const on = !!k.action.owner;
  return (
    <Box sx={column}>
      <FormControlLabel
        control={<Switch checked={on} disabled={k.env.disabled} onChange={(_e, next) => set(k, "owner", next ? rolePerson() : null)} slotProps={{ input: { role: "switch" } }} />}
        label={k.t("actions.ownerSwitch")}
      />
      {on && person(k, "owner")}
    </Box>
  );
}

const hint = (k: Kit) => (
  <Typography variant="caption" color="text.secondary">
    {k.t("actions.fallbackHint")}
  </Typography>
);

const attributeOf = (k: Kit): AutomationVocabularyField | undefined =>
  k.env.vocabulary.fields.find((f) => f.source === "attribute" && f.key === k.action.field);

const fieldSelect = (k: Kit) => {
  const options = k.env.vocabulary.fields
    .filter((f) => f.source === "attribute" && f.key)
    .map((f) => ({ key: f.key as string, label: k.env.labels.fieldNames[f.path] ?? k.t("sum.unknownField") }));
  const pick = (key: string) => k.onChange({ ...k.action, field: key, ...(k.action.kind === "set_field" ? { value: "" } : {}) });
  return at(k, "field", <Select label={k.t("actions.field")} value={str(k, "field")} options={options} onChange={pick} disabled={k.env.disabled} {...flags(k, "field")} />);
};

const VALUE_KINDS: Record<string, ValueInputProps["kind"]> = { boolean: "boolean", number: "number", multiselect: "options" };

/** The value a field is set to: the control its type needs, a text taking the same `{{…}}` values as any other text. */
function fieldValue(k: Kit) {
  const field = attributeOf(k);
  if (!field) return null;
  if (field.type === "text") return template(k, "value", k.t("actions.text"));
  if (field.type === "date") {
    // A day stored the old way, as text, reads as the fixed day it is.
    const held = typeof k.action.value === "string" && k.action.value ? { kind: "fixed", date: k.action.value } : k.action.value;
    return date(k, "value", k.t("value.value"), false, held);
  }
  const kind = VALUE_KINDS[field.type] ?? (field.options?.length ? "option" : "text");
  return at(
    k,
    "value",
    <ValueInput
      kind={kind}
      options={field.options?.map((o) => o.key)}
      optionNames={k.env.labels.optionNames[field.path]}
      cardNames={k.env.labels.cardNames}
      tagGroups={k.env.tagGroups}
      value={k.action.value}
      onChange={(v) => set(k, "value", v)}
      disabled={k.env.disabled}
      {...flags(k, "value")}
    />,
  );
}

function relatedCard(k: Kit) {
  const type = str(k, "card_type");
  const subtypes = k.env.subtypesOf(type);
  const pick = (key: string) =>
    k.onChange({ ...k.action, relation_type: key, card_type: k.env.relations.find((r) => r.key === key)?.otherType ?? "", subtype: null });
  return (
    <Box sx={column}>
      <Box sx={row}>
        {relationSelect(k, pick)}
        {type && <Chip variant="outlined" label={k.t("actions.newCardType", { type: k.env.labels.typeNames[type] ?? k.t("list.unknownType") })} sx={{ mt: 0.5 }} />}
        {subtypes.length > 0 &&
          at(
            k,
            "subtype",
            <Select label={k.t("actions.subtype")} value={str(k, "subtype")} options={subtypes} empty={k.t("actions.noSubtype")} disabled={k.env.disabled} onChange={(key) => set(k, "subtype", key || null)} />,
          )}
      </Box>
      {template(k, "name_template", k.t("actions.newCardName"))}
      {template(k, "description_template", k.t("actions.newCardDescription"), { multiline: true })}
    </Box>
  );
}

/** The card type at the other end changes with the relation, so a card picked for the old one no longer fits. */
const isNamedCard = (target: unknown) => (target as { kind?: string } | undefined)?.kind === "card";

function linkRelation(k: Kit) {
  const other = k.env.relations.find((r) => r.key === k.action.relation_type)?.otherType;
  return (
    <Box sx={column}>
      {relationSelect(k, (key) => k.onChange({ ...k.action, relation_type: key, ...(isNamedCard(k.action.target) ? { target: { kind: "card", card_id: "" } } : {}) }))}
      {card(k, "target", ["card", "parent", "related", "trigger_card"], other)}
    </Box>
  );
}

const archive = (k: Kit) => (
  <Box sx={{ display: "flex", flexDirection: "column" }}>
    <FormControlLabel
      control={<Checkbox color="warning" checked={k.action.confirm === true} disabled={k.env.disabled} onChange={(_e, on) => set(k, "confirm", on)} />}
      label={k.t("actions.confirmArchive")}
      required={req(k, "confirm")}
      data-problem-path={`${k.path}.confirm`}
    />
    <FormControlLabel
      control={<Checkbox checked={k.action.cascade_children === true} disabled={k.env.disabled} onChange={(_e, on) => set(k, "cascade_children", on)} />}
      label={k.t("actions.cascadeChildren")}
    />
  </Box>
);

const tags = (k: Kit) => (
  <Box sx={row}>
    {mode(k)}
    {at(
      k,
      "tag_ids",
      <Box sx={{ minWidth: 300 }}>
        <TagPicker
          size="small"
          label={k.t("value.tags")}
          groups={k.env.tagGroups}
          typeKey={k.env.subjectType}
          value={Array.isArray(k.action.tag_ids) ? (k.action.tag_ids as string[]) : []}
          disabled={k.env.disabled}
          {...flags(k, "tag_ids")}
          onChange={(ids) => set(k, "tag_ids", ids)}
        />
      </Box>,
    )}
  </Box>
);

const riskChoices = (k: Kit, list: keyof AutomationVocabulary["risk"], ns: string) =>
  k.env.vocabulary.risk[list].map((key) => ({ key, label: k.t(`grc:risks.${ns}.${key}`) }));

const createRisk = (k: Kit) => (
  <Box sx={column}>
    {template(k, "title_template", k.t("actions.riskTitle"))}
    {template(k, "description_template", k.t("actions.riskDescription"), { multiline: true })}
    <Box sx={row}>
      {choice(k, "category", k.t("actions.category"), riskChoices(k, "categories", "category"))}
      {choice(k, "probability", k.t("actions.probability"), riskChoices(k, "probabilities", "probability"), { minWidth: 160 })}
      {choice(k, "impact", k.t("actions.impact"), riskChoices(k, "impacts", "impact"), { minWidth: 160 })}
    </Box>
    {owner(k)}
    {date(k, "target", k.t("actions.targetDate"), true)}
  </Box>
);

const updateRisk = (k: Kit) => (
  <Box sx={column}>
    <Typography variant="body2" color="text.secondary">
      {k.t("actions.riskUpdateHelp")}
    </Typography>
    {template(k, "title_template", k.t("actions.riskTitle"))}
    {template(k, "description_template", k.t("actions.riskDescription"), { multiline: true })}
    {owner(k)}
    {date(k, "target", k.t("actions.targetDate"), true)}
  </Box>
);

const stakeholder = (k: Kit) => (
  <Box sx={column}>
    {choice(k, "role", k.t("actions.stakeholderRole"), k.env.roles)}
    {person(k, "assignee")}
    {hint(k)}
  </Box>
);

const textAction = (k: Kit) => (
  <Box sx={column}>
    <Box sx={row}>{mode(k)}</Box>
    {template(k, "template", k.t("actions.text"), { multiline: k.action.kind === "set_description" })}
  </Box>
);

const surveyParts = (k: Kit) => ({ action: k.action, onSet: (name: string, value: unknown) => set(k, name, value), env: k.env, path: k.path });

const sendSurvey = (k: Kit) => (
  <Box sx={column}>
    {template(k, "name_template", k.t("survey.name"))}
    {template(k, "message_template", k.t("survey.message"), { multiline: true })}
    {template(k, "description_template", k.t("survey.description"), { multiline: true })}
    <SurveyScope {...surveyParts(k)} />
  </Box>
);

const remindSurvey = (k: Kit) => (
  <Box sx={column}>
    {template(k, "title_template", k.t("actions.notifyTitle"))}
    {template(k, "message_template", k.t("actions.notifyMessage"), { multiline: true })}
    <ReminderLimits {...surveyParts(k)} />
  </Box>
);

const FORMS: Record<string, (k: Kit) => ReactNode> = {
  send_survey: sendSurvey,
  webhook: (k) => <WebhookForm action={k.action} onChange={k.onChange} env={k.env} path={k.path} />,
  remind_survey: remindSurvey,
  set_field: (k) => (
    <Box sx={row}>
      {fieldSelect(k)}
      {fieldValue(k)}
    </Box>
  ),
  clear_field: (k) => <Box sx={row}>{fieldSelect(k)}</Box>,
  set_lifecycle_date: (k) => (
    <Box sx={row}>
      {choice(k, "phase", k.t("value.phase"), PHASES.map((p) => ({ key: p, label: k.t(`common:lifecycle.${p}`) })))}
      {date(k, "date")}
    </Box>
  ),
  set_subtype: (k) => <Box sx={row}>{choice(k, "subtype", k.t("actions.subtype"), k.env.subtypes)}</Box>,
  set_parent: (k) => card(k, "target", ["card", "parent", "related", "trigger_card"], k.env.subjectType),
  set_name: textAction,
  set_description: textAction,
  set_tags: tags,
  create_related_card: relatedCard,
  link_relation: linkRelation,
  archive_card: archive,
  assign_stakeholder: stakeholder,
  remove_stakeholder: stakeholder,
  create_todo: (k) => (
    <Box sx={column}>
      {template(k, "description_template", k.t("actions.todoText"))}
      {person(k, "assignee")}
      {date(k, "due", k.t("actions.dueDate"), true)}
      {hint(k)}
    </Box>
  ),
  notify,
  create_risk: createRisk,
  update_risk: updateRisk,
  create_decision: (k) => (
    <Box sx={column}>
      {template(k, "title_template", k.t("actions.decisionTitle"))}
      {template(k, "context_template", k.t("actions.context"), { multiline: true })}
    </Box>
  ),
  stop: (k) => (
    <Typography variant="body2" color="text.secondary">
      {k.t("actions.stopHelp")}
    </Typography>
  ),
};

interface FormProps {
  action: AutomationAction;
  onChange: (action: AutomationAction) => void;
  env: FormEnv;
  path: string;
}

/** The form of one action. */
export function ActionForm({ action, onChange, env, path }: FormProps) {
  const { t } = useTranslation(["automations", "common", "grc"]);
  return FORMS[action.kind]?.({ action, onChange, env, path, t: t as unknown as T }) ?? null;
}
