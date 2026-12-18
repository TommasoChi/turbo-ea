import { useState } from "react";
import TextField from "@mui/material/TextField";

interface Range {
  integer?: boolean;
  min?: number;
  max?: number;
}

interface Props extends Range {
  label: string;
  value: unknown;
  /** A real number, or "" while the text is not one (or is out of range). */
  onChange: (value: number | "") => void;
  disabled?: boolean;
  error?: boolean;
  required?: boolean;
  /** A line under the field, tied to it for a screen reader. */
  helperText?: string;
  /** Dense inline editors (a condition row) pass "small"; a page-form field keeps the default. */
  size?: "small";
  /** Leaving the field empty or unreadable puts the held number back: for a value that always exists. */
  restoreOnBlur?: boolean;
}

const show = (value: unknown) => (typeof value === "number" ? String(value) : "");

const within = (n: number, { min, max }: Range) => (min === undefined || n >= min) && (max === undefined || n <= max);

function parse(text: string, range: Range): number | "" {
  const n = Number(text);
  const ok = text.trim() !== "" && Number.isFinite(n) && (!range.integer || Number.isInteger(n)) && within(n, range);
  return ok ? n : "";
}

/**
 * A number the person types. The text is kept as typed ("1." stays "1.") and only the parsed number goes
 * up, so the server gets a number and never a numeric string. A plain text input rather than `type=number`:
 * browsers hand back an empty value for a half-typed number and would erase it.
 */
export default function NumberField({ label, value, onChange, integer, min, max, disabled, error, required, helperText, size, restoreOnBlur }: Props) {
  const [raw, setRaw] = useState(show(value));
  const range = { integer, min, max };
  const typed = parse(raw, range);
  // A number set from outside (the row was reset) replaces the text; the echo of what was typed does not.
  const shown = typed === "" || typed === value ? raw : show(value);

  return (
    <TextField
      size={size}
      label={label}
      value={shown}
      disabled={disabled}
      required={required}
      helperText={helperText}
      error={error || (shown.trim() !== "" && typed === "")}
      onBlur={restoreOnBlur ? () => typed === "" && setRaw(show(value)) : undefined}
      onChange={(e) => {
        setRaw(e.target.value);
        onChange(parse(e.target.value, range));
      }}
      slotProps={{ htmlInput: { inputMode: integer ? "numeric" : "decimal" } }}
    />
  );
}
