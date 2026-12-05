import { lazy, Suspense, useMemo } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";
import Box from "@mui/material/Box";
import CircularProgress from "@mui/material/CircularProgress";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import MaterialSymbol from "@/components/MaterialSymbol";
import { usePageSection } from "@/hooks/usePageTitle";

const BuildCostReport = lazy(() => import("./BuildCostReport"));
const PpmPortfolio = lazy(() => import("./PpmPortfolio"));

const TAB_KEYS = ["build-cost", "portfolio"] as const;
type TabKey = (typeof TAB_KEYS)[number];

const TAB_ICONS: Record<TabKey, string> = {
  "build-cost": "request_quote",
  portfolio: "view_timeline",
};

function TabFallback() {
  return (
    <Box sx={{ display: "flex", justifyContent: "center", py: 6 }}>
      <CircularProgress />
    </Box>
  );
}

/**
 * PPM home — tab container: Building cost (the default) and the Portfolio board.
 * Both are offered to every `ppm.view` user, the route's own gate.
 */
export default function PpmHome() {
  const { t } = useTranslation("ppm");
  const [searchParams, setSearchParams] = useSearchParams();
  const paramTab = searchParams.get("tab") as TabKey | null;
  // The link is the only record of the tab: no tab, or a tab that is not
  // offered, opens Building cost. Not local state on purpose — the board writes
  // its own parameters into the link as it mounts, starting from the
  // parameters of the render it mounted in, so it must mount only once the
  // link already shows the tab switch, or its write puts the old tab back.
  const tab: TabKey = paramTab && TAB_KEYS.includes(paramTab) ? paramTab : "build-cost";

  const handleChange = (_: React.SyntheticEvent, val: string) => {
    const next = val as TabKey;
    const params = new URLSearchParams(searchParams);
    if (next === "build-cost") {
      params.delete("tab");
    } else {
      params.set("tab", next);
    }
    // A saved Building cost report must not follow the user onto the other tab.
    params.delete("saved_report_id");
    setSearchParams(params, { replace: true });
  };

  const labels: Record<TabKey, string> = useMemo(
    () => ({
      "build-cost": t("tabs.buildCost"),
      portfolio: t("tabs.portfolio"),
    }),
    [t],
  );

  usePageSection(labels[tab]);

  return (
    <Box>
      <Tabs
        className="ppm-home-tabs"
        value={tab}
        onChange={handleChange}
        variant="scrollable"
        scrollButtons="auto"
        sx={{ borderBottom: 1, borderColor: "divider", mb: 2 }}
      >
        {TAB_KEYS.map((key) => (
          <Tab
            key={key}
            value={key}
            label={labels[key]}
            icon={<MaterialSymbol icon={TAB_ICONS[key]} size={18} />}
            iconPosition="start"
            sx={{ minHeight: 48, textTransform: "none" }}
          />
        ))}
      </Tabs>
      <Suspense fallback={<TabFallback />}>
        {tab === "build-cost" && <BuildCostReport />}
        {tab === "portfolio" && <PpmPortfolio />}
      </Suspense>
    </Box>
  );
}
