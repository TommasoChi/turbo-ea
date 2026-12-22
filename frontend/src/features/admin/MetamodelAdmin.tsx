import { focusMapping } from "./metamodel/mappingDrafts";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import { resolveLdvShape } from "@/features/archimate/mapping/resolveLdvShape";
import {
  type ArchimateLayer,
  ELEMENT_INFO,
  isElementType,
} from "@/features/archimate/taxonomy/elements";
import { useArchimateLdvScopes } from "@/hooks/useArchimateLdvScopes";
import { useEnterpriseObjectRegistry } from "@/hooks/useEnterpriseObjectRegistry";
import PalettePresetDialog, { type PalettePreset } from "./metamodel/PalettePresetDialog";
import { useState, useEffect, useCallback, useMemo, useRef } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import Card from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import Tabs from "@mui/material/Tabs";
import Tab from "@mui/material/Tab";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogTitle from "@mui/material/DialogTitle";
import DialogContent from "@mui/material/DialogContent";
import DialogActions from "@mui/material/DialogActions";
import TextField from "@mui/material/TextField";
import FormControlLabel from "@mui/material/FormControlLabel";
import Switch from "@mui/material/Switch";
import Chip from "@mui/material/Chip";
import IconButton from "@mui/material/IconButton";
import Tooltip from "@mui/material/Tooltip";
import Alert from "@mui/material/Alert";
import MaterialSymbol from "@/components/MaterialSymbol";
import ColorPicker from "@/components/ColorPicker";
import IconPicker from "@/components/IconPicker";
import KeyInput, { isValidKey } from "@/components/KeyInput";
import CalculationsAdmin from "@/features/admin/CalculationsAdmin";
import PrinciplesAdmin from "@/features/admin/PrinciplesAdmin";
import RegulationsAdmin from "@/features/admin/RegulationsAdmin";
import ResourceTypesAdmin from "@/features/admin/ResourceTypesAdmin";
import TagsAdmin from "@/features/admin/TagsAdmin";
import { useMetamodel } from "@/hooks/useMetamodel";
import { api } from "@/api/client";
import { archimateDefaultConflict, invalidateArchimateShapeData } from "@/api/enterpriseObjects";
import { useArchimateVersion } from "@/hooks/useArchimateVersion";
import { versionError } from "@/features/archimate/versionError";
import { useArchimateShapeForm } from "@/hooks/useArchimateShapeForm";
import { useLatestRequest } from "@/hooks/useLatestRequest";
import ArchimateShapeField from "./metamodel/ArchimateShapeField";
import type { CardType as FSType, RelationType as RType, SavedType } from "@/types";
import { TypeDetailDrawer, MetamodelGraph } from "./metamodel";
import RelationsTabContent from "./metamodel/RelationsTabContent";
import ArchitectureStudioTab from "./metamodel/ArchitectureStudioTab";
import LifecyclePhaseHelpPanel from "./metamodel/LifecyclePhaseHelpPanel";
import CategoryCombobox from "./metamodel/CategoryCombobox";
import ManageCategoriesDialog from "./metamodel/ManageCategoriesDialog";
import ManageCostItemsDialog from "./metamodel/ManageCostItemsDialog";
import ManageLicenseTypesDialog from "./metamodel/ManageLicenseTypesDialog";
import { categoryErrorMessage } from "./metamodel/categoryErrors";
import { useCardTypeCategories } from "@/hooks/useCardTypeCategories";
import { categoryDisplayName, defaultNewTypeCategory } from "@/lib/cardTypeOrder";
import { successorRelationKeys } from "@/lib/successorRelation";
import { useTheme } from "@mui/material/styles";
import { brand, RAG_COLORS } from "@/theme/tokens";

/* ================================================================== */
/*  Main Component                                                     */
/* ================================================================== */

type NewTypeDraft = {
  key: string;
  label: string;
  icon: string;
  color: string;
  /** A category registry key, or `null` for uncategorized. */
  category: string | null;
  has_hierarchy: boolean;
  has_successors: boolean;
  description: string;
};

function emptyNewType(category: string | null): NewTypeDraft {
  return {
    key: "",
    label: "",
    icon: "category",
    color: brand.primary,
    category,
    has_hierarchy: false,
    has_successors: false,
    description: "",
  };
}

export default function MetamodelAdmin() {
  const theme = useTheme();
  const { t, i18n } = useTranslation(["admin", "common"]);
  const { invalidateCache } = useMetamodel();
  const { categories } = useCardTypeCategories();
  // A new type starts in "Application & Data" — the default before the
  // registry existed — or, when an instance has none, the first layer.
  const defaultCategory = defaultNewTypeCategory(categories);

  const [searchParams] = useSearchParams();
  const [tab, setTab] = useState(() => searchParams.get("tab") === "architectureStudio" ? 2 : 0);
  const [types, setTypes] = useState<FSType[]>([]);
  const [relationTypes, setRelationTypes] = useState<RType[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [showHidden, setShowHidden] = useState(false);

  /* --- Drawer state --- */
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [selectedTypeKey, setSelectedTypeKey] = useState<string | null>(null);

  /* --- Create type dialog --- */
  const [createTypeOpen, setCreateTypeOpen] = useState(false);
  const [createTypeError, setCreateTypeError] = useState<string | null>(null);
  const [manageCategoriesOpen, setManageCategoriesOpen] = useState(false);
  const [manageCostItemsOpen, setManageCostItemsOpen] = useState(false);
  const [manageLicenseTypesOpen, setManageLicenseTypesOpen] = useState(false);
  const [newType, setNewType] = useState<NewTypeDraft>(() => emptyNewType(null));
  const createVersion = useArchimateVersion("3.2");
  const shape = useArchimateShapeForm("", null, createTypeOpen);
  const [palettePreset, setPalettePreset] = useState<PalettePreset | null>(null);
  const [paletteMenu, setPaletteMenu] = useState<HTMLElement | null>(null);
  const paletteScopes = useArchimateLdvScopes(shape.visible);
  const paletteRegistry = useEnterpriseObjectRegistry(shape.visible);
  const layerByTypeKey = useMemo(() => {
    const layers = new Map<string, ArchimateLayer>();
    for (const type of types) {
      const resolved = resolveLdvShape(type.key, null, paletteScopes.scopes);
      if (isElementType(resolved.element_type))
        layers.set(type.key, ELEMENT_INFO[resolved.element_type].layer);
    }
    return layers;
  }, [types, paletteScopes.scopes]);
  const identity = shape.identity;
  const identityRef = useRef({ key: identity });
  if (identityRef.current.key !== identity) identityRef.current = { key: identity };
  const [creating, setCreating] = useState(false);
  const creatingRef = useRef(false);
  const requests = useLatestRequest();
  useEffect(() => {
    if (identityRef.current.key !== identity) return;
    setCreateTypeOpen(false);
    setPalettePreset(null);
    setPaletteMenu(null);
    setDrawerOpen(false);
    setNewType(emptyNewType(null));
    setTypes([]);
    setRelationTypes([]);
    setCreating(false);
    creatingRef.current = false;
  }, [identity]);

  /* ---- Data fetching ---- */
  const fetchData = useCallback(() => requests.run(async ({ signal, isCurrent }) => {
    if (!identity) return;
    const markLoading = (value: boolean) => { if (isCurrent()) setLoading(value); };
    markLoading(true);
    if (isCurrent()) setLoadError(false);
    try {
      const [t, r] = await Promise.all([
        api.get<FSType[]>("/metamodel/types?include_hidden=true", { signal }),
        api.get<RType[]>("/metamodel/relation-types?include_hidden=true", { signal }),
      ]);
      if (isCurrent()) { setTypes(t); setRelationTypes(r); }
    } catch (error) {
      if (isCurrent()) setLoadError(true);
      throw error;
    } finally {
      markLoading(false);
    }
  }), [identity, requests]);

  useEffect(() => {
    void fetchData().catch(() => undefined);
  }, [fetchData]);

  const refresh = useCallback(() => {
    setActionError(null);
    Promise.all([invalidateCache(), fetchData()]).catch(() => setActionError(t("common:errors.generic")));
  }, [invalidateCache, fetchData, t]);

  // Use the confirmed type for the next edit, even before the list refresh.
  // Never roll back a later save that has already reached this editor.
  const applied = useRef(new Map<string, number>());
  const session = identityRef.current;
  const refreshType = useCallback((saved?: SavedType) => {
    if (identityRef.current !== session) return;
    if (saved?.type && saved.sequence > (applied.current.get(saved.type.key) ?? 0)) {
      const { type, sequence } = saved;
      applied.current.set(type.key, sequence);
      setTypes((current) => current.map((item) => item.key === type.key ? type : item));
    }
    refresh();
  }, [session, refresh]);

  /* ---- Derived ---- */
  const displayTypes = showHidden
    ? types
    : types.filter((ct) => !ct.is_hidden);

  /* ---- Handlers ---- */
  const openCreateType = () => {
    createVersion.requestVersion("3.2", false, false, shape.reset);
    setNewType(emptyNewType(defaultCategory));
    setCreateTypeError(null);
    setCreateTypeOpen(true);
  };

  const handleCreateType = async () => {
    if (creatingRef.current || !shape.canEdit || shape.blocked) return;
    const savedIdentity = identityRef.current;
    creatingRef.current = true;
    setCreating(true);
    const finish = () => {
      if (identityRef.current !== savedIdentity) return;
      creatingRef.current = false;
      setCreating(false);
    };
    const failed = (err: unknown) => {
      if (identityRef.current !== savedIdentity) return;
      focusMapping(
        err,
        shape.field,
        (next) => createVersion.requestVersion(next, false, false, () => {}),
        !!shape.choice && !!archimateDefaultConflict(err),
      );
      if (shape.choice && archimateDefaultConflict(err)) {
        shape.conflict();
        return;
      }
      setCreateTypeError(versionError(err, t) ?? categoryErrorMessage(err, t));
    };
    try {
      await api.post("/metamodel/types", {
        ...newType,
        ...shape.drawFields,
        fields_schema: [],
        built_in: false,
        ...(shape.choice ? { archimate_shape_choice: shape.choice } : {}),
      });
    } catch (err) {
      failed(err);
      return;
    } finally {
      finish();
    }
    if (identityRef.current !== savedIdentity) return;
    invalidateArchimateShapeData();
    shape.reset();
    refresh();
    setCreateTypeOpen(false);
    setNewType(emptyNewType(defaultCategory));
  };

  // Still needed by the card-types tab's per-type relation count: each type's
  // ONE lineage relation is managed by its "Supports Lineage" toggle, not
  // counted as an ordinary relation.
  const successorRelKeys = useMemo(() => successorRelationKeys(relationTypes), [relationTypes]);

  const handleNodeClick = (typeKey: string) => {
    setSelectedTypeKey(typeKey);
    setDrawerOpen(true);
  };

  /* ================================================================ */
  /*  Render                                                           */
  /* ================================================================ */

  return (
    <Box>
      <Typography variant="h5" fontWeight={600} sx={{ mb: 2 }}>
        {t("metamodel.title")}
      </Typography>

      <Tabs
        value={tab}
        onChange={(_, v) => setTab(v)}
        variant="scrollable"
        scrollButtons="auto"
        sx={{ mb: 3 }}
      >
        <Tab label={t("metamodel.tabs.cardTypes")} />
        <Tab label={t("metamodel.tabs.relationTypes")} />
        <Tab label={t("metamodel.tabs.architectureStudio")} />
        <Tab label={t("metamodel.tabs.calculations")} />
        <Tab label={t("metamodel.tabs.tags")} />
        {/* The tab order is the display order: nothing deep-links by index. */}
        <Tab label={t("metamodel.tabs.lifecycle")} />
        <Tab label={t("metamodel.tabs.graph")} />
        <Tab label={t("metamodel.tabs.principles")} />
        <Tab label={t("metamodel.tabs.regulations")} />
        <Tab label={t("metamodel.tabs.resources")} />
      </Tabs>
      {actionError && (
        <Alert severity="error" onClose={() => setActionError(null)} sx={{ mb: 2 }}>
          {actionError}
        </Alert>
      )}

      {/* ============================================================ */}
      {/*  TAB 0 -- Card Types                                   */}
      {/* ============================================================ */}
      {tab === 0 && (
        <Box>
          <Box
            sx={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              mb: 2,
            }}
          >
            <FormControlLabel
              control={
                <Switch
                  checked={showHidden}
                  onChange={(e) => setShowHidden(e.target.checked)}
                />
              }
              label={t("metamodel.showHiddenTypes")}
            />
            <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
              {shape.visible && (
                <>
                  <Button
                    variant="outlined"
                    onClick={(event) => setPaletteMenu(event.currentTarget)}
                    startIcon={<MaterialSymbol icon="more_horiz" size={18} />}
                  >
                    {t("metamodel.archimate.more")}
                  </Button>
                  <Menu
                    anchorEl={paletteMenu}
                    open={!!paletteMenu}
                    onClose={() => setPaletteMenu(null)}
                  >
                    <MenuItem
                      onClick={() => {
                        setPaletteMenu(null);
                        setPalettePreset("archimate");
                      }}
                    >
                      {t("metamodel.archimate.applyColours")}
                    </MenuItem>
                    <MenuItem
                      onClick={() => {
                        setPaletteMenu(null);
                        setPalettePreset("default");
                      }}
                    >
                      {t("metamodel.archimate.restoreColours")}
                    </MenuItem>
                  </Menu>
                </>
              )}
              <Button
                variant="outlined"
                startIcon={<MaterialSymbol icon="layers" size={18} />}
                onClick={() => setManageCategoriesOpen(true)}
              >
                {t("metamodel.categories.manage")}
              </Button>
              <Button
                variant="outlined"
                startIcon={<MaterialSymbol icon="payments" size={18} />}
                onClick={() => setManageCostItemsOpen(true)}
              >
                {t("metamodel.costItems.manage")}
              </Button>
              <Button
                variant="outlined"
                startIcon={<MaterialSymbol icon="badge" size={18} />}
                onClick={() => setManageLicenseTypesOpen(true)}
              >
                {t("metamodel.licenseTypes.manage")}
              </Button>
              <Button
                variant="contained"
                startIcon={<MaterialSymbol icon="add" size={18} />}
                onClick={openCreateType}
              >
                {t("metamodel.newType")}
              </Button>
            </Box>
          </Box>

          <Box
            sx={{
              display: "grid",
              gridTemplateColumns: "repeat(2, 1fr)",
              gap: 2,
            }}
          >
            {displayTypes.map((ct) => {
              const fieldCount = ct.fields_schema.reduce(
                (sum, s) => sum + s.fields.length,
                0,
              );
              const subtypeCount = (ct.subtypes || []).length;
              const relCount = relationTypes.filter(
                (r) =>
                  !successorRelKeys.has(r.key) &&
                  (r.source_type_key === ct.key ||
                  r.target_type_key === ct.key),
              ).length;

              return (
                <Card
                  key={ct.key}
                  sx={{
                    cursor: "pointer",
                    transition: "box-shadow 0.2s, transform 0.15s",
                    "&:hover": { boxShadow: 6, transform: "translateY(-2px)" },
                    opacity: ct.is_hidden ? 0.55 : 1,
                  }}
                  onClick={() => {
                    setSelectedTypeKey(ct.key);
                    setDrawerOpen(true);
                  }}
                >
                  <CardContent>
                    <Box
                      sx={{
                        display: "flex",
                        alignItems: "center",
                        gap: 1.5,
                        mb: 1,
                      }}
                    >
                      <Box
                        sx={{
                          width: 40,
                          height: 40,
                          borderRadius: "50%",
                          bgcolor: ct.color,
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                          flexShrink: 0,
                        }}
                      >
                        <MaterialSymbol
                          icon={ct.icon}
                          size={22}
                          color={theme.palette.common.white}
                        />
                      </Box>
                      <Box sx={{ minWidth: 0, flex: 1 }}>
                        <Typography fontWeight={600} noWrap>
                          {ct.label}
                        </Typography>
                        <Typography
                          variant="caption"
                          color="text.secondary"
                          noWrap
                        >
                          {categoryDisplayName(ct.category, categories, i18n.language) ??
                            t("metamodel.uncategorized")}
                        </Typography>
                      </Box>
                      <Tooltip title={ct.is_hidden ? t("common:actions.restore") : t("metamodel.hidden")}>
                        <IconButton
                          size="small"
                          onClick={(e) => {
                            e.stopPropagation();
                            api
                              .patch(`/metamodel/types/${ct.key}`, { is_hidden: !ct.is_hidden })
                              .then(refresh)
                              .catch(() => setActionError(t("metamodel.typeDrawer.failedToUpdateVisibility")));
                          }}
                        >
                          <MaterialSymbol
                            icon={ct.is_hidden ? "visibility_off" : "visibility"}
                            size={18}
                            color={ct.is_hidden ? RAG_COLORS.amber : theme.palette.action.disabled}
                          />
                        </IconButton>
                      </Tooltip>
                    </Box>

                    <Box
                      sx={{
                        display: "flex",
                        gap: 0.5,
                        flexWrap: "wrap",
                        mb: 1,
                      }}
                    >
                      {ct.has_hierarchy && (
                        <Chip
                          size="small"
                          label={t("metamodel.hierarchy")}
                          variant="outlined"
                          sx={{ height: 22, fontSize: 11 }}
                        />
                      )}
                      {ct.has_successors && (
                        <Chip
                          size="small"
                          label={t("metamodel.successors")}
                          variant="outlined"
                          sx={{ height: 22, fontSize: 11 }}
                        />
                      )}
                      {ct.built_in && (
                        <Chip
                          size="small"
                          label={t("metamodel.builtIn")}
                          color="info"
                          sx={{ height: 22, fontSize: 11 }}
                        />
                      )}
                      {ct.is_hidden && (
                        <Chip
                          size="small"
                          label={t("metamodel.hidden")}
                          sx={{ height: 22, fontSize: 11 }}
                        />
                      )}
                    </Box>

                    <Box sx={{ display: "flex", gap: 2 }}>
                      <Typography variant="caption" color="text.secondary">
                        {t("metamodel.fields", { count: fieldCount })}
                      </Typography>
                      <Typography variant="caption" color="text.secondary">
                        {t("metamodel.subtypes", { count: subtypeCount })}
                      </Typography>
                      <Typography variant="caption" color="text.secondary">
                        {t("metamodel.relations", { count: relCount })}
                      </Typography>
                    </Box>
                  </CardContent>
                </Card>
              );
            })}
          </Box>

          {displayTypes.length === 0 && !loading && (
            <Typography
              variant="body2"
              color="text.secondary"
              sx={{ mt: 2, textAlign: "center" }}
            >
              {t("metamodel.noCardTypes")}
            </Typography>
          )}
        </Box>
      )}

      {/* ============================================================ */}
      {/*  TAB 1 -- Relation Types                                     */}
      {/* ============================================================ */}
      {tab === 1 && (
        <Box>
          <RelationsTabContent
            types={types}
            relationTypes={relationTypes}
            onRefresh={refresh}
            loading={loading}
          />
        </Box>
      )}

      {/* ============================================================ */}
      {/*  TAB 2 -- Architecture Studio                                */}
      {/* ============================================================ */}
      {tab === 2 && <ArchitectureStudioTab types={types} />}

      {/* ============================================================ */}
      {/*  TAB 3 -- Calculations                                       */}
      {/* ============================================================ */}
      {tab === 3 && <CalculationsAdmin />}

      {/* ============================================================ */}
      {/*  TAB 4 -- Tags                                               */}
      {/* ============================================================ */}
      {tab === 4 && <TagsAdmin />}

      {/* ============================================================ */}
      {/*  TAB 5 -- Lifecycle phase help                               */}
      {/* ============================================================ */}
      {tab === 5 && <LifecyclePhaseHelpPanel />}

      {/* ============================================================ */}
      {/*  TAB 6 -- Metamodel Graph                                    */}
      {/* ============================================================ */}
      {tab === 6 && (
        <MetamodelGraph
          types={types}
          relationTypes={relationTypes}
          onNodeClick={handleNodeClick}
        />
      )}

      {/* ============================================================ */}
      {/*  TAB 7 -- EA Principles                                      */}
      {/* ============================================================ */}
      {tab === 7 && <PrinciplesAdmin />}

      {/* ============================================================ */}
      {/*  TAB 8 -- Compliance Regulations                             */}
      {/* ============================================================ */}
      {tab === 8 && <RegulationsAdmin />}

      {/* ============================================================ */}
      {/*  TAB 9 -- Resource Types (link types & file categories)      */}
      {/* ============================================================ */}
      {tab === 9 && <ResourceTypesAdmin />}

      {/* ============================================================ */}
      {/*  Type Detail Dialog                                          */}
      {/* ============================================================ */}
      <TypeDetailDrawer
        open={drawerOpen}
        typeKey={selectedTypeKey}
        types={types}
        relationTypes={relationTypes}
        onClose={() => setDrawerOpen(false)}
        onRefresh={refreshType}
        onDeleted={() => {
          setDrawerOpen(false);
          setSelectedTypeKey(null);
          refresh();
        }}
      />

      <ManageCategoriesDialog
        open={manageCategoriesOpen}
        onClose={() => setManageCategoriesOpen(false)}
        types={types}
      />
      <ManageCostItemsDialog
        open={manageCostItemsOpen}
        onClose={() => setManageCostItemsOpen(false)}
      />
      <ManageLicenseTypesDialog
        open={manageLicenseTypesOpen}
        onClose={() => setManageLicenseTypesOpen(false)}
      />

      {/* ============================================================ */}
      {/*  Create Type Dialog                                          */}
      {/* ============================================================ */}
      {shape.visible && (
        <PalettePresetDialog
          key={identity}
          preset={palettePreset}
          types={types}
          layerByTypeKey={layerByTypeKey}
          skipped={types.length - layerByTypeKey.size}
          loading={loading}
          nativeLoading={paletteScopes.loading || paletteRegistry.loading}
          error={loadError}
          nativeError={paletteScopes.error || paletteRegistry.error}
          onRetry={() => { invalidateArchimateShapeData(); void fetchData().catch(() => undefined); }}
          onClose={() => setPalettePreset(null)}
          onApplied={async () => {
            invalidateArchimateShapeData();
            await Promise.all([invalidateCache(), fetchData()]);
          }}
        />
      )}
      <Dialog
        open={createTypeOpen}
        onClose={() => { if (!creatingRef.current) setCreateTypeOpen(false); }}
        maxWidth="sm"
        fullWidth
      >
        <DialogTitle>{t("metamodel.createCardType")}</DialogTitle>
        <DialogContent>
          <KeyInput
            fullWidth
            label={t("metamodel.keyLabel")}
            value={newType.key}
            onChange={(v) => setNewType({ ...newType, key: v })}
            sx={{ mt: 1, mb: 2 }}
            size="small"
            required={!!newType.label.trim()}
          />
          <TextField
            fullWidth
            label={t("common:labels.name")}
            value={newType.label}
            onChange={(e) => setNewType({ ...newType, label: e.target.value })}
            sx={{ mb: 2 }}
            error={!newType.label.trim()}
          />
          <TextField
            fullWidth
            label={t("common:labels.description")}
            value={newType.description}
            onChange={(e) =>
              setNewType({ ...newType, description: e.target.value })
            }
            sx={{ mb: 2 }}
          />
          <Box sx={{ mb: 2 }}>
            <Typography variant="caption" color="text.secondary" sx={{ mb: 0.5, display: "block" }}>
              {t("metamodel.iconLabel")}
            </Typography>
            <IconPicker
              value={newType.icon}
              onChange={(v) => setNewType({ ...newType, icon: v })}
              color={newType.color}
            />
          </Box>
          <Box sx={{ mb: 2 }}>
            <ColorPicker
              value={newType.color}
              onChange={(c) => setNewType({ ...newType, color: c })}
              label={t("tags.color")}
            />
          </Box>
          <Box sx={{ mb: 2 }}>
            <ArchimateShapeField versionState={createVersion} form={shape} disabled={creating} />
            <CategoryCombobox
              label={t("metamodel.category")}
              value={newType.category}
              onChange={(key) => setNewType({ ...newType, category: key })}
              helperText={t("metamodel.categories.helper")}
            />
          </Box>
          {createTypeError && (
            <Alert severity="error" sx={{ mb: 2 }}>
              {createTypeError}
            </Alert>
          )}
          <FormControlLabel
            control={
              <Switch
                checked={newType.has_hierarchy}
                onChange={(e) =>
                  setNewType({ ...newType, has_hierarchy: e.target.checked })
                }
              />
            }
            label={t("metamodel.supportsHierarchy")}
          />
          <FormControlLabel
            control={
              <Switch
                checked={newType.has_successors}
                onChange={(e) =>
                  setNewType({ ...newType, has_successors: e.target.checked })
                }
              />
            }
            label={t("metamodel.supportsSuccessors")}
          />
        </DialogContent>
        <DialogActions>
          <Button disabled={creating} onClick={() => setCreateTypeOpen(false)}>{t("common:actions.cancel")}</Button>
          <Button
            variant="contained"
            onClick={handleCreateType}
            disabled={creating || !shape.canEdit || shape.blocked || !newType.key || !newType.label || !isValidKey(newType.key)}
          >
            {t("common:actions.create")}
          </Button>
        </DialogActions>
      </Dialog>

    </Box>
  );
}
