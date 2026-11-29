import { useId } from "react";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useTranslation } from "react-i18next";
import { useApiQuery } from "@/hooks/useApiQuery";
import PpmSectionHeader from "@/features/ppm/PpmSectionHeader";
import type { Comment } from "@/types";
import CommentItem from "./CommentItem";

const LATEST = 2;

/** A group of the Initiative card page: the card's two latest comments, read-only. */
export default function LatestComments({ cardId, onOpen }: { cardId: string; onOpen: () => void }) {
  const { t } = useTranslation("cards");
  const titleId = useId();
  const { data, error } = useApiQuery<Comment[]>(`/cards/${cardId}/comments`, { keepPreviousData: false });
  return (
    <section aria-labelledby={titleId}>
      <PpmSectionHeader
        group
        title={t("tabs.comments")}
        titleId={titleId}
        action={<Button size="small" onClick={onOpen}>{t("comments.viewAll")}</Button>}
      />
      {error ? (
        <Alert severity="error">{error.message || t("common:errors.generic")}</Alert>
      ) : data && data.length === 0 ? (
        <Typography variant="body2" color="text.secondary">{t("comments.empty")}</Typography>
      ) : (
        data?.slice(0, LATEST).map((c) => <CommentItem key={c.id} comment={c} />)
      )}
    </section>
  );
}
