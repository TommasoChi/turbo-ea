import { useEffect, useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import FormHelperText from "@mui/material/FormHelperText";
import IconButton from "@mui/material/IconButton";
import ListSubheader from "@mui/material/ListSubheader";
import MenuItem from "@mui/material/MenuItem";
import Snackbar from "@mui/material/Snackbar";
import TextField from "@mui/material/TextField";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import Typography from "@mui/material/Typography";
import type { AutomationConditionGroup, AutomationConditionRow, AutomationVocabulary, TagGroup } from "@/types";
import Glyph from "./Glyph";
import { bareField, isGroup, operatorsFor, valueKind } from "./ruleModel";
import type { SummaryLabels } from "./summary";
import ValueInput from "./ValueInput";

type ConditionNames = Pick<SummaryLabels, "fieldNames" | "optionNames" | "tagNames" | "userNames" | "cardNames">;

type Member = AutomationConditionRow | AutomationConditionGroup;

interface Context {
  vocabulary: AutomationVocabulary;
  names: ConditionNames;
  tagGroups: TagGroup[];
  /** A watched change only works when the rule starts on an update. */
  triggerKind: string;
  /** The rule is about surveys, not cards. */
  surveys?: boolean;
  disabled?: boolean;
  /** Called just before a filled row or group is removed: the root keeps what it needs to put it back. */
  onFilledRemoved: (removed: Member, parent: AutomationConditionGroup, parentPath: string, index: number) => void;
  /** Called with the place a row or group was removed from: focus goes there once it has rendered. */
  onRemoved: (parentPath: string, index: number) => void;
  /** A key that follows a row through every edit, so what a row shows is its own. */
  keyOf: (member: Member) => string;
  /** The row that replaces another keeps the other's key. */
  inherit: (from: Member, to: Member) => void;
}

const CHANGE = "change.";
const BLANK_ROW: AutomationConditionRow = { field: "", op: "", value: "" };
const isFilled = (m: Member): boolean => (isGroup(m) ? m.members.length > 0 : m.field !== "");

interface FieldOption {
  path: string;
  name: string;
  group: string;
}

/** The fields a row can watch, grouped; a field the row already holds stays on offer so it never shows blank. */
function fieldOptions(ctx: Context, held: string, unknownName: string, changeName: (f: string) => string): FieldOption[] {
  const { vocabulary, names, triggerKind } = ctx;
  const nameOf = (path: string) => names.fieldNames[path] ?? unknownName;
  // Watching a change only works when the rule starts on an update.
  const watchable = triggerKind === "card.updated" ? vocabulary.fields.filter((f) => vocabulary.change_operators[f.type]?.length) : [];
  const out: FieldOption[] = [
    ...vocabulary.fields.map((f) => ({ path: f.path, name: nameOf(f.path), group: f.group })),
    ...watchable.map((f) => ({ path: CHANGE + f.path, name: changeName(nameOf(f.path)), group: "change" })),
  ];
  if (held && !out.some((o) => o.path === held)) {
    const name = nameOf(bareField(held));
    out.push({ path: held, name: held.startsWith(CHANGE) ? changeName(name) : name, group: "other" });
  }
  return out;
}

function RowEditor({ row, path, ctx, onChange, onRemove }: {
  row: AutomationConditionRow;
  path: string;
  ctx: Context;
  onChange: (row: AutomationConditionRow) => void;
  onRemove: () => void;
}) {
  const { t } = useTranslation("automations");
  const { vocabulary, names, disabled } = ctx;
  const options = fieldOptions(ctx, row.field, t("sum.unknownField"), (field) => t("sum.change", { field }));
  const operators = operatorsFor(vocabulary, row.field);
  const kind = valueKind(vocabulary, row.field, row.op);
  const bare = bareField(row.field);
  const vocabField = vocabulary.fields.find((f) => f.path === bare);

  const setField = (field: string) => onChange({ field, op: operatorsFor(vocabulary, field)[0] ?? "", value: "" });
  const setOp = (op: string) => {
    const same = valueKind(vocabulary, row.field, op) === kind;
    onChange(same ? { ...row, op } : { ...row, op, value: "" });
  };

  const groups: ReactNode[] = [];
  const seen = new Set<string>();
  for (const o of options) {
    if (!seen.has(o.group)) {
      seen.add(o.group);
      groups.push(<ListSubheader key={`h-${o.group}`}>{t(`fieldGroup.${o.group}`, { defaultValue: t("fieldGroup.other") })}</ListSubheader>);
    }
    groups.push(
      <MenuItem key={o.path} value={o.path}>
        {o.name}
      </MenuItem>,
    );
  }

  return (
    <Box sx={{ display: "flex", gap: 1, alignItems: "flex-start", flexWrap: "wrap" }}>
      <Box data-problem-path={`${path}.field`} sx={{ minWidth: "min(100%, 240px)", flex: "1 1 240px" }}>
        {/* A long field name wraps rather than truncating, in any language. */}
        <TextField select fullWidth size="small" sx={{ "& .MuiSelect-select": { whiteSpace: "normal" } }} label={t("conditions.field")} value={row.field} disabled={disabled} onChange={(e) => setField(e.target.value)}>
          {groups}
        </TextField>
      </Box>
      <Box data-problem-path={`${path}.op`} sx={{ minWidth: 180, flex: "1 1 180px" }}>
        <TextField select fullWidth size="small" label={t("conditions.operator")} value={row.op} disabled={disabled || !row.field} onChange={(e) => setOp(e.target.value)}>
          {operators.map((op) => (
            <MenuItem key={op} value={op}>
              {t(`operator.${op}`, { value: t("sum.missing"), defaultValue: t("operator.unknown") })}
            </MenuItem>
          ))}
        </TextField>
      </Box>
      {row.op && kind !== "none" && (
        <Box data-problem-path={`${path}.value`} sx={{ minWidth: 200, flex: "2 1 220px" }}>
          <ValueInput
            key={`${row.field}:${row.op}`}
            kind={kind}
            unit={vocabulary.count_value_ops.includes(row.op) ? "count" : "days"}
            options={vocabField?.options?.map((o) => o.key)}
            optionNames={names.optionNames[bare]}
            cardNames={names.cardNames}
            tagGroups={ctx.tagGroups}
            value={row.value}
            onChange={(value) => onChange({ ...row, value })}
            disabled={disabled}
          />
        </Box>
      )}
      {!disabled && (
        <IconButton aria-label={t("conditions.removeRow")} onClick={onRemove} sx={{ mt: 0.25 }}>
          <Glyph icon="delete" size={20} />
        </IconButton>
      )}
    </Box>
  );
}

function GroupEditor({ group, path, depth, ctx, onChange, onRemove }: {
  group: AutomationConditionGroup;
  path: string;
  depth: number;
  ctx: Context;
  onChange: (group: AutomationConditionGroup) => void;
  onRemove?: () => void;
}) {
  const { t } = useTranslation("automations");
  const { limits } = ctx.vocabulary;
  const full = group.members.length >= limits.max_members;
  const canNest = depth + 1 < limits.max_depth;
  const setMember = (i: number, m: Member) => {
    ctx.inherit(group.members[i], m);
    onChange({ ...group, members: group.members.map((x, j) => (j === i ? m : x)) });
  };
  const removeMember = (i: number) => {
    if (isFilled(group.members[i])) ctx.onFilledRemoved(group.members[i], group, path, i);
    ctx.onRemoved(path, i);
    onChange({ ...group, members: group.members.filter((_, j) => j !== i) });
  };
  const add = (m: Member) => onChange({ ...group, members: [...group.members, m] });

  return (
    <Box
      role="group"
      aria-label={t(depth === 0 ? "conditions.root" : "conditions.nested")}
      data-problem-path={path}
      sx={{ display: "flex", flexDirection: "column", gap: 1.5, ...(depth > 0 && { pl: 2, borderLeft: 3, borderColor: "divider" }) }}
    >
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
        <Typography variant="body2" color="text.secondary">
          {t("conditions.match")}
        </Typography>
        <ToggleButtonGroup
          exclusive
          size="small"
          value={group.mode}
          disabled={ctx.disabled}
          aria-label={t("conditions.mode")}
          onChange={(_e, mode: "all" | "any" | null) => mode && onChange({ ...group, mode })}
        >
          <ToggleButton value="all">{t("conditions.all")}</ToggleButton>
          <ToggleButton value="any">{t("conditions.any")}</ToggleButton>
        </ToggleButtonGroup>
        <Typography variant="body2" color="text.secondary" sx={{ flexGrow: 1 }}>
          {t("conditions.ofThese")}
        </Typography>
        {onRemove && !ctx.disabled && (
          <IconButton aria-label={t("conditions.removeGroup")} onClick={onRemove}>
            <Glyph icon="delete" size={20} />
          </IconButton>
        )}
      </Box>
      {!group.members.length && (
        <Typography variant="body2" color="text.secondary">
          {t(ctx.surveys ? "conditions.emptySurveys" : "conditions.empty")}
        </Typography>
      )}
      {group.members.map((m, i) => {
        const here = `${path}.members[${i}]`;
        return isGroup(m) ? (
          <GroupEditor key={ctx.keyOf(m)} group={m} path={here} depth={depth + 1} ctx={ctx} onChange={(g) => setMember(i, g)} onRemove={() => removeMember(i)} />
        ) : (
          <div key={ctx.keyOf(m)} data-problem-path={here}>
            <RowEditor row={m} path={here} ctx={ctx} onChange={(r) => setMember(i, r)} onRemove={() => removeMember(i)} />
          </div>
        );
      })}
      {!ctx.disabled && (
        <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
          <Button size="small" data-add-for={path} startIcon={<Glyph icon="add" />} disabled={full} onClick={() => add({ ...BLANK_ROW })}>
            {t("conditions.add")}
          </Button>
          {canNest && (
            <Button size="small" startIcon={<Glyph icon="account_tree" />} disabled={full} onClick={() => add({ mode: "all", members: [] })}>
              {t("conditions.addGroup")}
            </Button>
          )}
          {full && <FormHelperText>{t("problems.too_many_members", { max: limits.max_members })}</FormHelperText>}
        </Box>
      )}
    </Box>
  );
}

interface Props extends Omit<Context, "onFilledRemoved" | "onRemoved" | "keyOf" | "inherit"> {
  group: AutomationConditionGroup;
  onChange: (group: AutomationConditionGroup) => void;
}

const ROOT = "root";

/** Puts a removed row or group back at its index in the group it came from, found by its key; the end of the root when that group is gone. */
function insertInto(
  root: AutomationConditionGroup,
  parentKey: string,
  keyOf: (m: Member) => string,
  index: number,
  member: Member,
): AutomationConditionGroup {
  const put = (g: AutomationConditionGroup, key: string): AutomationConditionGroup | null => {
    if (key === parentKey) {
      const at = Math.min(index, g.members.length);
      return { ...g, members: [...g.members.slice(0, at), member, ...g.members.slice(at)] };
    }
    for (const [j, m] of g.members.entries()) {
      const inner = isGroup(m) ? put(m, keyOf(m)) : null;
      if (inner) return { ...g, members: g.members.map((x, k) => (k === j ? inner : x)) };
    }
    return null;
  };
  return put(root, ROOT) ?? { ...root, members: [...root.members, member] };
}

interface Removed {
  member: Member;
  /** The key of the group it left (ROOT for the top one): keys follow a group through edits, an index path does not. */
  parentKey: string;
  index: number;
}

/** The "If" step: an All / Any group of rows (field, operator, value) with one level of nested group. */
export default function ConditionBuilder({ group, onChange, ...rest }: Props) {
  const { t } = useTranslation(["automations", "common"]);
  // The last removed row or group: Undo puts it back where it was, whatever was edited since.
  const [undo, setUndo] = useState<Removed | null>(null);
  const keys = useRef(new WeakMap<object, string>());
  const counter = useRef(0);
  const box = useRef<HTMLDivElement>(null);
  const focusAfter = useRef<{ parentPath: string; index: number } | null>(null);
  const keyOf = (m: Member) => {
    let k = keys.current.get(m);
    if (!k) {
      k = `m${counter.current++}`;
      keys.current.set(m, k);
    }
    return k;
  };
  const ctx: Context = {
    ...rest,
    keyOf,
    inherit: (from, to) => keys.current.set(to, keyOf(from)),
    onFilledRemoved: (member, parent, parentPath, index) =>
      setUndo({ member, parentKey: parentPath === "conditions" ? ROOT : keyOf(parent), index }),
    onRemoved: (parentPath, index) => {
      focusAfter.current = { parentPath, index };
    },
  };
  useEffect(() => {
    const target = focusAfter.current;
    if (!target || !box.current) return;
    focusAfter.current = null;
    const next = `[data-problem-path="${target.parentPath}.members[${target.index}]"]`;
    const toFocus =
      box.current.querySelector<HTMLElement>(`${next} [role="combobox"], ${next} button`) ??
      box.current.querySelector<HTMLElement>(`[data-add-for="${target.parentPath}"]`);
    toFocus?.focus();
  });
  return (
    <div ref={box}>
      <GroupEditor group={group} path="conditions" depth={0} ctx={ctx} onChange={onChange} />
      <Snackbar
        open={!!undo}
        autoHideDuration={12000}
        onClose={(_e, reason) => reason !== "clickaway" && setUndo(null)}
        message={t("conditions.removed")}
        action={
          <Button
            color="inherit"
            size="small"
            onClick={() => {
              if (undo) onChange(insertInto(group, undo.parentKey, keyOf, undo.index, undo.member));
              setUndo(null);
            }}
          >
            {t("common:actions.undo")}
          </Button>
        }
      />
    </div>
  );
}
