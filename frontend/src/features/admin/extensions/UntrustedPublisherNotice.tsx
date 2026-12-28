import Alert from "@mui/material/Alert";
import { useTranslation } from "react-i18next";
import MaterialSymbol from "@/components/MaterialSymbol";

import type { ExtensionInfo } from "./types";

export default function UntrustedPublisherNotice({
  extension,
}: {
  extension: Pick<ExtensionInfo, "publisher" | "publisher_trusted" | "status" | "enabled">;
}) {
  const { t } = useTranslation("admin");
  if (extension.publisher_trusted !== false) return null;
  const publisher = extension.publisher ?? "";
  const mayBeRunning = extension.enabled && extension.status === "installed";
  return (
    <Alert
      severity="warning"
      icon={<MaterialSymbol icon="key_off" size={18} />}
      sx={{ mt: 0.5, py: 0, "& .MuiAlert-message": { py: 0.5 } }}
    >
      {extension.status === "failed"
        ? t("extensions.untrustedPublisher.notLoaded", { publisher })
        : mayBeRunning
          ? t("extensions.untrustedPublisher.running", { publisher })
          : t("extensions.untrustedPublisher.inactive", { publisher })}
    </Alert>
  );
}
