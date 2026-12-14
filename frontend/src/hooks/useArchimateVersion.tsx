import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogTitle from "@mui/material/DialogTitle";
import { useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import type { ArchimateVersion } from "@/types";

export function useArchimateVersion(initial: ArchimateVersion) {
  const { t } = useTranslation("archimate");
  const [version, setVersion] = useState(initial);
  const returnFocus = useRef<HTMLElement | null>(null);
  const returnFocusScope = useRef<HTMLElement | null>(null);
  const [pending, setPending] = useState<{ discard: () => void } | null>(
    null,
  );
  const requestVersion = (
    next: ArchimateVersion,
    dirty: boolean,
    busy: boolean,
    discard: () => void,
  ): void => {
    if (busy) return;
    if (next === version) {
      setPending((current) => (dirty ? current : null));
      return;
    }
    if (dirty) {
      returnFocus.current =
        document.activeElement instanceof HTMLElement ? document.activeElement : null;
      returnFocusScope.current = returnFocus.current?.closest<HTMLElement>("[data-archimate-version-focus]") ?? null;
      setPending({ discard: () => { discard(); setVersion(next); } });
      return;
    }
    setPending(null);
    discard();
    setVersion(next);
  };
  const requestNavigation = (action: () => void, dirty: boolean, busy: boolean): void => {
    if (busy) return;
    if (dirty) {
      returnFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      returnFocusScope.current = returnFocus.current?.closest<HTMLElement>("[data-archimate-version-focus]") ?? null;
      setPending({ discard: action });
    } else {
      setPending(null);
      action();
    }
  };
  const confirmation: ReactNode = (
    <Dialog
      open={!!pending}
      onClose={() => setPending(null)}
      disableRestoreFocus
      slotProps={{
        transition: {
          onExited: () => {
            if (returnFocus.current?.isConnected) returnFocus.current.focus();
            else if (returnFocusScope.current?.isConnected) {
              returnFocusScope.current.querySelector<HTMLElement>('button[aria-pressed="true"]')?.focus();
            }
          },
        },
      }}
      maxWidth="xs"
      fullWidth
    >
      <DialogTitle>{t("version.discardTitle")}</DialogTitle>
      <DialogActions sx={{ flexWrap: "wrap" }}>
        <Button autoFocus onClick={() => setPending(null)}>
          {t("version.keepEditing")}
        </Button>
        <Button
          onClick={() => {
            if (!pending) return;
            pending.discard();
            setPending(null);
          }}
        >
          {t("version.discardSwitch")}
        </Button>
      </DialogActions>
    </Dialog>
  );
  return { version, requestVersion, requestNavigation, confirmation };
}
