import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import Autocomplete from "@mui/material/Autocomplete";
import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import CardPicker, { type CardOption } from "@/components/CardPicker";
import { DateField } from "@/components/DateField";
import TagPicker from "@/components/TagPicker";
import UserMultiSelect, { fetchUserOptions, type UserOption } from "@/components/UserMultiSelect";
import { useAbortableEffect } from "@/hooks/useLatestRequest";
import { PHASES } from "@/lib/lifecyclePhases";
import type { TagGroup } from "@/types";
import NumberField from "./NumberField";
import { isHiddenCard, type ValueKind } from "./ruleModel";

interface Props {
  /** `boolean` is for the editor's action step: no condition operator asks for one. */
  kind: ValueKind | "boolean";
  /** What a whole number counts: days (the default) or related cards. */
  unit?: "days" | "count";
  /** The option keys of a select field, and their names by key. */
  options?: string[];
  optionNames?: Record<string, string>;
  /** Card names by id, for cards already in the value. */
  cardNames: Record<string, string>;
  tagGroups: TagGroup[];
  value: unknown;
  onChange: (value: unknown) => void;
  disabled?: boolean;
  error?: boolean;
  required?: boolean;
}

export type ValueInputProps = Props;

const strings = (v: unknown): string[] =>
  (Array.isArray(v) ? v : v ? [v] : []).filter((x): x is string => typeof x === "string");

interface Choice {
  /** The keys on offer, and their names. */
  keys: string[];
  names: (key: string) => string;
}

function ChoiceInput({ label, multiple, value, onChange, disabled, error, required, choice }: {
  label: string;
  multiple: boolean;
  value: unknown;
  onChange: (v: unknown) => void;
  disabled?: boolean;
  error?: boolean;
  required?: boolean;
  choice: Choice;
}) {
  const picked = strings(value);
  // A stored key the vocabulary no longer lists stays visible, so the row never hides what it holds.
  const keys = [...new Set([...choice.keys, ...picked])];
  if (!multiple) {
    return (
      <TextField select size="small" label={label} value={picked[0] ?? ""} disabled={disabled} error={error} required={required} onChange={(e) => onChange(e.target.value)}>
        {keys.map((k) => (
          <MenuItem key={k} value={k}>
            {choice.names(k)}
          </MenuItem>
        ))}
      </TextField>
    );
  }
  return (
    <Autocomplete
      multiple
      disableCloseOnSelect
      size="small"
      options={keys}
      value={picked}
      disabled={disabled}
      getOptionLabel={choice.names}
      onChange={(_, next) => onChange(next)}
      renderInput={(params) => <TextField {...params} label={label} error={error} required={required} />}
    />
  );
}

function BetweenInput({ value, onChange, disabled, error }: Pick<Props, "value" | "onChange" | "disabled" | "error">) {
  const { t } = useTranslation("automations");
  // A half-filled range is not a value, so those bounds live here; a whole range is read from the value.
  const [typed, setBounds] = useState<(number | "")[]>(["", ""]);
  const bounds = Array.isArray(value) ? value.map((n) => (typeof n === "number" ? n : "")) : typed;
  const set = (i: number) => (n: number | "") => {
    const next = bounds.map((b, j) => (j === i ? n : b));
    setBounds(next);
    // Both numbers or nothing: a half-filled range is not a value.
    onChange(next.every((b) => b !== "") ? next : "");
  };
  return (
    <Box sx={{ display: "flex", gap: 1 }}>
      <NumberField size="small" label={t("value.from")} value={bounds[0]} onChange={set(0)} disabled={disabled} error={error} />
      <NumberField size="small" label={t("value.to")} value={bounds[1]} onChange={set(1)} disabled={disabled} error={error} />
    </Box>
  );
}

const parseList = (text: string) => text.split(",").map((s) => s.trim()).filter(Boolean);

function ListInput({ value, onChange, disabled, error }: Pick<Props, "value" | "onChange" | "disabled" | "error">) {
  const { t } = useTranslation("automations");
  const [raw, setRaw] = useState(strings(value).join(", "));
  const held = strings(value);
  // The typed text stays while it still says what the value holds (a trailing comma, spaces); otherwise the value wins.
  const same = parseList(raw).join("\n") === held.join("\n");
  return (
    <TextField
      size="small"
      label={t("value.list")}
      value={same ? raw : held.join(", ")}
      disabled={disabled}
      error={error}
      onChange={(e) => {
        setRaw(e.target.value);
        onChange(parseList(e.target.value));
      }}
    />
  );
}

/** One person, chosen with the shared user picker; it keeps the last one picked. */
export function UserInput({
  value,
  onChange,
  disabled,
  label,
  describedBy,
}: Pick<Props, "value" | "onChange" | "disabled"> & { label?: string; describedBy?: string }) {
  const { t } = useTranslation("automations");
  const [picked, setPicked] = useState<UserOption | null>(null);
  const id = typeof value === "string" ? value : "";
  useAbortableEffect(
    async ({ isCurrent }) => {
      if (!id || picked?.id === id) return;
      const users = await fetchUserOptions().catch(() => null);
      if (users && isCurrent()) setPicked(users.find((u) => u.id === id) ?? null);
    },
    [id, picked?.id],
  );
  return (
    <UserMultiSelect
      label={label ?? t("value.person")}
      value={picked && picked.id === id ? [picked] : []}
      disabled={disabled}
      describedBy={describedBy}
      onChange={(next) => {
        const last = next[next.length - 1] ?? null;
        setPicked(last);
        onChange(last?.id ?? "");
      }}
    />
  );
}

function CardInput({ multiple, value, onChange, cardNames, disabled, error }: Pick<Props, "value" | "onChange" | "cardNames" | "disabled" | "error"> & { multiple: boolean }) {
  const { t } = useTranslation("automations");
  // A card picked just now is named here before the sentence's own lookup has seen it.
  const known = useRef(new Map<string, CardOption>());
  const option = (id: string): CardOption =>
    known.current.get(id) ?? { id, name: cardNames[id] ?? t("names.card"), type: "" };
  const remember = (c: CardOption) => known.current.set(c.id, c);
  // A card the caller cannot read is a token: shown as a neutral chip, never given to the picker, sent back as it came.
  const all = strings(value);
  const hidden = all.filter(isHiddenCard);
  const ids = all.filter((v) => !isHiddenCard(v));
  const chips = hidden.map((token) => (
    <Chip
      key={token}
      size="small"
      variant="outlined"
      label={t("names.hiddenCard")}
      onDelete={disabled ? undefined : () => onChange(multiple ? all.filter((v) => v !== token) : "")}
    />
  ));
  if (multiple) {
    return (
      <Box sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
        {chips.length > 0 && <Box sx={{ display: "flex", gap: 0.5, flexWrap: "wrap" }}>{chips}</Box>}
        <CardPicker
          multiple
          size="small"
          label={t("value.cards")}
          value={ids.map(option)}
          disabled={disabled}
          error={error}
          onChange={(next) => {
            next.forEach(remember);
            onChange([...hidden, ...next.map((c) => c.id)]);
          }}
        />
      </Box>
    );
  }
  if (hidden.length) return <Box>{chips}</Box>;
  return (
    <CardPicker
      size="small"
      label={t("value.card")}
      value={ids[0] ? option(ids[0]) : null}
      disabled={disabled}
      error={error}
      onChange={(next) => {
        if (next) remember(next);
        onChange(next?.id ?? "");
      }}
    />
  );
}

/** The input a condition row's value needs: one control per kind of value, sending the JSON type the server expects. */
export default function ValueInput(props: Props) {
  const { kind, unit, options = [], optionNames = {}, cardNames, tagGroups, value, onChange, disabled, error, required } = props;
  const { t } = useTranslation(["automations", "common"]);
  const unnamed = t("value.unnamedOption");
  const phase: Choice = { keys: [...PHASES], names: (k) => t(`common:lifecycle.${k}`, { defaultValue: unnamed }) };
  const common = { value, onChange, disabled, error, required };

  switch (kind) {
    case "none":
      return null;
    case "text":
      return <TextField size="small" label={t("value.value")} disabled={disabled} error={error} required={required} value={typeof value === "string" ? value : ""} onChange={(e) => onChange(e.target.value)} />;
    case "date":
      return <DateField size="small" label={t("value.date")} disabled={disabled} error={error} required={required} value={typeof value === "string" ? value : ""} onChange={onChange} />;
    case "number":
      return <NumberField size="small" label={t("value.number")} {...common} />;
    case "int":
      return <NumberField size="small" integer min={0} label={t(unit === "count" ? "value.count" : "value.days")} {...common} />;
    case "between":
      return <BetweenInput {...common} />;
    case "boolean":
      return (
        <TextField select size="small" label={t("value.value")} disabled={disabled} error={error} required={required} value={typeof value === "boolean" ? String(value) : ""} onChange={(e) => onChange(e.target.value === "true")}>
          <MenuItem value="true">{t("common:labels.yes")}</MenuItem>
          <MenuItem value="false">{t("common:labels.no")}</MenuItem>
        </TextField>
      );
    case "option":
      return <ChoiceInput label={t("value.value")} multiple={false} {...common} choice={{ keys: options, names: (k) => optionNames[k] ?? unnamed }} />;
    case "options":
      return <ChoiceInput label={t("value.values")} multiple {...common} choice={{ keys: options, names: (k) => optionNames[k] ?? unnamed }} />;
    case "phase":
      return <ChoiceInput label={t("value.phase")} multiple={false} {...common} choice={phase} />;
    case "phases":
      return <ChoiceInput label={t("value.phases")} multiple {...common} choice={phase} />;
    case "tags":
      return <TagPicker size="small" label={t("value.tags")} groups={tagGroups} value={strings(value)} disabled={disabled} onChange={onChange} />;
    case "user":
      return <UserInput value={value} onChange={onChange} disabled={disabled} />;
    case "card":
      return <CardInput multiple={false} {...common} cardNames={cardNames} />;
    case "cards":
      return <CardInput multiple {...common} cardNames={cardNames} />;
    case "list":
      return <ListInput {...common} />;
  }
}
