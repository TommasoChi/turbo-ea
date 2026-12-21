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
import type { useArchimateVersion } from "@/hooks/useArchimateVersion";
import {
  ArchimateVersionSelect,
} from "@/features/archimate/ArchimateVersionSelect";
import DrawioElementPicker from "@/features/archimate/drawio4/ArchimateElementPicker";
import ArchimateElementPicker from "./ArchimateElementPicker";

export default function ArchimateShapeField({
  form,
  disabled = false,
  versionState,
}: {
  form: ReturnType<typeof useArchimateShapeForm>;
  disabled?: boolean;
  versionState?: ReturnType<typeof useArchimateVersion>;
}) {
  const { t } = useTranslation("admin");
  if (!form.drawVisible) return null;
  return (
    <Box ref={form.field} sx={{ my: 2 }}>
      {versionState && form.visible && (
        <ArchimateVersionSelect
          value={versionState.version}
          mode="admin"
          busy={disabled}
          onChange={(next) => versionState.requestVersion(next, false, disabled, () => {})}
        />
      )}
      {!form.visible && <Typography variant="body2" sx={{ mb: 2 }}>{t("archimate:version.label")} 4.0</Typography>}
      {form.visible && versionState?.confirmation}
      {!form.visible || versionState?.version === "4.0" ? (
        <DrawioElementPicker
          value={form.drawValue}
          onChange={form.drawChange}
          size="medium"
          disabled={disabled}
          label={t("metamodel.archimate.element")}
          placeholder={form.subtype ? t("metamodel.archimate.sameAsType") : undefined}
          helperText={t(
            form.subtype
              ? "metamodel.archimate.subtypeElementHelp"
              : "metamodel.archimate.elementHelp",
          )}
        />
      ) : (
        <NativeShapeFields form={form} disabled={disabled} />
      )}
    </Box>
  );
}

function NativeShapeFields({
  form,
  disabled,
}: {
  form: ReturnType<typeof useArchimateShapeForm>;
  disabled: boolean;
}) {
  const { t } = useTranslation(["admin", "common"]);
  return (
    <>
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
    </>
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
