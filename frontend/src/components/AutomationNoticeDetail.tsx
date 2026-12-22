import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { fetchCardsByIdsLenient } from "@/api/cardsByIds";
import { useAbortableEffect } from "@/hooks/useLatestRequest";
import type { Card } from "@/types";

/** The cards a grouped rule notification is about. The payload holds ids only,
 *  so a card the reader can no longer read is never named. */
export default function AutomationNoticeDetail({
  data,
  onOpenCard,
}: {
  data: Record<string, unknown>;
  onOpenCard?: (id: string) => void;
}) {
  const { t } = useTranslation("notifications");
  const ids = Array.isArray(data.card_ids) ? (data.card_ids as string[]) : [];
  const count = typeof data.count === "number" ? data.count : ids.length;
  const [cards, setCards] = useState<Card[] | null>(null);

  useAbortableEffect(
    async ({ signal, isCurrent }) => {
      setCards(null);
      const res = await fetchCardsByIdsLenient(ids, { signal });
      if (isCurrent()) setCards(res.cards);
    },
    [ids.join(",")],
  );

  // Only the cards past the ids sent: a card the reader can no longer read is not counted.
  const more = cards ? count - ids.length : 0;
  return (
    <Box sx={{ mt: 2 }}>
      {typeof data.rule_name === "string" ? (
        <Typography variant="subtitle2">{data.rule_name}</Typography>
      ) : null}
      {count > 0 ? (
        <Typography variant="caption" color="text.secondary">
          {t("detail.cards", { count })}
        </Typography>
      ) : null}
      <Box sx={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 0.75, mt: 1 }}>
        {cards?.map((card) => (
          <Chip
            key={card.id}
            size="small"
            label={card.name}
            onClick={onOpenCard ? () => onOpenCard(card.id) : undefined}
          />
        ))}
        {more > 0 ? (
          <Typography variant="body2" color="text.secondary">
            {t("detail.moreCards", { count: more })}
          </Typography>
        ) : null}
      </Box>
    </Box>
  );
}
