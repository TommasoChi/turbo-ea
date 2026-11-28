import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import FormControlLabel from "@mui/material/FormControlLabel";
import LinearProgress from "@mui/material/LinearProgress";
import Link from "@mui/material/Link";
import Switch from "@mui/material/Switch";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, isAbortError } from "@/api/client";
import LinkifiedText from "@/components/LinkifiedText";
import { useAbortableEffect, useLatestRequest } from "@/hooks/useLatestRequest";
import type { OrganizationVisibilityConeReview } from "@/types";

const endpoint = "/settings/organization-visibility-cones";
const pageSize = 25;
const reviewListeners = new Set<(enabled?: boolean, refreshReview?: boolean) => void>();
let switchWritePending = false;
let switchStateUncertain = false;

export default function OrganizationVisibilityConesControl() {
  const { t } = useTranslation(["admin", "common"]);
  const [offset, setOffset] = useState(0);
  const [confirmEnable, setConfirmEnable] = useState(false);
  const [saving, setSaving] = useState(false);
  const [switchPending, setSwitchPending] = useState(switchWritePending);
  const [mutationError, setMutationError] = useState<string | null>(null);
  const [enabled, setEnabled] = useState<boolean>();
  const [data, setData] = useState<OrganizationVisibilityConeReview>();
  const [dataOffset, setDataOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const confirmationRevision = useRef(0);
  const refetch = useCallback(() => setRefreshKey((value) => value + 1), []);
  const { run } = useLatestRequest();
  useAbortableEffect(
    async ({ signal, isCurrent }) => {
      const revision = confirmationRevision.current;
      const current = () => isCurrent() && revision === confirmationRevision.current;
      setLoading(true);
      setError(null);
      try {
        const review = await api.get<OrganizationVisibilityConeReview>(
          `${endpoint}?offset=${offset}&limit=${pageSize}`,
          { signal },
        );
        if (!current()) return;
        setData(review);
        setDataOffset(offset);
        setEnabled(review.enabled);
        if (switchStateUncertain) {
          switchStateUncertain = false;
          switchWritePending = false;
          reviewListeners.forEach((refresh) => refresh(review.enabled, false));
        }
      } catch (err) {
        if (current() && !isAbortError(err)) {
          setError(err instanceof Error ? err : new Error(String(err)));
        }
      } finally {
        if (current()) setLoading(false);
      }
    },
    [offset, refreshKey],
  );
  useEffect(() => {
    const refresh = (confirmedEnabled?: boolean, refreshReview = true) => {
      setSwitchPending(switchWritePending);
      if (switchStateUncertain) setEnabled(undefined);
      else if (confirmedEnabled !== undefined) setEnabled(confirmedEnabled);
      if (!refreshReview) return;
      confirmationRevision.current += 1;
      refetch();
    };
    reviewListeners.add(refresh);
    refresh(undefined, false);
    return () => {
      reviewListeners.delete(refresh);
    };
  }, [refetch]);
  useEffect(() => {
    if (data && dataOffset === offset && offset > 0 && offset >= data.total) {
      setOffset(Math.max(0, Math.ceil(data.total / pageSize) - 1) * pageSize);
    }
  }, [data, dataOffset, offset]);

  const mutate = (path: string, body: object) => {
    const switchWrite = path === endpoint;
    if (switchWrite) {
      if (switchWritePending) return;
      switchWritePending = true;
      reviewListeners.forEach((refresh) => refresh(undefined, false));
    }
    void run(async ({ isCurrent }) => {
      setSaving(true);
      setMutationError(null);
      try {
        const result = await api.patch<{ enabled?: boolean }>(path, body);
        reviewListeners.forEach((refresh) => refresh(result.enabled));
        if (!isCurrent()) return;
        setConfirmEnable(false);
      } catch (err) {
        if (switchWrite) {
          switchStateUncertain = true;
          reviewListeners.forEach((refresh) => refresh());
        }
        if (isCurrent()) {
          setMutationError(err instanceof Error ? err.message : t("common:errors.generic"));
        }
      } finally {
        if (switchWrite) {
          if (!switchStateUncertain) switchWritePending = false;
          reviewListeners.forEach((refresh) => refresh(undefined, false));
        }
        if (isCurrent()) setSaving(false);
      }
    });
  };
  const busy = loading || saving;

  return (
    <Card variant="outlined" sx={{ mb: 2 }}>
      <CardContent>
        <FormControlLabel
          control={
            enabled === undefined ? (
              <Typography
                component="span"
                role="status"
                aria-label={t("common:status.pending")}
                sx={{ mx: 1 }}
              >
                —
              </Typography>
            ) : (
              <Switch
                checked={enabled ?? false}
                disabled={busy || switchPending || enabled === undefined || !!error}
                onChange={(_, enabled) =>
                  enabled ? setConfirmEnable(true) : mutate(endpoint, { enabled: false })
                }
              />
            )
          }
          label={t("metamodel.visibilityCones.enable")}
        />
        <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
          {t("metamodel.visibilityCones.help")}
        </Typography>
        {busy && <LinearProgress aria-label={t("common:labels.loading")} />}
        {(error || mutationError) && (
          <Alert
            severity="error"
            sx={{ my: 1 }}
            action={
              error ? (
                <Button color="inherit" onClick={refetch}>
                  {t("common:actions.retry")}
                </Button>
              ) : undefined
            }
          >
            {mutationError || error?.message}
          </Alert>
        )}
        {data && (
          <>
            <Typography variant="subtitle2" sx={{ mt: 1 }}>
              {t("metamodel.visibilityCones.roots")}
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
              {t("metamodel.visibilityCones.rootsHelp")}
            </Typography>
            {!loading &&
              !error &&
              dataOffset === offset &&
              (data.roots.length === 0 ? (
                <Typography variant="body2">{t("metamodel.visibilityCones.noRoots")}</Typography>
              ) : (
                data.roots.map((root) => (
                  <Box key={root.id} sx={{ display: "flex", alignItems: "center", gap: 1, mb: 1 }}>
                    <Box sx={{ flex: 1, minWidth: 0 }}>
                      <LinkifiedText text={root.name} />
                      <Typography variant="body2" sx={{ overflowWrap: "anywhere" }}>
                        <Link href={`/cards/${root.id}`}>{root.id}</Link>
                      </Typography>
                    </Box>
                    <Button
                      disabled={busy}
                      aria-label={t("metamodel.visibilityCones.confirmRootLabel", {
                        name: `${root.name} (${root.id})`,
                      })}
                      onClick={() =>
                        mutate(`/cards/${root.id}`, { confirm_organization_root: true })
                      }
                    >
                      {t("metamodel.visibilityCones.confirmRoot")}
                    </Button>
                  </Box>
                ))
              ))}
            {(offset > 0 || data.total > pageSize) && (
              <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                <Button
                  disabled={busy || offset === 0}
                  onClick={() => setOffset(offset - pageSize)}
                >
                  {t("metamodel.visibilityCones.previous")}
                </Button>
                <Typography variant="body2">
                  {t("metamodel.visibilityCones.page", {
                    page: offset / pageSize + 1,
                    pages: Math.ceil(data.total / pageSize),
                  })}
                </Typography>
                <Button
                  disabled={busy || offset + pageSize >= data.total}
                  onClick={() => setOffset(offset + pageSize)}
                >
                  {t("metamodel.visibilityCones.next")}
                </Button>
              </Box>
            )}
          </>
        )}
      </CardContent>
      <Dialog
        open={confirmEnable}
        onClose={() => !saving && setConfirmEnable(false)}
        disableRestoreFocus
      >
        <DialogTitle>{t("metamodel.visibilityCones.enable")}</DialogTitle>
        <DialogContent>
          <Typography>{t("metamodel.visibilityCones.reviewConfirmation")}</Typography>
          {mutationError && (
            <Alert severity="error" sx={{ mt: 1 }}>
              {mutationError}
            </Alert>
          )}
        </DialogContent>
        <DialogActions>
          <Button disabled={saving} onClick={() => setConfirmEnable(false)}>
            {t("common:actions.cancel")}
          </Button>
          <Button
            disabled={busy || switchPending}
            variant="contained"
            onClick={() => mutate(endpoint, { enabled: true, reviewed: true })}
          >
            {t("metamodel.visibilityCones.enable")}
          </Button>
        </DialogActions>
      </Dialog>
    </Card>
  );
}
