import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import CircularProgress from "@mui/material/CircularProgress";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import FormControlLabel from "@mui/material/FormControlLabel";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";
import { ApiError } from "@/api/client";
import { createArchimateDependencyDiagram } from "@/api/diagrams";
import LinkifiedText from "@/components/LinkifiedText";
import MaterialSymbol from "@/components/MaterialSymbol";
import { ArchimateVersionSelect } from "@/features/archimate/ArchimateVersionSelect";
import { elementLabel } from "@/features/archimate/engine/elementLabel";
import { isElementType } from "@/features/archimate/taxonomy/elements";
import { versionError } from "@/features/archimate/versionError";
import { useAuthContext } from "@/hooks/AuthContext";
import { useArchimateLdvScopes } from "@/hooks/useArchimateLdvScopes";
import { useRelationLabel } from "@/hooks/useResolveLabel";
import { authReadScope } from "@/lib/authReadScope";
import { randomUuid } from "@/lib/randomUuid";
import type {
  ArchimateLdvCreateBody,
  ArchimateLdvCreationViewpoint,
  ArchimateLdvScope,
} from "@/types";
import {
  type LdvArchimateChoices,
  type LdvArchimateSnapshot,
  reviewLdvArchimateSnapshot,
} from "./ldvArchimateSnapshot";

type Props = {
  snapshot: LdvArchimateSnapshot;
  viewpoints: ArchimateLdvCreationViewpoint[];
  defaultName: string;
  onClose: () => void;
  onRefresh: () => void | Promise<void>;
  onCreated: (id: string) => void;
  container?: HTMLElement | null;
};

const MAX_NAME_LENGTH = 200;
const MAX_CARDS = 1000;
const MAX_RELATIONS = 3000;

function creationError(error: unknown): "stale" | "unavailable" | "failed" | "invalid" {
  if (!(error instanceof ApiError)) return "failed";
  if (error.status === 409) return "stale";
  if (error.status === 422) return "invalid";
  return [403, 404].includes(error.status) ? "unavailable" : "failed";
}

function CreationError({
  error,
  onRefresh,
  busy,
  versionMessage,
}: {
  error: ReturnType<typeof creationError> | null;
  versionMessage?: string;
  onRefresh: () => void;
  busy: boolean;
}) {
  const { t } = useTranslation("reports");
  if (!error && !versionMessage) return null;
  return (
    <Alert
      severity="warning"
      action={
        error === "stale" || error === "unavailable" ? (
          <Button onClick={onRefresh} disabled={busy}>
            {t("dependency.nativeCreate.refresh")}
          </Button>
        ) : undefined
      }
    >
      {versionMessage ?? t(`dependency.nativeCreate.${error}`)}
    </Alert>
  );
}

export default function LdvArchimateCreateDialog(props: Props) {
  const { onClose } = props;
  const { t } = useTranslation(["reports", "common"]);
  const { user } = useAuthContext();
  const viewer = authReadScope(user);
  const initialViewer = useRef(viewer);
  const mapping = useArchimateLdvScopes();
  const [frozenScopes, setFrozenScopes] = useState<ArchimateLdvScope[] | null>(null);
  useEffect(() => {
    if (frozenScopes === null && !mapping.loading && !mapping.error)
      setFrozenScopes(structuredClone(mapping.scopes));
  }, [frozenScopes, mapping.loading, mapping.error, mapping.scopes]);
  useEffect(() => {
    if (initialViewer.current !== viewer) onClose();
  }, [viewer, onClose]);
  if (initialViewer.current !== viewer) return null;
  if (props.snapshot.cards.length > MAX_CARDS || props.snapshot.relations.length > MAX_RELATIONS) {
    return (
      <Dialog open fullWidth onClose={onClose} container={props.container} disableRestoreFocus>
        <DialogTitle>{t("dependency.nativeCreate.title")}</DialogTitle>
        <DialogContent>
          <Alert severity="warning">
            {t("dependency.nativeCreate.selectionTooLarge", {
              cards: props.snapshot.cards.length,
              relations: props.snapshot.relations.length,
              maxCards: MAX_CARDS,
              maxRelations: MAX_RELATIONS,
            })}
          </Alert>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose}>{t("common:actions.cancel")}</Button>
          <Button disabled>{t("dependency.nativeCreate.submit")}</Button>
        </DialogActions>
      </Dialog>
    );
  }
  if (frozenScopes !== null) return <LoadedReview {...props} scopes={frozenScopes} />;
  return (
    <Dialog open fullWidth onClose={props.onClose} container={props.container} disableRestoreFocus>
      <DialogTitle>{t("dependency.nativeCreate.title")}</DialogTitle>
      <DialogContent>
        {mapping.error ? (
          <Alert
            severity="warning"
            action={<Button onClick={mapping.retry}>{t("common:actions.retry")}</Button>}
          >
            {t("dependency.mappingError")}
          </Alert>
        ) : (
          <CircularProgress />
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={props.onClose}>{t("common:actions.cancel")}</Button>
      </DialogActions>
    </Dialog>
  );
}

function LoadedReview({
  snapshot,
  scopes: initialScopes,
  viewpoints,
  defaultName,
  onClose,
  onRefresh,
  onCreated,
  container,
}: Props & { scopes: ArchimateLdvScope[] }) {
  const { t } = useTranslation(["reports", "common"]);
  const navigate = useNavigate();
  const { user } = useAuthContext();
  const [scopes] = useState(() => structuredClone(initialScopes));
  const canManageMappings = user?.permissions?.["*"] || user?.permissions?.["admin.metamodel"];
  const relationLabel = useRelationLabel();
  const relationTypes = new Map(snapshot.relationTypes.map((rt) => [rt.key, rt]));
  const relationVerbs = new Map(
    snapshot.relations.map((relation) => [
      relation.id,
      relationLabel(relationTypes.get(relation.type)) || relation.label || "",
    ]),
  );
  const [name, setName] = useState(() => defaultName.slice(0, MAX_NAME_LENGTH));
  const [viewpointKey, setViewpointKey] = useState(viewpoints[0]?.key ?? "");
  const [choices, setChoices] = useState<LdvArchimateChoices>({});
  const [acknowledged, setAcknowledged] = useState<Set<string>>(new Set());
  const [pendingExclude, setPendingExclude] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ReturnType<typeof creationError> | null>(null);
  const [versionMessage, setVersionMessage] = useState<string>();
  const submission = useRef<ArchimateLdvCreateBody | null>(null);
  const inFlight = useRef(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const review = reviewLdvArchimateSnapshot(
    snapshot,
    scopes,
    viewpoints.find((v) => v.key === viewpointKey),
    choices,
    acknowledged,
  );
  const labels = new Map(snapshot.cards.map((card) => [card.id, card.name]));
  const incident = snapshot.relations.filter(
    (r) => r.source === pendingExclude || r.target === pendingExclude,
  );
  const blocked = error === "stale" || error === "unavailable";
  const reviewDisabled = busy || blocked;
  const nameTooLong = name.trim().length > MAX_NAME_LENGTH;
  const canSubmit =
    review.ready && !!name.trim() && !nameTooLong && !blocked && error !== "invalid";
  const refresh = async () => {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    try {
      await onRefresh();
    } catch {
      // Keep the stale review blocked so refresh can be retried.
    } finally {
      inFlight.current = false;
      if (mounted.current) setBusy(false);
    }
  };
  const edited = () => {
    submission.current = null;
    setError(null);
    setVersionMessage(undefined);
  };
  const changeChoice = (id: string, value: string) => {
    edited();
    setChoices((previous) => ({ ...previous, [id]: value }));
    setAcknowledged(new Set());
  };
  const submit = async () => {
    if (!canSubmit || inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError(null);
    setVersionMessage(undefined);
    submission.current ??= {
      archimate_version: "3.2",
      name: name.trim(),
      viewpoint_key: viewpointKey,
      submission_uuid: randomUuid(),
      host_context: snapshot.host_context,
      cards: review.cards.map(({ id, label, element_type, decision, bounds }) => ({
        id,
        label,
        element_type,
        decision,
        bounds,
      })),
      relations: review.relations,
    };
    let created: { id: string } | undefined;
    let error: unknown;
    try {
      created = await createArchimateDependencyDiagram(submission.current);
    } catch (failure) {
      error = failure;
    }
    inFlight.current = false;
    if (!mounted.current) return;
    setBusy(false);
    setVersionMessage(versionError(error, t));
    if (created) onCreated(created.id);
    else setError(creationError(error));
  };
  const shapeLabel = (key: string) => (isElementType(key) ? elementLabel(key) : key);
  return (
    <>
      <Dialog
        open
        fullWidth
        maxWidth="md"
        onClose={() => !busy && onClose()}
        container={container}
        disableRestoreFocus
        aria-labelledby="ldv-native-create-title"
      >
        <DialogTitle id="ldv-native-create-title">{t("dependency.nativeCreate.title")}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            <Typography color="text.secondary">{t("dependency.nativeCreate.hint")}</Typography>
            <CreationError
              error={error}
              versionMessage={versionMessage}
              onRefresh={refresh}
              busy={busy}
            />
            <TextField
              label={t("dependency.nativeCreate.name")}
              value={name}
              error={nameTooLong}
              helperText={t("dependency.nativeCreate.nameTooLong", { max: MAX_NAME_LENGTH })}
              disabled={reviewDisabled}
              onChange={(event) => {
                edited();
                setName(event.target.value);
              }}
              fullWidth
            />
            <ArchimateVersionSelect
              value="3.2"
              mode="create"
              busy={reviewDisabled}
              onChange={() => undefined}
            />
            <TextField
              select
              label={t("dependency.nativeCreate.viewpoint")}
              value={viewpointKey}
              disabled={reviewDisabled}
              fullWidth
              onChange={(event) => {
                edited();
                setViewpointKey(event.target.value);
                setChoices({});
                setAcknowledged(new Set());
              }}
            >
              {viewpoints.map((viewpoint) => (
                <MenuItem key={viewpoint.key} value={viewpoint.key}>
                  {viewpoint.name}
                </MenuItem>
              ))}
            </TextField>
            <Typography variant="subtitle2">
              {t("dependency.nativeCreate.counts", {
                cards: review.includedCardCount,
                relations: review.includedRelationCount,
              })}
            </Typography>
            {review.cards.map((card) => (
              <Box key={card.id}>
                <Typography>
                  <LinkifiedText text={card.label} />
                </Typography>
                <TextField
                  select
                  fullWidth
                  label={t("dependency.nativeCreate.shapeFor", { name: card.label })}
                  value={choices[card.id] ?? card.element_type ?? ""}
                  disabled={reviewDisabled}
                  onChange={(event) =>
                    event.target.value === "exclude"
                      ? setPendingExclude(card.id)
                      : changeChoice(card.id, event.target.value)
                  }
                >
                  <MenuItem value="" disabled>
                    {t("dependency.nativeCreate.chooseShape")}
                  </MenuItem>
                  {card.candidates.map((candidate) => (
                    <MenuItem key={candidate.mapping_id} value={candidate.element_type}>
                      {shapeLabel(candidate.element_type)}
                    </MenuItem>
                  ))}
                  <MenuItem value="exclude">{t("dependency.nativeCreate.excludeCard")}</MenuItem>
                </TextField>
                {card.reason && (
                  <Typography color="warning.main" variant="body2">
                    {t(`dependency.shapeReason.${card.reason}`)}
                  </Typography>
                )}
                {card.reason === "unmapped" && canManageMappings && (
                  <Button
                    onClick={() => {
                      onClose();
                      void navigate("/admin/metamodel?tab=architectureStudio");
                    }}
                  >
                    {t("dependency.nativeCreate.cardMapping")}
                  </Button>
                )}
              </Box>
            ))}
            {review.includedCardCount === 0 && (
              <Alert severity="warning">{t("dependency.nativeCreate.noCards")}</Alert>
            )}
            {review.relations
              .filter((relation) => relation.reason && relation.reason !== "excluded_endpoint")
              .map((relation) => (
                <FormControlLabel
                  key={relation.id}
                  control={
                    <Checkbox
                      checked={relation.acknowledged}
                      disabled={reviewDisabled}
                      onChange={(event) => {
                        edited();
                        setAcknowledged((previous) => {
                          const next = new Set(previous);
                          const key = `${relation.id}:${relation.reason}`;
                          if (event.target.checked) next.add(key);
                          else next.delete(key);
                          return next;
                        });
                      }}
                    />
                  }
                  label={`${t("dependency.nativeCreate.excludeRelation", {
                    source: labels.get(relation.source),
                    target: labels.get(relation.target),
                    reason: t(`dependency.edgeReason.${relation.reason}`),
                  })} · ${relationVerbs.get(relation.id)}`}
                />
              ))}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose} disabled={busy} variant="outlined">
            {t("common:actions.cancel")}
          </Button>
          <Button
            variant="contained"
            aria-label={t("dependency.nativeCreate.submit")}
            onClick={submit}
            disabled={busy || !canSubmit}
            startIcon={
              busy ? (
                <CircularProgress size={16} color="inherit" />
              ) : (
                <MaterialSymbol icon="open_in_new" size={18} />
              )
            }
          >
            {t("dependency.nativeCreate.submit")}
          </Button>
        </DialogActions>
      </Dialog>
      <Dialog
        open={pendingExclude !== null}
        onClose={() => setPendingExclude(null)}
        container={container}
        disableRestoreFocus
        aria-labelledby="ldv-exclude-card-title"
      >
        <DialogTitle id="ldv-exclude-card-title">
          {t("dependency.nativeCreate.excludeCard")}
        </DialogTitle>
        <DialogContent>
          <Typography>
            {t("dependency.nativeCreate.excludeCardHint", {
              name: pendingExclude ? labels.get(pendingExclude) : "",
            })}
          </Typography>
          {incident.map((relation) => (
            <Typography key={relation.id}>
              <LinkifiedText
                text={`${labels.get(relation.source)} → ${labels.get(relation.target)} · ${relationVerbs.get(relation.id)}`}
              />
            </Typography>
          ))}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setPendingExclude(null)}>{t("common:actions.cancel")}</Button>
          <Button
            onClick={() => {
              if (pendingExclude) changeChoice(pendingExclude, "exclude");
              setPendingExclude(null);
            }}
          >
            {t("dependency.nativeCreate.excludeCard")}
          </Button>
        </DialogActions>
      </Dialog>
    </>
  );
}
