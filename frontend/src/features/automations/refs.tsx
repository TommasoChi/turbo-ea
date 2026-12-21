/**
 * The small inputs an action's forms share: who (a person), which card, when (a date) and a text with
 * the values it can use. Each is a pick from what the rule's trigger and card type can offer, never a code.
 */
import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import CardPicker, { type CardOption } from "@/components/CardPicker";
import { DateField } from "@/components/DateField";
import type { AutomationCardRef } from "@/types";
import { cardKinds, keeping, personKinds } from "./actionModel";
import NumberField from "./NumberField";
import { UserInput } from "./ValueInput";

export interface Named {
  key: string;
  label: string;
}
/** A relation type that reaches the rule's card type, named from that side, and the type at its other end. */
export interface RelationOption extends Named {
  otherType: string;
}

interface PersonRef {
  kind?: string;
  user_id?: string;
  role?: string;
}

interface PersonProps {
  value: unknown;
  onChange: (ref: PersonRef) => void;
  /** The kinds the server's vocabulary lists. */
  offered: string[];
  triggerKind: string;
  roles: Named[];
  hasHierarchy: boolean;
  disabled?: boolean;
  required?: boolean;
  error?: boolean;
  /** Where the input sits in the rule: its role and user inputs are anchored under it. */
  path?: string;
}

/** A person: a named user, the holder of a role, the person who triggered the rule, or the holder of a role on the parent. */
export function PersonRefInput({ value, onChange, offered, triggerKind, roles, hasHierarchy, disabled, required, error, path }: PersonProps) {
  const { t } = useTranslation("automations");
  const ref = (value ?? {}) as PersonRef;
  const kinds = personKinds(offered, triggerKind, hasHierarchy, ref.kind);
  const setKind = (kind: string) =>
    onChange(kind === "user" ? { kind, user_id: "" } : kind === "actor" ? { kind } : { kind, role: "" });
  const roleKeys = keeping(
    roles.map((r) => r.key),
    ref.role,
  );
  return (
    <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "flex-start" }}>
      <TextField select size="small" required={required} error={error} label={t("refs.who")} value={ref.kind ?? ""} disabled={disabled} onChange={(e) => setKind(e.target.value)} sx={{ minWidth: 240 }}>
        {kinds.map((k) => (
          <MenuItem key={k} value={k}>
            {t(`refs.person.${k}`)}
          </MenuItem>
        ))}
      </TextField>
      {(ref.kind === "role_holder" || ref.kind === "parent_role_holder") && (
        <Box data-problem-path={path && `${path}.role`}>
          <TextField select size="small" required label={t("refs.role")} value={ref.role ?? ""} disabled={disabled} onChange={(e) => onChange({ ...ref, role: e.target.value })} sx={{ minWidth: 180 }}>
            {roleKeys.map((k) => (
              <MenuItem key={k} value={k}>
                {roles.find((r) => r.key === k)?.label ?? t("names.role")}
              </MenuItem>
            ))}
          </TextField>
        </Box>
      )}
      {ref.kind === "user" && (
        <Box data-problem-path={path && `${path}.user_id`} sx={{ minWidth: 240 }}>
          <UserInput value={ref.user_id ?? ""} disabled={disabled} onChange={(id) => onChange({ ...ref, user_id: String(id) })} />
        </Box>
      )}
    </Box>
  );
}

interface CardProps {
  value: unknown;
  onChange: (ref: AutomationCardRef) => void;
  /** The kinds the server's vocabulary lists, narrowed to the ones this action allows. */
  offered: string[];
  allowed?: string[];
  triggerKind: string;
  relations: RelationOption[];
  hasHierarchy: boolean;
  /** The card type the picker browses. */
  cardType?: string;
  cardNames: Record<string, string>;
  disabled?: boolean;
  required?: boolean;
  error?: boolean;
  /** Where the input sits in the rule: its card and relation inputs are anchored under it. */
  path?: string;
}

/** A named card: the shared picker, or for a card the caller cannot read a neutral chip that is never looked up and goes back as it came. */
function NamedCard({ value, cardType, cardNames, disabled, onChange, path }: Pick<CardProps, "cardType" | "cardNames" | "disabled" | "path"> & { value: AutomationCardRef; onChange: CardProps["onChange"] }) {
  const { t } = useTranslation("automations");
  // A card picked just now is named here before the sentence's own lookup has seen it.
  const [picked, setPicked] = useState<CardOption | null>(null);
  if (value.hidden) {
    return (
      <Chip
        variant="outlined"
        label={t("names.hiddenCard")}
        onDelete={disabled ? undefined : () => onChange({ kind: "card", card_id: "" })}
        sx={{ mt: 0.5 }}
      />
    );
  }
  const id = value.card_id ?? "";
  const named = picked?.id === id ? picked : { id, name: cardNames[id] ?? t("names.card"), type: cardType ?? "" };
  return (
    <Box data-problem-path={path && `${path}.card_id`} sx={{ minWidth: 260 }}>
      <CardPicker
        size="small"
        types={cardType}
        label={t("value.card")}
        value={id ? named : null}
        disabled={disabled}
        onChange={(card) => {
          setPicked(card);
          onChange({ kind: "card", card_id: card?.id ?? "" });
        }}
      />
    </Box>
  );
}

/** A card: a named one, this card, its parent, a related card by relation type, or the other end of the triggering relation. */
export function CardRefInput({ value, onChange, offered, allowed, triggerKind, relations, hasHierarchy, cardType, cardNames, disabled, required, error, path }: CardProps) {
  const { t } = useTranslation("automations");
  const ref = (value ?? {}) as AutomationCardRef;
  const kinds = cardKinds(allowed ? offered.filter((k) => allowed.includes(k)) : offered, triggerKind, hasHierarchy, relations.length, ref.kind);
  const setKind = (kind: string) =>
    onChange(kind === "card" ? { kind, card_id: "" } : kind === "related" ? { kind, relation_type: "" } : { kind });
  return (
    <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "flex-start" }}>
      <TextField select size="small" required={required} error={error} label={t("refs.whichCard")} value={ref.kind ?? ""} disabled={disabled} onChange={(e) => setKind(e.target.value)} sx={{ minWidth: 240 }}>
        {kinds.map((k) => (
          <MenuItem key={k} value={k}>
            {t(`refs.card.${k}`)}
          </MenuItem>
        ))}
      </TextField>
      {ref.kind === "card" && <NamedCard path={path} value={ref} cardType={cardType} cardNames={cardNames} disabled={disabled} onChange={onChange} />}
      {ref.kind === "related" && (
        <Box data-problem-path={path && `${path}.relation_type`}>
          <TextField select size="small" required label={t("refs.relation")} value={ref.relation_type ?? ""} disabled={disabled} onChange={(e) => onChange({ ...ref, relation_type: e.target.value })} sx={{ minWidth: 240 }}>
            {relations.map((r) => (
              <MenuItem key={r.key} value={r.key}>
                {r.label}
              </MenuItem>
            ))}
          </TextField>
        </Box>
      )}
    </Box>
  );
}

interface DateSpec {
  kind?: string;
  days?: number;
  date?: string;
}
const DAYS_RANGE = { min: -3650, max: 3650 };

interface DateProps {
  value: unknown;
  onChange: (spec: DateSpec | null) => void;
  label?: string;
  /** A date that may be left out (a due date): adds "None". */
  allowNone?: boolean;
  disabled?: boolean;
  required?: boolean;
  error?: boolean;
}

/** A date given as today, today plus a number of days, or a fixed day. */
export function DateSpecInput({ value, onChange, label, allowNone, disabled, required, error }: DateProps) {
  const { t } = useTranslation("automations");
  const spec = value as DateSpec | null | undefined;
  const kind = spec?.kind ?? "";
  const setKind = (next: string) => {
    if (!next) return onChange(null);
    if (next === "today_plus") return onChange({ kind: next, days: 30 });
    onChange(next === "fixed" ? { kind: next, date: "" } : { kind: next });
  };
  return (
    <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "flex-start" }}>
      <TextField
        select
        size="small"
        label={label ?? t("dateSpec.kind")}
        required={required}
        error={error}
        value={kind}
        disabled={disabled}
        onChange={(e) => setKind(e.target.value)}
        slotProps={{ select: { displayEmpty: true } }}
        sx={{ minWidth: 240 }}
      >
        {allowNone && <MenuItem value="">{t("dateSpec.none")}</MenuItem>}
        {["today", "today_plus", "fixed"].map((k) => (
          <MenuItem key={k} value={k}>
            {t(`dateSpec.${k}`)}
          </MenuItem>
        ))}
      </TextField>
      {kind === "today_plus" && (
        <NumberField
          size="small"
          integer
          {...DAYS_RANGE}
          label={t("dateSpec.days")}
          value={spec?.days}
          disabled={disabled}
          onChange={(n) => onChange(n === "" ? { kind: "today_plus" } : { kind: "today_plus", days: n })}
        />
      )}
      {kind === "fixed" && (
        <DateField size="small" label={t("dateSpec.day")} value={spec?.date ?? ""} disabled={disabled} onChange={(date) => onChange({ kind: "fixed", date })} />
      )}
    </Box>
  );
}

export interface Variable {
  path: string;
  label: string;
}

interface TemplateProps {
  value: unknown;
  onChange: (text: string) => void;
  label: string;
  variables: Variable[];
  multiline?: boolean;
  required?: boolean;
  error?: boolean;
  disabled?: boolean;
  helperText?: string;
}

/** A text with `{{value}}` placeholders; the values it can use are chips that insert themselves where the caret is. */
export function TemplateInput({ value, onChange, label, variables, multiline, required, error, disabled, helperText }: TemplateProps) {
  const { t } = useTranslation("automations");
  const input = useRef<HTMLInputElement | HTMLTextAreaElement>(null);
  const text = typeof value === "string" ? value : "";
  const insert = (path: string) => {
    const token = `{{${path}}}`;
    const at = input.current;
    const from = at?.selectionStart ?? text.length;
    const to = at?.selectionEnd ?? text.length;
    onChange(text.slice(0, from) + token + text.slice(to));
  };
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 0.5 }}>
      <TextField
        fullWidth
        size="small"
        label={label}
        value={text}
        multiline={multiline}
        minRows={multiline ? 2 : undefined}
        disabled={disabled}
        required={required}
        error={error}
        helperText={helperText}
        inputRef={input}
        onChange={(e) => onChange(e.target.value)}
      />
      {!disabled && variables.length > 0 && (
        <Box role="group" aria-label={t("template.insert")} sx={{ display: "flex", gap: 0.5, flexWrap: "wrap" }}>
          {variables.map((v) => (
            <Chip key={v.path} size="small" variant="outlined" label={v.label} title={`{{${v.path}}}`} onClick={() => insert(v.path)} />
          ))}
        </Box>
      )}
    </Box>
  );
}
