import { useState } from "react";
import {
  Box,
  Button,
  IconButton,
  MenuItem,
  Stack,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
} from "@mui/material";
import { useTranslation } from "react-i18next";
import MaterialSymbol from "@/components/MaterialSymbol";
import type { NativeAppearancePatch } from "@/types";
import type { ItemInfo } from "./engine/ArchimateEngine";
import type { Rgb } from "./exchange/exchangeModel";
import { nativeFormatDefaults } from "./engine/nativeAppearance";
import { ARCHIMATE_TEXT_COLOR } from "@/theme/tokens";
import { isConnector } from "./taxonomy/elements";

const hex = (color?: Rgb | null) =>
  `#${[color?.r ?? 0, color?.g ?? 0, color?.b ?? 0].map((n) => n.toString(16).padStart(2, "0")).join("")}`;
const parseColor = (value: string): Rgb => ({
  r: Number.parseInt(value.slice(1, 3), 16),
  g: Number.parseInt(value.slice(3, 5), 16),
  b: Number.parseInt(value.slice(5, 7), 16),
});

function Colour({
  label,
  value,
  onChange,
}: {
  label: string;
  value?: Rgb | null;
  onChange: (value: Rgb | null) => void;
}) {
  const { t } = useTranslation("archimate");
  return (
    <Stack direction="row" alignItems="center" spacing={1}>
      <Typography variant="body2" sx={{ flex: 1 }}>
        {label}
      </Typography>
      <Box
        component="input"
        type="color"
        aria-label={label}
        value={value ? hex(value) : ARCHIMATE_TEXT_COLOR}
        data-mixed={value === null ? true : undefined}
        onChange={(e: React.ChangeEvent<HTMLInputElement>) => onChange(parseColor(e.target.value))}
        sx={{ width: 32, height: 28, p: 0, border: 0,
          "&::-webkit-color-swatch": { visibility: value === null ? "hidden" : "visible" },
          "&::-moz-color-swatch": { visibility: value === null ? "hidden" : "visible" },
        }}
      />
      {value === null && <Typography variant="caption">{t("format.mixed")}</Typography>}
      <IconButton
        aria-label={t("format.resetField", { field: label })}
        size="small"
        onClick={() => onChange(null)}
      >
        <MaterialSymbol icon="format_color_reset" size={18} />
      </IconButton>
    </Stack>
  );
}

function Choices<T extends string>({
  label,
  value,
  choices,
  onChange,
  disabled,
}: {
  label: string;
  value: T | null;
  choices: readonly T[];
  onChange: (value: T) => void;
  disabled?: boolean;
}) {
  const { t } = useTranslation("archimate");
  return (
    <Box>
      <Typography variant="body2">{label}</Typography>
      <ToggleButtonGroup
        fullWidth
        size="small"
        exclusive
        value={value}
        disabled={disabled}
        aria-label={label}
        onChange={(_, next: T | null) => {
          if (next) onChange(next);
        }}
      >
        {choices.map((choice) => (
          <ToggleButton key={choice} value={choice} aria-label={t(`format.${choice}`)}>
            {t(`format.${choice}`)}
          </ToggleButton>
        ))}
      </ToggleButtonGroup>
    </Box>
  );
}

export default function AppearanceControls({
  info: selectedInfo,
  items = [],
  ids,
  onPatch,
  onReset,
  onMenu,
  disabled,
}: {
  info: ItemInfo | null;
  items?: ItemInfo[];
  ids: string[];
  onPatch: (ids: string[], patch: NativeAppearancePatch) => void;
  onReset?: (ids: string[]) => void;
  onMenu?: (id: string, anchor: { left: number; top: number }) => void;
  disabled?: boolean;
}) {
  const { t } = useTranslation("archimate");
  const patch = (value: NativeAppearancePatch) => onPatch(ids, value);
  const { info, mixed } = selectionAppearance(selectedInfo, items);
  const line = info?.kind === "relationship";
  const appearance = info?.appearance ?? {};
  const nameArea = !isConnector(info?.type ?? "");
  const orientation = mixed.has("orientation") ? null : appearance.orientation ?? "horizontal";
  if (items.some(item => item.kind !== items[0].kind)) return null;
  return (
    <Box
      component="fieldset"
      disabled={disabled}
      sx={{ m: 0, p: 0, border: 0, mt: 1.5, minWidth: 0 }}
    >
      <Stack spacing={1.5}>
        <Colour
          label={t(line ? "format.lineColor" : "format.borderColor")}
          value={info?.lineColor}
          onChange={(value) => patch({ lineColor: value })}
        />
        {line ? (
          <>
            <Choices
              label={t("format.relationshipName")}
              value={orientation}
              choices={["horizontal", "vertical"] as const}
              onChange={(orientation) => patch({ orientation })}
              disabled={!info.name}
            />
            <Button disabled={!info.name} onClick={() => patch({ dx: null, dy: null })}>
              {t("format.recenter")}
            </Button>
            {onMenu && (
              <Button
                onClick={(event) => {
                  const rect = event.currentTarget.getBoundingClientRect();
                  onMenu(info.id, { left: rect.left, top: rect.bottom });
                }}
              >
                {t("format.openMenu")}
              </Button>
            )}
          </>
        ) : (
          nameArea && <ObjectText info={info} patch={patch} mixed={mixed} />
        )}
        {onReset && <Button onClick={() => onReset(ids)}>{t("format.resetStyle")}</Button>}
      </Stack>
    </Box>
  );
}

function ObjectText({
  info,
  patch,
  mixed,
}: {
  info: ItemInfo | null;
  patch: (patch: NativeAppearancePatch) => void;
  mixed: Set<string>;
}) {
  const { t } = useTranslation("archimate");
  const appearance = info?.appearance ?? {};
  const color = appearance.color;
  return (
    <>
      <Typography variant="subtitle2">{t("format.text")}</Typography>
      <TextField
        select
        size="small"
        label={t("format.font")}
        value={appearance.font ?? ""}
        onChange={(event) =>
          patch({ font: (event.target.value as NativeAppearancePatch["font"]) || null })
        }
      >
        <MenuItem value="">{t(mixed.has("font") ? "format.mixed" : "format.default")}</MenuItem>
        {["Arial", "Georgia", "Verdana", "Courier New"].map((font) => (
          <MenuItem key={font} value={font}>
            {font}
          </MenuItem>
        ))}
      </TextField>
      <FontSize key={`${info?.id}:${appearance.size}`} value={appearance.size} onCommit={size => patch({ size })} />
      <Colour
        label={t("format.textColor")}
        value={color ? { r: color[0], g: color[1], b: color[2] } : null}
        onChange={(value) => patch({ color: value ? [value.r, value.g, value.b] : null })}
      />
      <Choices
        label={t("format.horizontalAlign")}
        value={mixed.has("horizontal") ? null : appearance.horizontal ?? "center"}
        choices={["left", "center", "right"] as const}
        onChange={(horizontal) => patch({ horizontal })}
      />
      <Choices
        label={t("format.verticalAlign")}
        value={mixed.has("vertical") ? null : appearance.vertical ?? "top"}
        choices={["top", "middle", "bottom"] as const}
        onChange={(vertical) => patch({ vertical })}
      />
    </>
  );
}

function FontSize({ value, onCommit }: { value?: number; onCommit: (size: number | null) => void }) {
  const { t } = useTranslation("archimate");
  const [draft, setDraft] = useState(value?.toString() ?? "");
  const [edited, setEdited] = useState(false);
  return <TextField size="small" type="number" label={t("format.size")} value={draft} slotProps={{ htmlInput: { min: 8, max: 48, step: 1 } }}
    onChange={event => { setDraft(event.target.value); setEdited(true); }} onBlur={() => {
      if (!edited) return;
      setEdited(false);
      const size = Number(draft);
      if (!draft) onCommit(null);
      else if (Number.isInteger(size) && size >= 8 && size <= 48) onCommit(size);
      else setDraft(value?.toString() ?? "");
    }} onKeyDown={event => { if (event.key === "Enter") event.currentTarget.querySelector("input")?.blur(); }} />;
}

function selectionAppearance(info: ItemInfo | null, items: ItemInfo[]) {
  const mixed = new Set<string>();
  if (info) return { info: resolvedInfo(info), mixed };
  if (!items.length) return { info, mixed };
  items = items.map(resolvedInfo);
  const first = items[0];
  const appearance = { ...first.appearance };
  for (const key of ["font", "size", "color", "horizontal", "vertical", "orientation"] as const) {
    if (items.some(item => JSON.stringify(item.appearance?.[key]) !== JSON.stringify(first.appearance?.[key]))) {
      mixed.add(key);
      delete appearance[key];
    }
  }
  const lineMixed = items.some(item => JSON.stringify(item.lineColor) !== JSON.stringify(first.lineColor));
  return { info: { ...first, appearance, lineColor: lineMixed ? null : first.lineColor, name: items.every(item => !!item.name) ? first.name : "" }, mixed };
}

function resolvedInfo(info: ItemInfo): ItemInfo {
  const defaults = nativeFormatDefaults(info.type, info.defaultColor);
  return { ...info, appearance: { ...defaults.appearance, ...info.appearance }, lineColor: info.lineColor ?? defaults.lineColor, fillColor: info.fillColor ?? defaults.fillColor };
}
