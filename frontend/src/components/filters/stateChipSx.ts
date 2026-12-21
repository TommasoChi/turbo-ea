import { useCallback } from "react";
import { surface } from "@/theme/tokens";
import { useTheme } from "@mui/material/styles";
import { inkOn, isHexColor, labelInk } from "@/lib/color";

/** Preserve the configured fill. An outline must also work as text on paper. */
export function stateChipSx(
  hue: string,
  selected: boolean,
  isDark: boolean,
  paper: string = isDark ? surface.dark.paper : surface.light.paper,
) {
  if (selected) {
    return { bgcolor: hue, color: isHexColor(hue) ? inkOn(hue) : "common.white", borderColor: hue };
  }
  const ink = isHexColor(hue) ? labelInk(hue, isDark, paper) : isDark ? "text.secondary" : hue;
  return { borderColor: ink, color: ink };
}

export function useStateChipSx(): (hue: string, selected: boolean) => ReturnType<typeof stateChipSx> {
  const { mode, background } = useTheme().palette;
  return useCallback(
    (hue: string, selected: boolean) => stateChipSx(hue, selected, mode === "dark", background.paper),
    [mode, background.paper],
  );
}
