import { useState } from "react";
import { Link as RouterLink } from "react-router";
import { useTranslation } from "react-i18next";
import type { TFunction } from "i18next";
import Box from "@mui/material/Box";
import Card from "@mui/material/Card";
import Chip from "@mui/material/Chip";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import ListItemIcon from "@mui/material/ListItemIcon";
import ListItemText from "@mui/material/ListItemText";
import Switch from "@mui/material/Switch";
import Typography from "@mui/material/Typography";
import { useDateFormat } from "@/hooks/useDateFormat";
import { STATUS_COLORS } from "@/theme/tokens";
import type { AutomationAction, AutomationRule } from "@/types";
import Glyph from "./Glyph";
import { problemText } from "./problemWords";
import { outcomeWord, triggerName } from "./runWords";

/** What the menu hands to the page; "open" is a link and never reaches it. */
export type RuleMenuAction = "run" | "duplicate" | "again" | "delete";

const MENU: { action: RuleMenuAction | "open"; icon: string }[] = [
  { action: "open", icon: "open_in_new" },
  { action: "run", icon: "play_arrow" },
  { action: "duplicate", icon: "content_copy" },
  { action: "again", icon: "replay" },
  { action: "delete", icon: "delete" },
];

const MAX_ACTION_CHIPS = 3;

interface Props {
  rule: AutomationRule;
  /** The plain-words sentence, built from the rule and the metamodel labels. */
  sentence: string;
  typeLabel: string;
  busy: boolean;
  /** `canManage` off: the switch and the menu's write items are left out. */
  canManage: boolean;
  onToggle: (rule: AutomationRule) => void;
  onAction: (action: RuleMenuAction, rule: AutomationRule) => void;
}

function lastRunText(
  rule: AutomationRule,
  t: TFunction<"automations">,
  formatDateTime: (value: string) => string,
): string {
  if (!rule.last_run_at) return t("card.neverRun");
  const when = t("card.lastRun", { when: formatDateTime(rule.last_run_at) });
  return rule.last_outcome ? t("card.lastRunOutcome", { when, outcome: outcomeWord(t, rule.last_outcome) }) : when;
}

/** The first thing wrong with a rule, or that its last run failed; nothing when all is well. */
function AttentionLine({ rule }: { rule: AutomationRule }) {
  const { t } = useTranslation("automations");
  const problem = rule.problems[0];
  if (!problem && rule.last_outcome !== "failed") return null;
  return (
    <Typography variant="body2" sx={{ mt: 1, display: "flex", alignItems: "center", gap: 0.5 }}>
      <Box component="span" sx={{ display: "inline-flex", color: "warning.dark" }}>
        <Glyph icon="warning" size={18} />
      </Box>
      {problem
        ? t("card.problem", {
            problem: problemText(t, problem),
          })
        : t("card.failedRun")}
    </Typography>
  );
}

/** What starts a rule, the card type it works on and what it does, as chips. */
export function RuleChips({ trigger, typeLabel, actions }: { trigger: string; typeLabel: string; actions: AutomationAction[] }) {
  const { t } = useTranslation("automations");
  const shown = actions.slice(0, MAX_ACTION_CHIPS);
  const hidden = actions.length - shown.length;
  return (
    <>
      <Chip size="small" variant="outlined" icon={<Glyph icon="bolt" />} label={triggerName(t, trigger)} />
      <Chip size="small" variant="outlined" icon={<Glyph icon="deployed_code" />} label={typeLabel} />
      {shown.map((a, i) => (
        <Chip key={`${a.kind}-${i}`} size="small" variant="outlined" label={t(`act.${a.kind}`, { defaultValue: t("act.generic") })} />
      ))}
      {hidden > 0 && <Chip size="small" label={t("card.moreChips", { count: hidden })} />}
    </>
  );
}

/** One rule: its state, the sentence it reads as, what it works on and what it does. */
export default function RuleCard({ rule, sentence, typeLabel, busy, canManage, onToggle, onAction }: Props) {
  const { t } = useTranslation("automations");
  const { formatDateTime } = useDateFormat();
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const problem = rule.problems[0];
  const failed = rule.last_outcome === "failed";
  const accent = problem || failed ? STATUS_COLORS.warning : rule.enabled ? STATUS_COLORS.success : STATUS_COLORS.neutral;
  const items = MENU.filter((m) => canManage || m.action === "open");

  return (
    <Card
      variant="outlined"
      data-testid="automation-rule-card"
      sx={{ p: 2, borderLeft: 4, borderLeftColor: accent, opacity: rule.enabled ? 1 : 0.85 }}
    >
      <Box sx={{ display: "flex", alignItems: "flex-start", gap: 1 }}>
        <Box sx={{ flexGrow: 1, minWidth: 0 }}>
          <Link
            component={RouterLink}
            to={`/admin/automations/rules/${rule.id}`}
            variant="subtitle1"
            underline="hover"
            color="text.primary"
            sx={{ fontWeight: 600 }}
            data-testid="automation-rule-open"
          >
            {rule.name}
          </Link>
          <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
            {sentence}
          </Typography>
        </Box>
        <Switch
          checked={rule.enabled}
          disabled={busy || !canManage}
          onChange={() => onToggle(rule)}
          slotProps={{ input: { role: "switch", "aria-label": t("card.switch", { name: rule.name }) } }}
        />
        <IconButton aria-label={t("card.moreActions")} aria-haspopup="menu" onClick={(e) => setAnchor(e.currentTarget)}>
          <Glyph icon="more_vert" size={22} />
        </IconButton>
        <Menu anchorEl={anchor} open={!!anchor} onClose={() => setAnchor(null)}>
          {items.map(({ action, icon }) => (
            <MenuItem
              key={action}
              // Opening is a link, so middle-click and "open in a new tab" work.
              {...(action === "open"
                ? { component: RouterLink, to: `/admin/automations/rules/${rule.id}`, onClick: () => setAnchor(null) }
                : {
                    onClick: () => {
                      setAnchor(null);
                      onAction(action, rule);
                    },
                  })}
            >
              <ListItemIcon>
                <Glyph icon={icon} size={20} />
              </ListItemIcon>
              <ListItemText>{t(`menu.${action}`)}</ListItemText>
            </MenuItem>
          ))}
        </Menu>
      </Box>
      <AttentionLine rule={rule} />

      <Box sx={{ display: "flex", alignItems: "center", gap: 1, mt: 1.5, flexWrap: "wrap" }}>
        <RuleChips trigger={rule.trigger.kind} typeLabel={typeLabel} actions={rule.actions} />
        <Typography variant="caption" color={failed ? "error" : "text.secondary"} sx={{ ml: "auto" }}>
          {lastRunText(rule, t, formatDateTime)}
        </Typography>
      </Box>
    </Card>
  );
}
