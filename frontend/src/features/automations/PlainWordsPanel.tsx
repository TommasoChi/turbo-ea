import { useTranslation } from "react-i18next";
import Box from "@mui/material/Box";
import Card from "@mui/material/Card";
import List from "@mui/material/List";
import ListItemButton from "@mui/material/ListItemButton";
import ListItemIcon from "@mui/material/ListItemIcon";
import ListItemText from "@mui/material/ListItemText";
import Typography from "@mui/material/Typography";
import type { AutomationProblem } from "@/types";
import Glyph from "./Glyph";

const FOCUSABLE = 'input:not([type="hidden"]), textarea, [role="combobox"], button, [tabindex]';
const LAST_SEGMENT = /(\.[^.[\]]+|\[\d+\])$/;

/**
 * Scroll to the field a problem's path names and focus it. A path with no field of its own
 * (`conditions.members[0].value` of a row the page words as one) falls back to the closest part around it.
 */
function focusField(path: string) {
  for (let at = path; at; ) {
    const el = document.querySelector<HTMLElement>(`[data-problem-path="${at}"]`);
    if (el) {
      const target = el.matches(FOCUSABLE) ? el : (el.querySelector<HTMLElement>(FOCUSABLE) ?? el);
      target.scrollIntoView?.({ block: "center" });
      target.focus();
      return;
    }
    const parent = at.replace(LAST_SEGMENT, "");
    at = parent === at ? "" : parent;
  }
}

interface Props {
  /** The rule read as a sentence, built from the draft and the metamodel's own names. */
  sentence: string;
  /** What the client found and what the server last said, worded here and listed once. */
  problems: AutomationProblem[];
}

/** The anchor of the editor: the rule in plain words, then what is still to fix, each item taking you to its field. */
export default function PlainWordsPanel({ sentence, problems }: Props) {
  const { t } = useTranslation("automations");
  return (
    <Card
      variant="outlined"
      component="section"
      aria-labelledby="automation-plain-words"
      sx={{ p: 2.5, borderLeft: 4, borderLeftColor: "primary.main" }}
    >
      <Typography id="automation-plain-words" variant="overline" component="h2" color="text.secondary">
        {t("panel.title")}
      </Typography>
      <Typography variant="h6" component="p" sx={{ fontWeight: 400, lineHeight: 1.5, mt: 0.5 }}>
        {sentence}
      </Typography>
      <Box sx={{ mt: 2 }}>
        {problems.length ? (
          <>
            <Typography variant="subtitle2" color="warning.dark">
              {t("panel.fix", { count: problems.length })}
            </Typography>
            <List dense disablePadding>
              {problems.map((p, i) => (
                <ListItemButton key={`${p.code}:${p.path}:${i}`} onClick={() => focusField(p.path)} sx={{ borderRadius: 1, alignItems: "flex-start" }}>
                  <ListItemIcon sx={{ minWidth: 28, mt: 0.5, color: "warning.dark" }}>
                    <Glyph icon="warning" size={18} />
                  </ListItemIcon>
                  <ListItemText primary={t(`problems.${p.code}`, { max: p.params?.max as number | undefined, defaultValue: t("problems.unknown") })} />
                </ListItemButton>
              ))}
            </List>
          </>
        ) : (
          <Typography variant="body2" color="text.secondary" sx={{ display: "flex", alignItems: "center", gap: 0.75 }}>
            <Glyph icon="check_circle" size={18} />
            {t("panel.ready")}
          </Typography>
        )}
      </Box>
    </Card>
  );
}
