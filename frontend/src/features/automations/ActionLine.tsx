/** One action of a card in words: what it did or would do, or why it could not. Shared by a test run, Run now and Activity. */
import { Link as RouterLink } from "react-router";
import { Trans, useTranslation } from "react-i18next";
import Link from "@mui/material/Link";
import Typography from "@mui/material/Typography";
import { useDateFormat } from "@/hooks/useDateFormat";
import type { AutomationActionOutcome } from "@/types";
import { actionSentence, failureText } from "./jobWords";
import type { SummaryLabels } from "./summary";

/** A card as a link; a name with no id (a card a test run would create) is plain text. */
export function CardLink({ id, name }: { id: string | null; name: string }) {
  if (!id) return <>{name}</>;
  return (
    <Link component={RouterLink} to={`/cards/${id}`} underline="hover">
      {name}
    </Link>
  );
}

/** A survey's name, or words about it, as a link to its results. */
export function ResultsLink({ id, text }: { id: string; text: string }) {
  return (
    <Link component={RouterLink} to={`/admin/surveys/${id}/results`} underline="hover">
      {text}
    </Link>
  );
}

interface Props {
  action: AutomationActionOutcome;
  labels: SummaryLabels;
}

export default function ActionLine({ action, labels }: Props) {
  const { t } = useTranslation(["automations", "common"]);
  const { formatDate } = useDateFormat();
  if (action.status === "failed") {
    return (
      <Typography variant="body2" color="error">
        {failureText(t, labels, action)}
      </Typography>
    );
  }
  const { key, values, card } = actionSentence(t, labels, formatDate, action);
  return (
    <Typography variant="body2">
      <Trans
        t={t}
        i18nKey={key}
        ns="automations"
        values={values}
        shouldUnescape
        tOptions={{ interpolation: { escapeValue: true } }}
        defaults={t("action.unknown")}
        components={{ card: <CardLink id={card?.id || null} name={card?.name ?? ""} /> }}
      />
    </Typography>
  );
}
