import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { useTranslation } from "react-i18next";
import Alert from "@mui/material/Alert";
import Autocomplete from "@mui/material/Autocomplete";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import MaterialSymbol from "@/components/MaterialSymbol";
import { api } from "@/api/client";
import { createDiagram } from "@/api/diagrams";
import type { DiagramCreateBody, ViewpointTab } from "@/api/diagrams";
import { ARCHIMATE_FORMAT } from "@/features/archimate/exchange/exchangeModel";
import { useOptionalAuthUser } from "@/hooks/AuthContext";
import { useDiagramAccess } from "./useDiagramAccess";
import { useMetamodel } from "@/hooks/useMetamodel";
import { useTypeLabel } from "@/hooks/useResolveLabel";
import type { Card, DiagramNotation } from "@/types";
import { ArchimateVersionSelect } from "@/features/archimate/ArchimateVersionSelect";
import { versionError } from "@/features/archimate/versionError";
import ArchimateViewpointPicker from "./ArchimateViewpointPicker";

interface Props {
  open: boolean;
  onClose: () => void;
  /** Card IDs to pre-link the new diagram to (e.g., a selected initiative). */
  initialCardIds?: string[];
  /** Default `true` — navigate to `/diagrams/{id}/edit` after creation. */
  navigateOnCreate?: boolean;
  /** Called with the new diagram ID after successful creation. */
  onCreated?: (diagramId: string) => void;
  /** Restricts the ArchiMate branch's viewpoint picker to one layer's
   *  viewpoints (set by a layer-scoped Diagrams page) -- `null`/omitted is
   *  the unscoped "every viewpoint" picker. */
  archimateTab?: ViewpointTab | null;
}

export default function CreateDiagramDialog({
  open,
  onClose,
  initialCardIds,
  navigateOnCreate = true,
  onCreated,
  archimateTab = null,
}: Props) {
  const { t } = useTranslation(["diagrams", "common"]);
  const navigate = useNavigate();
  const { types: metamodelTypes } = useMetamodel();
  const typeLabel = useTypeLabel();
  const user = useOptionalAuthUser();
  const identityKey = JSON.stringify([user?.id, user?.permissions]);
  const { canCreateDrawio, canCreateArchimate, canCreate, canChoose, defaultKind } = useDiagramAccess(user?.permissions);

  const submittingRef = useRef(false);

  const [allCards, setAllCards] = useState<Card[]>([]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [cardIds, setCardIds] = useState<string[]>(initialCardIds ?? []);
  const [submitting, setSubmitting] = useState(false);
  const [notation, setNotation] = useState<DiagramNotation>("standard");
  const [choice, setKind] = useState<"drawio" | "archimate">("drawio");
  const kind = canChoose ? choice : defaultKind;
  const [archimateError, setArchimateError] = useState<string | null>(null);
  const generation = useRef({ open, kind, archimateTab, identityKey, canCreateArchimate });
  useEffect(() => {
    generation.current = { open, kind, archimateTab, identityKey, canCreateArchimate };
    if (!canCreateArchimate) setKind("drawio");
    submittingRef.current = false;
    setSubmitting(false);
    return () => {
      generation.current = { ...generation.current };
    };
  }, [open, kind, archimateTab, identityKey, canCreateArchimate]);

  // Reset form whenever the dialog (re)opens, seeded with `initialCardIds`.
  useEffect(() => {
    if (open) {
      setName("");
      setDescription("");
      setCardIds(initialCardIds ?? []);
      setNotation("standard");
      setKind("drawio");
      setArchimateError(null);
    }
  }, [open, initialCardIds]);

  // Lazy-load cards the first time the dialog opens.
  useEffect(() => {
    if (!open || kind !== "drawio" || allCards.length > 0) return;
    let cancelled = false;
    api
      .get<{ items: Card[] }>("/cards?page_size=500")
      .then((res) => {
        if (!cancelled) setAllCards(res.items);
      })
      .catch(() => {
        // Linking is optional — silent fall-through is acceptable.
      });
    return () => {
      cancelled = true;
    };
  }, [open, kind, allCards.length]);

  const typeMap = useMemo(
    () => Object.fromEntries(metamodelTypes.map((mt) => [mt.key, mt])),
    [metamodelTypes],
  );

  const close = () => {
    generation.current = { ...generation.current };
    submittingRef.current = false;
    setSubmitting(false);
    onClose();
  };

  const submit = (body: DiagramCreateBody, suggestedCardTypes: string[] = []) => {
    submittingRef.current = true;
    const request = generation.current;
    setSubmitting(true);
    const native = body.kind === "archimate";
    const state = suggestedCardTypes.length ? { suggestedCardTypes } : undefined;
    return createDiagram(body)
      .then((created) => {
        if (request !== generation.current) return;
        onCreated?.(created.id);
        onClose();
        if (!navigateOnCreate) return;
        if (native) navigate(`/admin/architectureStudio/${created.id}`, { state });
        else navigate(`/diagrams/${created.id}/edit`);
      })
      .catch((error: unknown) => {
        if (request !== generation.current) return;
        if (!native) throw error;
        setArchimateError(versionError(error, t) ?? (error instanceof Error ? error.message : t("common:errors.generic")));
      })
      .finally(() => {
        if (request !== generation.current) return;
        submittingRef.current = false;
        setSubmitting(false);
      });
  };

  const handleCreate = () => {
    if (!canCreateDrawio || !open || kind !== "drawio" || !name.trim() || submittingRef.current) return;
    return submit({
      name: name.trim(),
      description: description.trim() || undefined,
      data: { notation },
      card_ids: cardIds.length > 0 ? cardIds : undefined,
    });
  };

  const handleArchimateSelect = (
    viewpointKey: string,
    startingXml: string | null,
    suggestedCardIds: string[],
    viewpointName: string,
    linkedCardIds: string[],
  ) => {
    if (!open || kind !== "archimate" || !canCreateArchimate || submittingRef.current) return;
    if (startingXml === null) {
      setArchimateError(t("archimatePicker.exampleLoadFailed"));
      return;
    }
    setArchimateError(null);
    return submit({
      name: name.trim() || viewpointName,
      description: description.trim() || undefined,
      kind: "archimate",
      archimate_version: "3.2",
      viewpoint_key: viewpointKey,
      data: { format: ARCHIMATE_FORMAT, xml: startingXml },
      card_ids: linkedCardIds.length > 0 ? linkedCardIds : undefined,
    }, suggestedCardIds);
  };

  if (!canCreate) return null;

  return (
    <Dialog open={open} onClose={close} maxWidth={kind === "archimate" ? "md" : "xs"} fullWidth>
      <DialogTitle>{t("gallery.newDiagram")}</DialogTitle>
      <DialogContent>
        <TextField
          fullWidth
          label={t("common:labels.name")}
          value={name}
          onChange={(e) => setName(e.target.value)}
          sx={{ mt: 1, mb: 2 }}
          autoFocus
          onKeyDown={(e) => {
            if (e.key === "Enter" && name.trim() && kind === "drawio") handleCreate();
          }}
        />
        {canChoose && (
          <ToggleButtonGroup
            exclusive
            size="small"
            color="primary"
            value={kind}
            onChange={(_, v) => {
              if (v) {
                generation.current = { ...generation.current };
                submittingRef.current = false;
                setSubmitting(false);
                setArchimateError(null);
                setKind(v);
              }
            }}
            sx={{ mb: 2 }}
          >
            <ToggleButton value="drawio">{t("gallery.diagramTypeDrawio")}</ToggleButton>
            <ToggleButton value="archimate">{t("gallery.diagramTypeArchimate")}</ToggleButton>
          </ToggleButtonGroup>
        )}

        {kind === "drawio" ? (
          <>
            <TextField
              fullWidth
              label={t("common:labels.description")}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              multiline
              rows={2}
              sx={{ mb: 2 }}
            />
            <TextField
              select
              fullWidth
              label={t("gallery.notation.label")}
              value={notation}
              onChange={(e) => setNotation(e.target.value as DiagramNotation)}
              helperText={t("gallery.notation.helperText")}
              sx={{ mb: 2 }}
            >
              <MenuItem value="standard">{t("gallery.notation.standard")}</MenuItem>
              <MenuItem value="archimate">{t("gallery.notation.archimate")}</MenuItem>
            </TextField>
            <Autocomplete
              multiple
              options={allCards}
              getOptionLabel={(opt) => opt.name}
              groupBy={(opt) => typeLabel(typeMap[opt.type]) || opt.type}
              value={allCards.filter((c) => cardIds.includes(c.id))}
              onChange={(_, newVal) => setCardIds(newVal.map((v) => v.id))}
              disableCloseOnSelect
              renderOption={(props, option, { selected }) => (
                <li {...props} key={option.id}>
                  <Checkbox size="small" checked={selected} sx={{ mr: 1 }} />
                  <MaterialSymbol
                    icon={typeMap[option.type]?.icon || "apps"}
                    size={18}
                    color={typeMap[option.type]?.color}
                  />
                  <Box component="span" sx={{ ml: 0.5 }}>
                    {option.name}
                  </Box>
                </li>
              )}
              renderInput={(params) => (
                <TextField
                  {...params}
                  label={t("gallery.linkedCards")}
                  helperText={t("gallery.linkedCardsHelperText")}
                />
              )}
            />
          </>
        ) : (
          <>
            {archimateError && (
              <Alert severity="error" sx={{ mb: 2 }}>
                {archimateError}
              </Alert>
            )}
            <ArchimateVersionSelect value="3.2" mode="create" busy={submitting} onChange={() => {}} />
            {open && canCreateArchimate && (
              <ArchimateViewpointPicker
                key={identityKey}
                tab={archimateTab}
                onSelect={handleArchimateSelect}
                disabled={submitting}
              />
            )}
          </>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={close}>{t("common:actions.cancel")}</Button>
        {kind === "drawio" && (
          <Button
            variant="contained"
            onClick={handleCreate}
            disabled={!name.trim() || submitting}
          >
            {t("common:actions.create")}
          </Button>
        )}
      </DialogActions>
    </Dialog>
  );
}
