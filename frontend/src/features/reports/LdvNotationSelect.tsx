import { useTranslation } from "react-i18next";
import Box from "@mui/material/Box";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import Typography from "@mui/material/Typography";
import type { LdvNotation } from "@/types";

interface Props {
  value: LdvNotation;
  nativeEnabled?: boolean;
  onChange: (next: LdvNotation) => void;
}

/** The notations the view can be drawn in, in button order. */
const NOTATIONS: readonly { value: LdvNotation; labelKey: string }[] = [
  { value: "standard", labelKey: "dependency.viewStandard" },
  { value: "archimate-3.2", labelKey: "dependency.viewArchimate32" },
  { value: "archimate-4.0", labelKey: "dependency.viewArchimate40" },
];

// Stryker disable all: static spacing and type styles, presentation only; jsdom has no layout
const SX = {
  root: { py: 0.5 },
  label: { mb: 0.75 },
  button: { py: 0.5 },
  hint: { display: "block", lineHeight: 1.35, mt: 0.5 },
} as const;
// Stryker restore all

export default function LdvNotationSelect({ value, onChange, nativeEnabled = true }: Props) {
  const { t } = useTranslation(["reports"]);

  return (
    <Box sx={SX.root}>
      <Typography variant="body2" sx={SX.label}>
        {t("dependency.notation")}
      </Typography>
      <ToggleButtonGroup
        size="small"
        exclusive
        fullWidth
        value={!nativeEnabled && value === "archimate-3.2" ? "standard" : value}
        onChange={(_e, next: LdvNotation | null) => {
          // `exclusive` hands back null when the active button is re-clicked;
          // the view is always drawn in some notation, so keep the current one.
          if (next) onChange(next);
        }}
        aria-label={t("dependency.notation")}
      >
        {NOTATIONS.filter((n) => nativeEnabled || n.value !== "archimate-3.2").map((n) => (
          <ToggleButton key={n.value} value={n.value} sx={{ ...SX.button, textTransform: "none" }}>
            {t(n.labelKey)}
          </ToggleButton>
        ))}
      </ToggleButtonGroup>
      <Typography variant="caption" color="text.secondary" sx={SX.hint}>
        {t("dependency.notationHint")}
      </Typography>
    </Box>
  );
}
