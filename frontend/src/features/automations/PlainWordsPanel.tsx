import { useTranslation } from "react-i18next";
import Box from "@mui/material/Box";
import Card from "@mui/material/Card";
import List from "@mui/material/List";
import ListItem from "@mui/material/ListItem";
import ListItemButton from "@mui/material/ListItemButton";
import ListItemIcon from "@mui/material/ListItemIcon";
import ListItemText from "@mui/material/ListItemText";
import Typography from "@mui/material/Typography";
import type { AutomationProblem } from "@/types";
import { focusField } from "./focusField";
import Glyph from "./Glyph";
import { problemText } from "./problemWords";

interface Props {
  /** The rule read as a sentence, built from the draft and the metamodel's own names. */
  sentence: string;
  /** What the client found and what the server last said, worded here and listed once. */
  problems: AutomationProblem[];
  /** Field labels, to name the field a problem is about. */
  fieldNames?: Record<string, string>;
  /** The page takes the click when it must prepare the field first (open a folded section); else the field is focused here. */
  onFocusPath?: (path: string) => void;
}

/** The anchor of the editor: the rule in plain words, then what is still to fix, each item taking you to its field. */
export default function PlainWordsPanel({ sentence, problems, fieldNames, onFocusPath = focusField }: Props) {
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
              {problems.map((p, i) => {
                const row = (
                  <>
                    <ListItemIcon sx={{ minWidth: 28, mt: 0.5, color: "warning.dark" }}>
                      <Glyph icon="warning" size={18} />
                    </ListItemIcon>
                    <ListItemText primary={problemText(t, p, fieldNames)} />
                  </>
                );
                const key = `${p.code}:${p.path}:${i}`;
                // A problem about no field has nowhere to take you, so it is not offered as a button.
                return p.path ? (
                  <ListItemButton key={key} onClick={() => onFocusPath(p.path)} sx={{ borderRadius: 1, alignItems: "flex-start" }}>
                    {row}
                  </ListItemButton>
                ) : (
                  <ListItem key={key} sx={{ alignItems: "flex-start" }}>
                    {row}
                  </ListItem>
                );
              })}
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
