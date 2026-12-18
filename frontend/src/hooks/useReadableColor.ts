import { useCallback } from "react";
import { useTheme } from "@mui/material/styles";
import { labelInk } from "@/lib/color";

/**
 * `labelInk` bound to the active theme: turns a hue (a card-type
 * colour, a status or category token, a role colour) into the shade that
 * reads as TEXT, an icon or a line on the theme's paper, or on a faint tint
 * of that same hue over the paper.
 *
 * A hue tuned for white paper is often too deep for the dark one (navy at
 * 1.7:1, the brand blue at 3.6:1), so every place that writes with a hue
 * rather than filling with it goes through here. UI_GUIDELINES.md §3.18.
 */
export function useReadableColor(): (hue: string, opacity?: number) => string {
  const { mode, background } = useTheme().palette;
  return useCallback(
    (hue: string, opacity = 0) => labelInk(hue, mode === "dark", background.paper, opacity),
    [mode, background.paper],
  );
}
