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
import CardPicker, { type CardOption } from "@/components/CardPicker";
import LinkifiedText from "@/components/LinkifiedText";
import type { CardSearchSource } from "@/hooks/useCardSearch";
import { useAbortableEffect, useLatestRequest } from "@/hooks/useLatestRequest";
import type { OrganizationVisibilityConeReview } from "@/types";

const endpoint = "/settings/organization-visibility-cones";
const pageSize = 25;
const reviewListeners = new Set<(enabled?: boolean, refreshReview?: boolean) => void>();
let writePending = false;
let switchStateUncertain = false;
let rootStateUncertain = false;

const searchRoots: CardSearchSource = async (params) => {
  const limit = Number(params.get("page_size"));
  const query = new URLSearchParams({
    offset: String((Number(params.get("page")) - 1) * limit),
    limit: String(limit),
    include_confirmed: "true",
  });
  const search = params.get("search");
  if (search) query.set("search", search);
  const response = await api.get<OrganizationVisibilityConeReview>(`${endpoint}?${query}`);
  return {
    items: response.roots.map((root) => ({
      id: root.id,
      name: `${root.name} (${root.id})`,
      type: "Organization",
    })),
    total: response.total,
  };
};

export default function OrganizationVisibilityConesControl() {
  const { t } = useTranslation(["admin", "common"]);
  const [offset, setOffset] = useState(0);
  const [confirmEnable, setConfirmEnable] = useState(false);
  const [saving, setSaving] = useState(false);
  const [syncPending, setSyncPending] = useState(writePending);
  const [rootAction, setRootAction] = useState<{
    root: OrganizationVisibilityConeReview["roots"][number];
    change: boolean;
  } | null>(null);
  const [replacement, setReplacement] = useState<CardOption | null>(null);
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
          `${endpoint}?offset=${offset}&limit=${pageSize}&include_confirmed=true`,
          { signal },
        );
        if (!current()) return;
        setData(review);
        setDataOffset(offset);
        setEnabled(review.enabled);
        if (switchStateUncertain || rootStateUncertain) {
          switchStateUncertain = false;
          rootStateUncertain = false;
          writePending = false;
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
      setSyncPending(writePending);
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
  useEffect(() => {
    if (
      rootAction &&
      !loading &&
      !error &&
      !syncPending &&
      dataOffset === offset &&
      !data?.roots.some((root) => root.id === rootAction.root.id && root.confirmed)
    ) {
      setRootAction(null);
    }
  }, [data, dataOffset, offset, rootAction, loading, error, syncPending]);

  const mutate = (path: string, body: object) => {
    const switchWrite = path === endpoint;
    if (writePending) return;
    writePending = true;
    reviewListeners.forEach((refresh) => refresh(undefined, false));
    void run(async ({ isCurrent }) => {
      setSaving(true);
      setMutationError(null);
      try {
        let savedEnabled: boolean | undefined;
        if (switchWrite) {
          savedEnabled = (await api.patch<{ enabled: boolean }>(path, body)).enabled;
        } else {
          await api.patch<void>(path, body);
          rootStateUncertain = true;
        }
        reviewListeners.forEach((refresh) => refresh(savedEnabled));
        if (!isCurrent()) return;
        setConfirmEnable(false);
        setRootAction(null);
      } catch (err) {
        if (switchWrite) {
          switchStateUncertain = true;
        } else rootStateUncertain = true;
        reviewListeners.forEach((refresh) => refresh());
        if (isCurrent()) {
          const status = typeof err === "object" && err !== null && "status" in err
            ? err.status
            : undefined;
          if (!switchWrite && (status === 400 || status === 404)) setReplacement(null);
          setMutationError(err instanceof Error ? err.message : t("common:errors.generic"));
        }
      } finally {
        if (!switchStateUncertain && !rootStateUncertain) writePending = false;
        reviewListeners.forEach((refresh) => refresh(undefined, false));
        if (isCurrent()) setSaving(false);
      }
    });
  };
  const busy = loading || saving;
  const actionsDisabled = busy || syncPending || !!error;

  const openRootAction = (
    root: OrganizationVisibilityConeReview["roots"][number],
    change: boolean,
  ) => {
    setMutationError(null);
    setReplacement(null);
    setRootAction({ root, change });
  };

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
                disabled={actionsDisabled || enabled === undefined}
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
                      <Typography variant="body2" color="text.secondary">
                        {root.confirmed
                          ? t("metamodel.visibilityCones.confirmedRoot")
                          : t("metamodel.visibilityCones.unconfirmedRoot")}
                      </Typography>
                    </Box>
                    {root.confirmed ? (
                      <>
                        <Button
                          disabled={actionsDisabled}
                          aria-label={t("metamodel.visibilityCones.revokeRootLabel", {
                            name: `${root.name} (${root.id})`,
                          })}
                          onClick={() => openRootAction(root, false)}
                        >
                          {t("metamodel.visibilityCones.revokeRoot")}
                        </Button>
                        <Button
                          disabled={actionsDisabled}
                          aria-label={t("metamodel.visibilityCones.changeRootLabel", {
                            name: `${root.name} (${root.id})`,
                          })}
                          onClick={() => openRootAction(root, true)}
                        >
                          {t("metamodel.visibilityCones.changeRoot")}
                        </Button>
                      </>
                    ) : (
                      <Button
                        disabled={actionsDisabled}
                        aria-label={t("metamodel.visibilityCones.confirmRootLabel", {
                          name: `${root.name} (${root.id})`,
                        })}
                        onClick={() => mutate(`${endpoint}/roots/${root.id}`, { confirmed: true })}
                      >
                        {t("metamodel.visibilityCones.confirmRoot")}
                      </Button>
                    )}
                  </Box>
                ))
              ))}
            {(offset > 0 || data.total > pageSize) && (
              <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                <Button
                  disabled={busy || syncPending || offset === 0}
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
                  disabled={busy || syncPending || offset + pageSize >= data.total}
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
            disabled={busy || syncPending}
            variant="contained"
            onClick={() => mutate(endpoint, { enabled: true, reviewed: true })}
          >
            {t("metamodel.visibilityCones.enable")}
          </Button>
        </DialogActions>
      </Dialog>
      <Dialog
        open={rootAction !== null}
        onClose={() => !saving && setRootAction(null)}
        disableRestoreFocus
        fullWidth
        maxWidth="sm"
      >
        <DialogTitle>
          {rootAction?.change
            ? t("metamodel.visibilityCones.changeRoot")
            : t("metamodel.visibilityCones.revokeRoot")}
        </DialogTitle>
        <DialogContent>
          {rootAction && (
            <Typography sx={{ mb: 2 }}>
              <LinkifiedText
                text={rootAction.change
                  ? t("metamodel.visibilityCones.changeRootConfirmation", {
                      name: `${rootAction.root.name} (${rootAction.root.id})`,
                    })
                  : t("metamodel.visibilityCones.revokeRootConfirmation", {
                      name: `${rootAction.root.name} (${rootAction.root.id})`,
                    })}
              />
            </Typography>
          )}
          {rootAction?.change && (
            <CardPicker
              types="Organization"
              searchSource={searchRoots}
              excludeIds={[rootAction.root.id]}
              enabled={!saving && !syncPending}
              pageSize={pageSize}
              value={replacement}
              onChange={setReplacement}
              label={t("metamodel.visibilityCones.replacementRoot")}
              disabled={actionsDisabled}
              fullWidth
            />
          )}
          {mutationError && (
            <Alert severity="error" sx={{ mt: 1 }}>
              {mutationError}
            </Alert>
          )}
        </DialogContent>
        <DialogActions>
          <Button disabled={saving} onClick={() => setRootAction(null)}>
            {t("common:actions.cancel")}
          </Button>
          <Button
            disabled={actionsDisabled || (!!rootAction?.change && !replacement)}
            variant="contained"
            onClick={() => {
              if (!rootAction) return;
              mutate(`${endpoint}/roots/${rootAction.root.id}`, {
                confirmed: false,
                ...(rootAction.change && replacement ? { replacement_root_id: replacement.id } : {}),
              });
            }}
          >
            {rootAction?.change
              ? t("metamodel.visibilityCones.changeRoot")
              : t("metamodel.visibilityCones.revokeRoot")}
          </Button>
        </DialogActions>
      </Dialog>
    </Card>
  );
}
