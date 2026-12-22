import { Link as RouterLink, Outlet, useLocation } from "react-router";
import { useTranslation } from "react-i18next";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardActionArea from "@mui/material/CardActionArea";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Typography from "@mui/material/Typography";
import { useAuthContext } from "@/hooks/AuthContext";
import { useApiQuery } from "@/hooks/useApiQuery";
import { hasPermission } from "@/components/RequirePermission";
import { STATUS_COLORS } from "@/theme/tokens";
import type { AutomationOverview } from "@/types";
import Glyph from "./Glyph";

const BASE = "/admin/automations";

interface Tile {
  key: string;
  label: string;
  value: number | undefined;
  to: string;
  icon: string;
  color?: string;
}

/** The title, the four summary tiles and the tabs every Automations page sits under. */
export default function AutomationsLayout() {
  const { t } = useTranslation("automations");
  const { user } = useAuthContext();
  const { pathname } = useLocation();
  const { data: overview, refetch } = useApiQuery<AutomationOverview>("/automations/overview");
  const canManage = hasPermission(user?.permissions, "automations.manage");

  const tiles: Tile[] = [
    { key: "rules", label: t("tiles.rules"), value: overview?.rules, to: BASE, icon: "rule" },
    { key: "on", label: t("tiles.on"), value: overview?.enabled, to: `${BASE}?status=on`, icon: "toggle_on" },
    {
      key: "runs",
      label: t("tiles.runs"),
      value: overview?.executions_30d,
      to: `${BASE}/activity`,
      icon: "history",
    },
    {
      key: "failed",
      label: t("tiles.failed"),
      value: overview?.failed_30d,
      to: `${BASE}/activity?state=failed`,
      icon: "error",
      color: overview?.failed_30d ? STATUS_COLORS.error : undefined,
    },
  ];
  const tab = pathname.startsWith(`${BASE}/activity`)
    ? "activity"
    : pathname.startsWith(`${BASE}/settings`)
      ? "settings"
      : pathname.startsWith(`${BASE}/templates`)
        ? "templates"
        : "rules";

  return (
    <Box>
      <Box sx={{ display: "flex", alignItems: "center", gap: 2, mb: 2, flexWrap: "wrap" }}>
        <Typography variant="h5" sx={{ flexGrow: 1 }}>
          {t("title")}
        </Typography>
        {canManage && (
          <Button variant="outlined" component={RouterLink} to={`${BASE}/templates`} startIcon={<Glyph icon="library_add" size={20} />}>
            {t("templates.start")}
          </Button>
        )}
        {canManage && (
          <Button variant="contained" component={RouterLink} to={`${BASE}/rules/new`} startIcon={<Glyph icon="add" size={20} />}>
            {t("newRule")}
          </Button>
        )}
      </Box>
      <Box
        sx={{ display: "grid", gap: 2, mb: 2, gridTemplateColumns: { xs: "repeat(2, 1fr)", md: "repeat(4, 1fr)" } }}
      >
        {tiles.map((tile) => (
          <Card key={tile.key} variant="outlined">
            <CardActionArea component={RouterLink} to={tile.to} sx={{ p: 2 }}>
              <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, color: "text.secondary" }}>
                <Glyph icon={tile.icon} />
                <Typography variant="body2" component="span">
                  {tile.label}
                </Typography>
              </Box>
              <Typography variant="h4" component="div" sx={{ color: tile.color }}>
                {tile.value ?? "–"}
              </Typography>
            </CardActionArea>
          </Card>
        ))}
      </Box>
      <Tabs value={tab} variant="scrollable" scrollButtons="auto" sx={{ mb: 2, borderBottom: 1, borderColor: "divider" }}>
        <Tab value="rules" label={t("tabs.rules")} component={RouterLink} to={BASE} />
        <Tab value="templates" label={t("tabs.templates")} component={RouterLink} to={`${BASE}/templates`} />
        <Tab value="activity" label={t("tabs.activity")} component={RouterLink} to={`${BASE}/activity`} />
        {canManage && (
          <Tab value="settings" label={t("tabs.settings")} component={RouterLink} to={`${BASE}/settings`} />
        )}
      </Tabs>
      <Outlet context={{ refreshOverview: refetch }} />
    </Box>
  );
}
