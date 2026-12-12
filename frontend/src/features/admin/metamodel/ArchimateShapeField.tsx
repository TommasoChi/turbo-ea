import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Link from "@mui/material/Link";
import Typography from "@mui/material/Typography";
import { useTranslation } from "react-i18next";
import { Link as RouterLink } from "react-router";
import ArchimateElementIcon from "@/components/ArchimateElementIcon";
import type { useArchimateShapeForm } from "@/hooks/useArchimateShapeForm";
import ArchimateElementPicker from "./ArchimateElementPicker";

export default function ArchimateShapeField({
  form,
  disabled = false,
}: {
  form: ReturnType<typeof useArchimateShapeForm>;
  disabled?: boolean;
}) {
  const { t } = useTranslation(["admin", "common"]);
  if (!form.visible) return null;
  return (
    <Box sx={{ my: 2 }}>
      {form.loading && <CircularProgress size={20} />}
      {form.error && (
        <Alert
          severity="error"
          action={<Button onClick={form.retry}>{t("common:actions.retry")}</Button>}
        >
          {t("metamodel.ldvDefaultLoadError")}
        </Alert>
      )}
      {form.stale && <Alert severity="warning">{t("metamodel.ldvDefaultStale")}</Alert>}
      <ArchimateElementPicker
        value={form.value}
        onChange={form.onChange}
        options={form.options}
        label={t("metamodel.archimateShape.label")}
        disabled={disabled || !form.ready}
        helperText={t(`metamodel.archimateShape.${form.status}`)}
      />
      {(form.status === "automatic" || form.status === "inherited") &&
        form.effectiveElement &&
        !form.choice && (
          <Button
            size="small"
            disabled={disabled || !form.ready}
            onClick={() => form.onChange(form.effectiveElement)}
          >
            {t("metamodel.archimateShape.useCurrent")}
          </Button>
        )}
      {form.status === "unavailable" && <UnavailableShape form={form} disabled={disabled} />}
      <Link
        component={RouterLink}
        to="/admin/metamodel?tab=architectureStudio"
        target="_blank"
        rel="noopener noreferrer"
        variant="caption"
      >
        {t("metamodel.archimateShape.manageMappings")}
      </Link>
    </Box>
  );
}

function UnavailableShape({
  form,
  disabled,
}: {
  form: ReturnType<typeof useArchimateShapeForm>;
  disabled: boolean;
}) {
  const { t } = useTranslation("admin");
  const effective = form.options.find((option) => option.key === form.effectiveElement);
  return (
    <Box sx={{ display: "flex", alignItems: "center", gap: 1, mt: 1 }}>
      {effective && <ArchimateElementIcon elementId={effective.key} color={effective.color} />}
      <Typography variant="caption">
        {t("metamodel.archimateShape.effective", {
          name: effective?.name ?? t("metamodel.archimateShape.unmapped"),
        })}
      </Typography>
      <Button size="small" disabled={disabled || !form.ready} onClick={() => form.onChange(null)}>
        {t("metamodel.archimateShape.clear")}
      </Button>
    </Box>
  );
}
