import { useState } from "react";
import Chip from "@mui/material/Chip";
import { useTheme } from "@mui/material/styles";
import { labelInk } from "@/lib/color";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import ListSubheader from "@mui/material/ListSubheader";
import Divider from "@mui/material/Divider";
import Typography from "@mui/material/Typography";
import { useTranslation } from "react-i18next";
import MaterialSymbol from "./MaterialSymbol";
import type { ApprovalAction } from "@/types";
import { STATUS_COLORS } from "@/theme/tokens";

/** One thing standing between the card and its approval (#1494), shown in
 * the menu under the Approve item. `onClick` takes the user to where it is
 * fixed; the menu closes either way. */
type ApprovalBlockedReason = {
  key: string;
  label: string;
  onClick?: () => void;
};

/** How many reasons the menu lists before it says "N more". */
const MAX_MENU_REASONS = 6;

type Props = {
  status: string;
  size?: "small" | "medium";
  actions?: ApprovalAction[];
  onAction?: (action: ApprovalAction) => void;
  /** Called every time the menu opens (to re-check what blocks approval). */
  onMenuOpen?: () => void;
  /** Disables Approve, on top of its being disabled for an approved card. */
  approveDisabled?: boolean;
  /** Why Approve is disabled; listed as menu items so they are reachable by
   * keyboard and touch (a hover tooltip on a disabled item is neither). */
  blockedReasons?: ApprovalBlockedReason[];
  /** Runs when the "N more" item is chosen (show the full list elsewhere). */
  onMoreReasons?: () => void;
};

const STATUS_CONFIG: Record<
  string,
  { color: "default" | "success" | "warning" | "error"; icon: string }
> = {
  DRAFT: { color: "default", icon: "edit_note" },
  APPROVED: { color: "success", icon: "verified" },
  BROKEN: { color: "warning", icon: "warning" },
  REJECTED: { color: "error", icon: "cancel" },
};

export default function ApprovalStatusBadge(props: Props) {
  const { status, size = "small", actions = [], onAction, onMenuOpen } = props;
  const { t } = useTranslation("common");
  const [anchorEl, setAnchorEl] = useState<HTMLElement | null>(null);
  const { palette } = useTheme();
  const cfg = STATUS_CONFIG[status];
  if (!cfg) return null;

  const ink = cfg.color === "default"
    ? palette.text.primary
    : labelInk(palette[cfg.color].main, palette.mode === "dark", palette.background.default);
  const interactive =
    actions.some((a) => a === "approve" || a === "reject" || a === "reset") && onAction;
  const openMenu = (el: HTMLElement | null) => {
    setAnchorEl(el);
    onMenuOpen?.();
  };
  return (
    <>
      <Chip
        aria-haspopup={interactive ? "menu" : undefined}
        aria-expanded={interactive ? !!anchorEl : undefined}
        size={size}
        label={t(`status.${status.toLowerCase()}`)}
        color={cfg.color}
        variant="outlined"
        icon={<MaterialSymbol icon={cfg.icon} size={16} />}
        deleteIcon={interactive ? <MaterialSymbol icon="arrow_drop_down" size={18} /> : undefined}
        onDelete={
          interactive
            ? (e) => openMenu(e.currentTarget.closest(".MuiChip-root") as HTMLElement | null)
            : undefined
        }
        onClick={interactive ? (e) => openMenu(e.currentTarget) : undefined}
        sx={{
          color: ink,
          "& .MuiChip-icon, & .MuiChip-deleteIcon": { color: "inherit" },
          ...(interactive && { cursor: "pointer" }),
        }}
      />
      {interactive && (
        <ApprovalMenu
          {...props}
          actions={actions}
          onAction={onAction}
          anchorEl={anchorEl}
          close={() => setAnchorEl(null)}
        />
      )}
    </>
  );
}

function ApprovalMenu({
  status,
  actions,
  onAction,
  approveDisabled,
  blockedReasons = [],
  onMoreReasons,
  anchorEl,
  close,
}: Props & {
  actions: ApprovalAction[];
  onAction: (action: ApprovalAction) => void;
  anchorEl: HTMLElement | null;
  close: () => void;
}) {
  const { t } = useTranslation(["common", "cards"]);
  const approve = actions.includes("approve");
  const reject = actions.includes("reject");
  const reset = actions.includes("reset");
  const reasons = approve ? blockedReasons : [];
  const shown = reasons.slice(0, MAX_MENU_REASONS);
  const hiddenCount = reasons.length - shown.length;
  const divide = shown.length > 0 && actions.length > 1;

  return (
    <Menu anchorEl={anchorEl} open={!!anchorEl} onClose={close}>
      {approve && (
        <MenuItem
          onClick={() => {
            onAction("approve");
            close();
          }}
          disabled={status === "APPROVED" || approveDisabled}
        >
          <MaterialSymbol icon="verified" size={18} color={STATUS_COLORS.success} />
          <Typography sx={{ ml: 1 }}>{t("actions.approve")}</Typography>
        </MenuItem>
      )}
      {shown.length > 0 && (
        // Stryker disable next-line ObjectLiteral,StringLiteral: presentation only
        <ListSubheader sx={{ lineHeight: 2, bgcolor: "transparent" }}>
          {t("cards:approval.reasonsTitle")}
        </ListSubheader>
      )}
      {shown.map((r) => (
        <MenuItem
          key={r.key}
          dense
          onClick={() => {
            close();
            r.onClick?.();
          }}
          // Stryker disable next-line ObjectLiteral,StringLiteral: presentation only
          sx={{ pl: 3, whiteSpace: "normal", maxWidth: 360 }}
        >
          <MaterialSymbol icon="error_outline" size={16} color={STATUS_COLORS.warning} />
          <Typography
            variant="body2"
            // Stryker disable next-line ObjectLiteral: presentation only
            sx={{ ml: 1 }}
          >
            {r.label}
          </Typography>
        </MenuItem>
      ))}
      {hiddenCount > 0 && (
        <MenuItem
          dense
          onClick={() => {
            close();
            onMoreReasons?.();
          }}
          // Stryker disable next-line ObjectLiteral: presentation only
          sx={{ pl: 3 }}
        >
          <Typography
            variant="body2"
            color="text.secondary"
            // Stryker disable next-line ObjectLiteral: presentation only
            sx={{ ml: 3 }}
          >
            {t("cards:approval.moreReasons", { count: hiddenCount })}
          </Typography>
        </MenuItem>
      )}
      {divide && <Divider />}
      {reject && (
        <MenuItem
          onClick={() => {
            onAction("reject");
            close();
          }}
          disabled={status === "REJECTED"}
        >
          <MaterialSymbol icon="cancel" size={18} color={STATUS_COLORS.error} />
          <Typography sx={{ ml: 1 }}>{t("actions.reject")}</Typography>
        </MenuItem>
      )}
      {reset && (
        <MenuItem
          onClick={() => {
            onAction("reset");
            close();
          }}
          disabled={status === "DRAFT"}
        >
          <MaterialSymbol icon="restart_alt" size={18} color={STATUS_COLORS.neutral} />
          <Typography sx={{ ml: 1 }}>{t("actions.resetToDraft")}</Typography>
        </MenuItem>
      )}
    </Menu>
  );
}
