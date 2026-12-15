import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import Typography from "@mui/material/Typography";
import { useId, type ReactElement } from "react";
import { useTranslation } from "react-i18next";
import MaterialSymbol from "@/components/MaterialSymbol";
import type { ArchimateVersion } from "@/types";

export function ArchimateVersionSelect({
  value,
  mode,
  busy,
  onChange,
}: {
  value: ArchimateVersion;
  mode: "admin" | "create";
  busy: boolean;
  onChange: (next: ArchimateVersion) => void;
}): ReactElement {
  const { t } = useTranslation("archimate");
  const labelId = useId();
  const reasonId = useId();
  return (
    <Box sx={{ mb: 2 }}>
      <Typography id={labelId} variant="body2" sx={{ mb: 1 }}>
        {t("version.label")}
      </Typography>
      <ToggleButtonGroup
        exclusive
        size="small"
        value={value}
        disabled={busy}
        aria-labelledby={labelId}
        onChange={(_, next: ArchimateVersion | null) => {
          if (!busy && next && (mode === "admin" || next === "3.2")) onChange(next);
        }}
      >
        <ToggleButton value="3.2">3.2</ToggleButton>
        <ToggleButton
          value="4.0"
          disabled={busy || mode === "create"}
          aria-describedby={mode === "create" ? reasonId : undefined}
        >
          4.0
        </ToggleButton>
      </ToggleButtonGroup>
      {mode === "create" && (
        <Typography id={reasonId} variant="caption" component="p" sx={{ mt: 1 }}>
          {t("version.createUnavailable")}
        </Typography>
      )}
    </Box>
  );
}

export function ArchimateCatalogPending({ onReturn }: { onReturn: () => void }): ReactElement {
  const { t } = useTranslation("archimate");
  return (
    <Box
      sx={{
        p: 3,
        border: 1,
        borderColor: "divider",
        borderRadius: 1,
        bgcolor: "action.hover",
        textAlign: "center",
      }}
    >
      <MaterialSymbol icon="folder_open" size={32} color="inherit" />
      <Typography variant="subtitle1" sx={{ mt: 1 }}>
        {t("version.previewTitle")}
      </Typography>
      <Typography variant="body2" color="text.secondary">
        {t("version.catalogPending")}
      </Typography>
      <Button size="small" variant="outlined" sx={{ mt: 2 }} onClick={onReturn}>
        {t("version.return32")}
      </Button>
    </Box>
  );
}
