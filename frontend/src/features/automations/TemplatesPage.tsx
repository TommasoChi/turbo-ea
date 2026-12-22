import { useMemo, useState } from "react";
import { useNavigate } from "react-router";
import { useTranslation } from "react-i18next";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CircularProgress from "@mui/material/CircularProgress";
import Snackbar from "@mui/material/Snackbar";
import Typography from "@mui/material/Typography";
import { hasPermission } from "@/components/RequirePermission";
import { useAuthContext } from "@/hooks/AuthContext";
import { useApiQuery } from "@/hooks/useApiQuery";
import type { AutomationRuleDraft, AutomationTemplate } from "@/types";
import { SURVEY_SUBJECT } from "./actionModel";
import { createFromTemplate, templatesPath } from "./api";
import Glyph from "./Glyph";
import { failureReason, problemText, withoutRepeats } from "./problemWords";
import { RuleChips } from "./RuleCard";
import { summarize } from "./summary";
import { useSentenceLabels, useSentenceNames } from "./useSentenceNames";

const CATEGORIES = ["governance", "lifecycle", "data_quality", "delivery"] as const;

/** A template in the reader's words: what is shown is what gets saved. */
interface Worded {
  template: AutomationTemplate;
  name: string;
  description: string;
  texts: Record<string, string>;
  draft: AutomationRuleDraft;
}

function useWorded(templates: AutomationTemplate[]): Worded[] {
  const { t } = useTranslation("automations");
  return useMemo(
    () =>
      templates.map((template) => {
        // Interpolation off: `{{card.name}}` is the rule's own placeholder and is saved as written.
        const word = (key: string, english: string) =>
          t(`templates.${template.key}.${key}`, {
            skipInterpolation: true,
            defaultValue: english,
          }) as string;
        const name = word("name", template.name);
        const description = word("description", template.description);
        const texts = Object.fromEntries(
          Object.entries(template.texts).map(([slot, english]) => [
            slot,
            word(`texts.${slot.replace(/\./g, "_")}`, english),
          ]),
        );
        const actions = template.definition.actions.map((action, i) => ({
          ...action,
          ...Object.fromEntries(
            Object.entries(texts)
              .filter(([slot]) => slot.startsWith(`actions.${i}.`))
              .map(([slot, text]) => [slot.split(".")[2], text]),
          ),
        }));
        const draft = {
          ...template.definition,
          actions,
          name,
          description,
          subject_type: template.subject_type,
          enabled: false,
        };
        return { template, name, description, texts, draft };
      }),
    [templates, t],
  );
}

interface CardProps {
  item: Worded;
  sentence: string;
  typeLabel: string;
  fieldNames: Record<string, string>;
  canManage: boolean;
  busy: boolean;
  /** A template about or sending surveys, without `surveys.manage`. A courtesy: the server refuses it too. */
  needsSurveys: boolean;
  onUse: () => void;
}

function TemplateCard({
  item,
  sentence,
  typeLabel,
  fieldNames,
  canManage,
  busy,
  needsSurveys,
  onUse,
}: CardProps) {
  const { t } = useTranslation("automations");
  const { key, usable } = item.template;
  const problems = [
    ...(usable ? [] : item.template.problems),
    ...(needsSurveys ? [{ code: "survey_permission_required", path: "subject_type", params: {} }] : []),
  ];
  return (
    <Card
      variant="outlined"
      component="article"
      aria-labelledby={`template-${key}`}
      sx={{ p: 2, display: "flex", flexDirection: "column", gap: 1 }}
    >
      <Typography
        id={`template-${key}`}
        variant="subtitle1"
        component="h3"
        sx={{ fontWeight: 600 }}
      >
        {item.name}
      </Typography>
      <Typography variant="body2">{item.description}</Typography>
      <Typography variant="body2" color="text.secondary">
        {sentence}
      </Typography>
      <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
        <RuleChips
          trigger={item.draft.trigger.kind}
          typeLabel={typeLabel}
          actions={item.draft.actions}
        />
      </Box>
      {problems.length > 0 && (
        <Box component="ul" sx={{ m: 0, p: 0, listStyle: "none" }}>
          {withoutRepeats(problems).map((p) => (
            <Box component="li" key={`${p.code}:${p.path}`} sx={{ display: "flex", gap: 0.5 }}>
              <Box component="span" sx={{ display: "inline-flex", color: "warning.dark" }}>
                <Glyph icon="warning" />
              </Box>
              <Typography variant="body2" component="span">
                {problemText(t, p, fieldNames)}
              </Typography>
            </Box>
          ))}
        </Box>
      )}
      {canManage && (
        <Box sx={{ mt: "auto" }}>
          <Button variant="outlined" size="small" disabled={!usable || needsSurveys || busy} onClick={onUse}>
            {t("templates.use")}
          </Button>
        </Box>
      )}
    </Card>
  );
}

/** The Templates tab: ready-made rules by category, each turned into a paused rule in the reader's language. */
export default function TemplatesPage() {
  const { t, i18n } = useTranslation(["automations", "common"]);
  const navigate = useNavigate();
  const { user } = useAuthContext();
  const canManage = hasPermission(user?.permissions, "automations.manage");
  const { data, error, refetch } = useApiQuery<AutomationTemplate[]>(templatesPath);
  const items = useWorded(useMemo(() => data ?? [], [data]));
  const { vocabularies, userNames, tagNames, cardNames } = useSentenceNames(
    useMemo(() => items.map((i) => i.draft), [items]),
  );
  const { typeName, labelsFor } = useSentenceLabels();
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);

  if (error) {
    return (
      <Alert severity="error" action={<Button onClick={refetch}>{t("list.tryAgain")}</Button>}>
        {t("templates.loadFailed")}
      </Alert>
    );
  }
  if (!data) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 6 }}>
        <CircularProgress aria-label={t("common:labels.loading")} />
      </Box>
    );
  }

  const use = async ({ template, name, description, texts }: Worded) => {
    setBusy(true);
    try {
      const rule = await createFromTemplate(template.key, { name, description, texts });
      void navigate(`/admin/automations/rules/${rule.id}`);
    } catch (e) {
      setFailure(
        t("templates.useFailed", { error: failureReason(t, e, t("common:errors.generic")) }),
      );
      setBusy(false);
    }
  };

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 3 }}>
      {CATEGORIES.map((category) => {
        const shown = items.filter((i) => i.template.category === category);
        if (!shown.length) return null;
        return (
          <Box key={category}>
            <Typography variant="h6" component="h2" sx={{ mb: 1 }}>
              {t(`templates.category.${category}`)}
            </Typography>
            <Box
              sx={{
                display: "grid",
                gap: 2,
                gridTemplateColumns: { xs: "1fr", md: "repeat(2, minmax(0, 1fr))" },
              }}
            >
              {shown.map((item) => {
                const type = item.template.subject_type;
                const labels = labelsFor(type, vocabularies[type], {
                  userNames,
                  tagNames,
                  cardNames,
                });
                return (
                  <TemplateCard
                    key={item.template.key}
                    item={item}
                    sentence={summarize(item.draft, labels, i18n.language)}
                    typeLabel={typeName(type)}
                    fieldNames={labels.fieldNames}
                    canManage={canManage}
                    busy={busy}
                    needsSurveys={
                      (type === SURVEY_SUBJECT || item.draft.actions.some((a) => a.kind === "send_survey")) &&
                      canManage &&
                      !hasPermission(user?.permissions, "surveys.manage")
                    }
                    onUse={() => use(item)}
                  />
                );
              })}
            </Box>
          </Box>
        );
      })}
      {failure && (
        <Snackbar open autoHideDuration={8000} onClose={() => setFailure(null)}>
          <Alert severity="error" onClose={() => setFailure(null)}>
            {failure}
          </Alert>
        </Snackbar>
      )}
    </Box>
  );
}
