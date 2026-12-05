import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import CardLogoAvatar from "@/components/CardLogoAvatar";
import MaterialSymbol from "@/components/MaterialSymbol";

export interface CardNameType {
  icon: string;
  label: string;
  color: string;
}

/** The name cell of a report table: the card's logo (or type icon), its name and a type caption. */
export default function CardNameCell({
  id,
  name,
  logoUpdatedAt,
  type,
  testId,
}: {
  id: string;
  name: string;
  logoUpdatedAt?: string | null;
  type: CardNameType | null;
  testId: string;
}) {
  return (
    <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
      {type && (
        <CardLogoAvatar
          cardId={id}
          logoUpdatedAt={logoUpdatedAt}
          typeIcon={type.icon}
          typeColor={type.color}
          size={28}
          radius={1}
        />
      )}
      <span data-testid={testId}>{name}</span>
      {type && (
        <Typography
          component="span"
          variant="caption"
          color="text.secondary"
          sx={{ display: "inline-flex", alignItems: "center", gap: 0.5 }}
        >
          <MaterialSymbol icon={type.icon} size={14} />
          {type.label}
        </Typography>
      )}
    </Box>
  );
}
