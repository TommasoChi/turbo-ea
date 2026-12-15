import { useCallback, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import Box from "@mui/material/Box";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import MaterialSymbol from "@/components/MaterialSymbol";
import { ArchimateCatalogPending, ArchimateVersionSelect } from "@/features/archimate/ArchimateVersionSelect";
import { useArchimateVersion } from "@/hooks/useArchimateVersion";
import { invalidateArchimateShapeData } from "@/api/enterpriseObjects";
import type { CardType } from "@/types";
import CardMappingTabContent from "./CardMappingTabContent";
import ViewpointCatalogTabContent from "./ViewpointCatalogTabContent";

interface Props {
  /** Forwarded to `CardMappingTabContent`'s bridge-table editor -- fetched
   *  once by `MetamodelAdmin` and shared with every tab, no second fetch. */
  types: CardType[];
}

/**
 * The Architecture Studio tab: "Card Mapping" and "Viewpoint Catalog" as sub-tabs.
 * "Relations Mapping" (RelationsMappingTabContent) stays unmounted -- the
 * generated standard ArchiMate relation matrix is too restrictive to be
 * useful (most structural relation columns only ever resolve to
 * Grouping/And/OrJunction as a valid target); the component is kept in the
 * repo, just not routed to, in case the matrix source improves.
 *
 * Plain index state, no `?sub=` and no localStorage -- same posture as
 * `RelationsTabContent`'s own sub-tabs.
 */
export default function ArchitectureStudioTab({ types }: Props) {
  const { t } = useTranslation(["admin"]);
  const [sub, setSub] = useState(0);

  const profile = useArchimateVersion("3.2");
  const [editState, setEditState] = useState({ dirty: false, busy: false });
  const pendingTab = useRef<number | null>(null);
  const reportEditState = useCallback((state: { dirty: boolean; busy: boolean }) => setEditState(state), []);
  const changeVersion = (next: "3.2" | "4.0") => profile.requestVersion(next, editState.dirty, editState.busy, () => {
    pendingTab.current = null;
    setEditState({ dirty: false, busy: false });
    if (next === "3.2") {
      invalidateArchimateShapeData();
    }
  });
  const versionControl = <ArchimateVersionSelect value={profile.version} mode="admin" busy={editState.busy} onChange={changeVersion} />;
  return (
    <Box data-archimate-version-focus>
      <Tabs
        value={sub}
        onChange={(_, v: number) => {
          if (v === sub || editState.busy) return;
          pendingTab.current = v;
          profile.requestNavigation(() => {
            if (pendingTab.current !== null) setSub(pendingTab.current);
            pendingTab.current = null;
            setEditState({ dirty: false, busy: false });
          }, editState.dirty, editState.busy);
        }}
        variant="scrollable"
        scrollButtons="auto"
        sx={{ borderBottom: 1, borderColor: "divider", mb: 2 }}
      >
        <Tab
          disabled={editState.busy}
          label={t("metamodel.tabs.architectureStudioSub.cardMapping")}
          icon={<MaterialSymbol icon="table_chart" size={16} />}
          iconPosition="start"
          sx={{ minHeight: 40, textTransform: "none", fontSize: "0.875rem" }}
        />
        <Tab
          disabled={editState.busy}
          label={t("metamodel.tabs.architectureStudioSub.viewpointCatalog")}
          icon={<MaterialSymbol icon="visibility" size={16} />}
          iconPosition="start"
          sx={{ minHeight: 40, textTransform: "none", fontSize: "0.875rem" }}
        />
      </Tabs>
      {profile.version === "4.0" ? <>
        <Box sx={{ display: "flex", mb: 2 }}>{versionControl}</Box>
        <ArchimateCatalogPending onReturn={() => changeVersion("3.2")} />
      </> : sub === 0 ? <CardMappingTabContent types={types} versionControl={versionControl} onEditStateChange={reportEditState} /> : <ViewpointCatalogTabContent versionControl={versionControl} onEditStateChange={reportEditState} />}
      {profile.confirmation}
    </Box>
  );
}
