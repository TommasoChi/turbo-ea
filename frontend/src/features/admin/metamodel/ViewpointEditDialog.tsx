import { useEffect, useState } from "react";
import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogTitle from "@mui/material/DialogTitle";
import DialogContent from "@mui/material/DialogContent";
import DialogActions from "@mui/material/DialogActions";
import TextField from "@mui/material/TextField";
import FormControl from "@mui/material/FormControl";
import FormControlLabel from "@mui/material/FormControlLabel";
import FormGroup from "@mui/material/FormGroup";
import InputLabel from "@mui/material/InputLabel";
import Select from "@mui/material/Select";
import MenuItem from "@mui/material/MenuItem";
import Checkbox from "@mui/material/Checkbox";
import Chip from "@mui/material/Chip";
import Alert from "@mui/material/Alert";
import IconPicker from "@/components/IconPicker";
import KeyInput, { isValidKey } from "@/components/KeyInput";
import MaterialSymbol from "@/components/MaterialSymbol";
import { ApiError, apiErrorMessage } from "@/api/client";
import {
  addViewpointObject,
  createViewpoint,
  deleteViewpointExample,
  removeViewpointObject,
  updateViewpoint,
  uploadViewpointExample,
} from "@/api/archimateViewpoints";
import { useAbortableEffect } from "@/hooks/useLatestRequest";
import { useArchimateVersion } from "@/hooks/useArchimateVersion";
import { versionError } from "@/features/archimate/versionError";
import { listEnterpriseObjects } from "@/api/enterpriseObjects";
import { LAYER_ORDER, type ArchimateLayer } from "@/features/archimate/taxonomy/elements";
import type { ValidationIssue } from "@/features/archimate/ValidationDialog";
import type { ArchimateViewpoint, ArchimateViewpointExample, EnterpriseObject } from "@/types";

// Same 7 selectable layers as "New Architecture Object" -- `LAYER_ORDER` minus
// its trailing "other" bucket, which is never a choice here either. `layer`
// on a Viewpoint is an admin-facing classification only (viewpoint_seed.py);
// it never restricts which objects the allowed-objects editor below offers.
const SELECTABLE_LAYERS: ArchimateLayer[] = LAYER_ORDER.filter((layer) => layer !== "other");

/** The 3 diagram-creation tabs (TAB_LAYERS, backend `api/v1/diagrams.py`) a viewpoint can be
 *  tagged under -- in table/checkbox order. Independent of `layer` above: an admin's own
 *  categorization, not re-derived from the allowed objects on every save. */
const DOMAIN_OPTIONS: { key: string; labelKey: string }[] = [
  { key: "business", labelKey: "metamodel.viewpoints.domainBusiness" },
  { key: "application", labelKey: "metamodel.viewpoints.domainApplication" },
  { key: "technology", labelKey: "metamodel.viewpoints.domainTechnology" },
];

export interface ViewpointEditDialogProps {
  open: boolean;
  canEdit?: boolean;
  /** null = create a new Viewpoint. A row = edit it in place. */
  viewpoint: ArchimateViewpoint | null;
  onClose: () => void;
  /** Called after every successful save/add/remove so the caller can refetch. */
  onSaved: () => void;
}

/**
 * Create/edit dialog for a Viewpoint Catalog row.
 *
 * The allowed-objects editor (add via `Select` + button, remove via a
 * deletable `Chip` each) mirrors `CardMappingRowEditor`'s add row and
 * `CardMultiPicker`'s removable `Chip` (`onDelete`, frontend/src/components/
 * CardMultiPicker.tsx:586), pointed at `addViewpointObject` /
 * `removeViewpointObject` instead. It only works once the Viewpoint actually
 * exists server-side, so in create mode it stays hidden until the first Save
 * creates the row -- the dialog then switches in place to edit mode (without
 * closing) so an admin can immediately start allowing objects.
 */
export default function ViewpointEditDialog({ open, viewpoint, onClose, onSaved, canEdit = true }: ViewpointEditDialogProps) {
  const { t } = useTranslation(["admin", "archimate", "common"]);

  const [key, setKey] = useState("");
  const [name, setName] = useState("");
  const [icon, setIcon] = useState("category");
  const [layer, setLayer] = useState<ArchimateLayer>(SELECTABLE_LAYERS[0]);
  const [domains, setDomains] = useState<string[]>([]);
  const [description, setDescription] = useState("");
  const [objects, setObjects] = useState<string[]>([]);
  // Set once a create-mode Save succeeds, so the rest of this opening behaves
  // like edit mode (the objects editor unlocks) without a remount.
  const [createdKey, setCreatedKey] = useState<string | null>(null);
  const [enterpriseObjects, setEnterpriseObjects] = useState<EnterpriseObject[]>([]);
  const [addKey, setAddKey] = useState("");
  const [examples, setExamples] = useState<ArchimateViewpointExample[]>([]);
  const [exampleName, setExampleName] = useState("");
  // The validator's issues for the last rejected upload, shown inline under the
  // upload row rather than as the dialog's generic error.
  const [exampleIssues, setExampleIssues] = useState<ValidationIssue[] | null>(null);
  const [uploading, setUploading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [objectsError, setObjectsError] = useState<string | null>(null);
  const [objectsRevision, setObjectsRevision] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const [savedFields, setSavedFields] = useState<string | null>(null);
  const activeKey = viewpoint?.key ?? createdKey;
  const isNew = !activeKey;

  useEffect(() => {
    if (!open) return;
    setSavedFields(null);
    setKey(viewpoint?.key ?? "");
    setName(viewpoint?.name ?? "");
    setIcon(viewpoint?.icon ?? "category");
    setLayer((viewpoint?.layer as ArchimateLayer) ?? SELECTABLE_LAYERS[0]);
    setDomains(viewpoint?.domains ?? []);
    setDescription(viewpoint?.description ?? "");
    setObjects(viewpoint?.objects ?? []);
    setExamples(viewpoint?.examples ?? []);
    setExampleName("");
    setExampleIssues(null);
    setCreatedKey(null);
    setAddKey("");
    setError(null);
  }, [open, viewpoint]);

  useAbortableEffect(async ({ isCurrent }) => {
    if (!open) return;
    setObjectsError(null);
    try {
      const rows = await listEnterpriseObjects(true);
      if (isCurrent()) setEnterpriseObjects(rows);
    } catch (failure) {
      if (isCurrent()) { setEnterpriseObjects([]); setObjectsError(versionError(failure, t) ?? t("metamodel.viewpoints.objectsLoadFailed")); }
    }
  }, [open, objectsRevision]);
  const navigation = useArchimateVersion("3.2");
  const fields = JSON.stringify([key, name, icon, description, layer, domains]);
  const dirty = hasDialogDraft(fields, savedFields, viewpoint, addKey, exampleName);
  const busy = saving || uploading;
  const readOnly = !canEdit || busy;
  const close = () => navigation.requestNavigation(onClose, dirty, busy);

  const handleSave = async () => {
    if (busy || !canEdit) return;
    setSaving(true);
    setError(null);
    try {
      if (activeKey) {
        await updateViewpoint(activeKey, { name, icon, description, layer, domains });
        onSaved();
        onClose();
      } else {
        const created = await createViewpoint({ key, name, icon, description, layer, domains });
        setCreatedKey(created.key);
        setSavedFields(fields);
        onSaved();
      }
    } catch (e) {
      setError(versionError(e, t) ?? apiErrorMessage(e, t("metamodel.viewpoints.saveFailed")));
    } finally {
      setSaving(false);
    }
  };

  const handleAddObject = async () => {
    if (!activeKey || !addKey || busy || !canEdit) return;
    setSaving(true);
    try {
      await addViewpointObject(activeKey, addKey);
      setObjects((prev) => [...prev, addKey]);
      setAddKey("");
      onSaved();
    } catch (e) {
      setError(versionError(e, t) ?? apiErrorMessage(e, t("metamodel.viewpoints.saveFailed")));
    } finally { setSaving(false); }
  };

  const handleRemoveObject = async (eoKey: string) => {
    if (!activeKey || busy || !canEdit) return;
    setSaving(true);
    try {
      await removeViewpointObject(activeKey, eoKey);
      setObjects((prev) => prev.filter((k) => k !== eoKey));
      onSaved();
    } catch (e) {
      setError(versionError(e, t) ?? apiErrorMessage(e, t("metamodel.viewpoints.saveFailed")));
    } finally { setSaving(false); }
  };

  const handleUploadExample = async (file: File) => {
    if (!activeKey || !exampleName.trim() || readOnly) return;
    setUploading(true);
    setExampleIssues(null);
    try {
      const created = await uploadViewpointExample(activeKey, exampleName.trim(), await file.text());
      setExamples((prev) => [...prev, created]);
      setExampleName("");
      onSaved();
    } catch (e) {
      const issues =
        e instanceof ApiError && e.status === 422
          ? (e.detail as { issues?: ValidationIssue[] } | null)?.issues
          : undefined;
      if (issues) setExampleIssues(issues);
      else setError(viewpointError(e, t));
    } finally {
      setUploading(false);
    }
  };

  const handleDeleteExample = async (exampleId: string) => {
    if (!activeKey || busy || !canEdit) return;
    setSaving(true);
    try {
      await deleteViewpointExample(activeKey, exampleId);
      setExamples((prev) => prev.filter((ex) => ex.id !== exampleId));
      onSaved();
    } catch (e) {
      setError(versionError(e, t) ?? apiErrorMessage(e, t("metamodel.viewpoints.saveFailed")));
    } finally { setSaving(false); }
  };

  const objectName = (eoKey: string): string =>
    enterpriseObjects.find((eo) => eo.key === eoKey)?.name ?? eoKey;
  const addableObjects = enterpriseObjects.filter((eo) => !objects.includes(eo.key));

  return (
    <>
    <Dialog open={open} onClose={close} maxWidth="sm" fullWidth>
      <DialogTitle>
        {viewpoint ? t("metamodel.viewpoints.editTitle") : t("metamodel.viewpoints.createTitle")}
      </DialogTitle>
      <DialogContent>
        {objectsError && <Alert severity="error" sx={{ mb: 2, mt: 1 }} action={<Button disabled={busy} onClick={() => setObjectsRevision((value) => value + 1)}>{t("common:actions.retry")}</Button>}>{objectsError}</Alert>}
        <Box component="fieldset" disabled={readOnly} sx={{ border: 0, m: 0, p: 0, minWidth: 0 }}>
        {error && (
          <Alert severity="error" sx={{ mb: 2, mt: 1 }} onClose={() => setError(null)}>
            {error}
          </Alert>
        )}

        {isNew ? (
          <KeyInput
            fullWidth
            label={t("metamodel.viewpoints.keyLabel")}
            value={key}
            onChange={setKey}
            sx={{ mt: 1, mb: 2 }}
            size="small"
            required={!!name.trim()}
          />
        ) : (
          <TextField
            fullWidth
            disabled
            label={t("metamodel.viewpoints.keyLabel")}
            value={activeKey}
            sx={{ mt: 1, mb: 2 }}
            size="small"
          />
        )}

        <TextField
          fullWidth
          label={t("common:labels.name")}
          value={name}
          onChange={(e) => setName(e.target.value)}
          sx={{ mb: 2 }}
          error={!name.trim()}
        />
        <TextField
          fullWidth
          multiline
          minRows={2}
          label={t("common:labels.description")}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          sx={{ mb: 2 }}
        />
        <Box sx={{ mb: 2 }}>
          <Typography variant="caption" color="text.secondary" sx={{ mb: 0.5, display: "block" }}>
            {t("metamodel.iconLabel")}
          </Typography>
          <IconPicker disabled={readOnly} value={icon} onChange={setIcon} />
        </Box>
        <FormControl fullWidth sx={{ mb: 2 }}>
          <InputLabel>{t("metamodel.layerLabel")}</InputLabel>
          <Select
            disabled={readOnly}
            value={layer}
            label={t("metamodel.layerLabel")}
            onChange={(e) => setLayer(e.target.value as ArchimateLayer)}
          >
            {SELECTABLE_LAYERS.map((l) => (
              <MenuItem key={l} value={l}>
                {t(`layers.${l}`, { ns: "archimate" })}
              </MenuItem>
            ))}
          </Select>
        </FormControl>

        <Typography variant="subtitle2" sx={{ mb: 1 }}>
          {t("metamodel.viewpoints.columnDomain")}
        </Typography>
        <FormGroup sx={{ mb: 2 }} row>
          {DOMAIN_OPTIONS.map((d) => (
            <FormControlLabel
              key={d.key}
              control={
                <Checkbox
                  disabled={readOnly}
                  checked={domains.includes(d.key)}
                  onChange={(e) =>
                    setDomains((prev) =>
                      e.target.checked ? [...prev, d.key] : prev.filter((x) => x !== d.key),
                    )
                  }
                />
              }
              label={t(d.labelKey)}
            />
          ))}
        </FormGroup>

        <Typography variant="subtitle2" sx={{ mb: 1 }}>
          {t("metamodel.viewpoints.allowedObjects")}
        </Typography>
        {isNew ? (
          <Typography variant="body2" color="text.secondary" sx={{ fontStyle: "italic", mb: 1 }}>
            {t("metamodel.viewpoints.allowedObjectsNeedsSave")}
          </Typography>
        ) : (
          <>
            <Box sx={{ display: "flex", flexWrap: "wrap", gap: 0.5, mb: 1 }}>
              {objects.length === 0 && (
                <Typography variant="body2" color="text.secondary" sx={{ fontStyle: "italic" }}>
                  {t("metamodel.viewpoints.noAllowedObjects")}
                </Typography>
              )}
              {objects.map((eoKey) => (
                <Chip
                  key={eoKey}
                  size="small"
                  label={objectName(eoKey)}
                  disabled={readOnly}
                  onDelete={() => handleRemoveObject(eoKey)}
                />
              ))}
            </Box>
            <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
              <FormControl size="small" sx={{ minWidth: 220 }}>
                <InputLabel id="viewpoint-add-object-label">
                  {t("metamodel.viewpoints.addObjectLabel")}
                </InputLabel>
                <Select
            disabled={readOnly}
                  labelId="viewpoint-add-object-label"
                  label={t("metamodel.viewpoints.addObjectLabel")}
                  value={addKey}
                  onChange={(e) => setAddKey(e.target.value)}
                >
                  {addableObjects.map((eo) => (
                    <MenuItem key={eo.key} value={eo.key}>
                      {eo.name}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
              <Button
                size="small"
                variant="outlined"
                startIcon={<MaterialSymbol icon="add" size={16} />}
                disabled={!addKey}
                onClick={handleAddObject}
              >
                {t("common:actions.add")}
              </Button>
            </Box>
          </>
        )}

        {!isNew && (
          <>
            <Typography variant="subtitle2" sx={{ mt: 3, mb: 1 }}>
              {t("metamodel.viewpoints.examples")}
            </Typography>
            <Box sx={{ display: "flex", flexWrap: "wrap", gap: 0.5, mb: 1 }}>
              {examples.length === 0 && (
                <Typography variant="body2" color="text.secondary" sx={{ fontStyle: "italic" }}>
                  {t("metamodel.viewpoints.noExamples")}
                </Typography>
              )}
              {examples.map((ex) => (
                <Chip
                  key={ex.id}
                  size="small"
                  label={ex.name}
                  disabled={readOnly}
                  onDelete={() => handleDeleteExample(ex.id)}
                />
              ))}
            </Box>
            <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
              <TextField
                size="small"
                label={t("metamodel.viewpoints.exampleNameLabel")}
                value={exampleName}
                onChange={(e) => setExampleName(e.target.value)}
                sx={{ minWidth: 220 }}
              />
              <Button
                size="small"
                variant="outlined"
                component="label"
                startIcon={<MaterialSymbol icon="upload_file" size={16} />}
                disabled={readOnly || !exampleName.trim()}
              >
                {t("metamodel.viewpoints.uploadExample")}
                <input
                  hidden
                  type="file"
                  accept=".archimate,.xml"
                  data-testid="viewpoint-example-file"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    e.target.value = "";
                    if (file) void handleUploadExample(file);
                  }}
                />
              </Button>
            </Box>
            <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 0.5 }}>
              {t("metamodel.viewpoints.exampleFormats")}
            </Typography>
            {exampleIssues && (
              <Alert severity="error" sx={{ mt: 1 }} onClose={() => setExampleIssues(null)}>
                {t("metamodel.viewpoints.exampleInvalid")}
                <Box component="ul" sx={{ m: 0, pl: 2 }}>
                  {exampleIssues.map((issue, i) => (
                    <li key={i}>{issue.message}</li>
                  ))}
                </Box>
              </Alert>
            )}
          </>
        )}
        </Box>
      </DialogContent>
      <DialogActions>
        <Button disabled={busy} onClick={close}>{t("common:actions.cancel")}</Button>
        <Button
          variant="contained"
          onClick={handleSave}
          disabled={saveDisabled(readOnly, name, isNew, key)}
        >
          {t("common:actions.save")}
        </Button>
      </DialogActions>
    </Dialog>
    {navigation.confirmation}
    </>
  );
}

function hasDialogDraft(fields: string, savedFields: string | null, viewpoint: ArchimateViewpoint | null, addKey: string, exampleName: string) {
  const initial = JSON.stringify([viewpoint?.key ?? "", viewpoint?.name ?? "", viewpoint?.icon ?? "category", viewpoint?.description ?? "", viewpoint?.layer ?? SELECTABLE_LAYERS[0], viewpoint?.domains ?? []]);
  return fields !== (savedFields ?? initial) || !!addKey || !!exampleName;
}

function saveDisabled(readOnly: boolean, name: string, isNew: boolean, key: string) {
  return readOnly || !name.trim() || (isNew && (!key || !isValidKey(key)));
}
function viewpointError(failure: unknown, t: TFunction) {
  return versionError(failure, t) ?? apiErrorMessage(failure, t("admin:metamodel.viewpoints.saveFailed"));
}
