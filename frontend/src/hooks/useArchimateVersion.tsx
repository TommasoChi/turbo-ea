import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogTitle from "@mui/material/DialogTitle";
import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import type { ArchimateVersion } from "@/types";

export function useArchimateVersion(initial: ArchimateVersion) {
  const { t } = useTranslation("archimate");
  const [version, setVersion] = useState(initial);
  const [pending, setPending] = useState<{ next: ArchimateVersion; discard: () => void } | null>(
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
      if (!dirty) setPending(null);
      return;
    }
    if (dirty) {
      setPending({ next, discard });
      return;
    }
    setPending(null);
    discard();
    setVersion(next);
  };
  const confirmation: ReactNode = (
    <Dialog
      open={!!pending}
      onClose={() => setPending(null)}
      disableRestoreFocus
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
            setVersion(pending.next);
            setPending(null);
          }}
        >
          {t("version.discardSwitch")}
        </Button>
      </DialogActions>
    </Dialog>
  );
  return { version, requestVersion, confirmation };
}
