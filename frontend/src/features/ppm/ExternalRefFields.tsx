import Box from "@mui/material/Box";
import IconButton from "@mui/material/IconButton";
import InputAdornment from "@mui/material/InputAdornment";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import { useTranslation } from "react-i18next";
import MaterialSymbol from "@/components/MaterialSymbol";
import { isWebHref } from "@/lib/linkify";
import {
  EXTERNAL_REF_MAX_LENGTH,
  EXTERNAL_URL_MAX_LENGTH,
  externalRefProblems,
} from "./externalRef";

interface Props {
  url: string;
  name: string;
  onUrlChange: (value: string) => void;
  onNameChange: (value: string) => void;
}

/**
 * The external reference's two fields in the work-package and task dialogs
 * (discussion 1525): the link and its optional display name, each with its
 * problem shown inline (the dialog blocks its save on the same check,
 * `externalRefIsValid`), and an "open" button beside a valid link.
 */
export default function ExternalRefFields({ url, name, onUrlChange, onNameChange }: Props) {
  const { t } = useTranslation("ppm");
  const problems = externalRefProblems(url, name);
  const trimmedUrl = url.trim();
  const urlError =
    problems.url === "invalid"
      ? t("externalRefUrlInvalid")
      : problems.url === "tooLong"
        ? t("externalRefUrlTooLong", { max: EXTERNAL_URL_MAX_LENGTH })
        : null;
  function getNameError() {
    if (problems.ref === "needsUrl") return t("externalRefNameNeedsUrl");
    if (problems.ref === "tooLong") {
      return t("externalRefNameTooLong", { max: EXTERNAL_REF_MAX_LENGTH });
    }
    if (problems.ref === "oneLine") return t("externalRefNameOneLine");
    return null;
  }
  const nameError = getNameError();
  const canOpen = !problems.url && isWebHref(trimmedUrl);
  return (
    <Box display="flex" flexDirection={{ xs: "column", sm: "row" }} gap={2}>
      <TextField
        label={t("externalRefUrl")}
        value={url}
        onChange={(e) => onUrlChange(e.target.value)}
        error={!!urlError}
        helperText={urlError ?? t("externalRefUrlHint")}
        placeholder="https://"
        type="url"
        size="small"
        fullWidth
        sx={{ flex: 2 }}
        slotProps={{
          input: {
            endAdornment: canOpen ? (
              <InputAdornment position="end">
                <Tooltip title={t("externalRefOpenInNewTab")}>
                  <IconButton
                    size="small"
                    edge="end"
                    component="a"
                    href={trimmedUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label={t("externalRefOpenInNewTab")}
                  >
                    <MaterialSymbol icon="open_in_new" size={18} />
                  </IconButton>
                </Tooltip>
              </InputAdornment>
            ) : undefined,
          },
        }}
      />
      <TextField
        label={t("externalRefName")}
        value={name}
        onChange={(e) => onNameChange(e.target.value)}
        error={!!nameError}
        helperText={nameError ?? t("externalRefNameHint")}
        size="small"
        fullWidth
        sx={{ flex: 1 }}
      />
    </Box>
  );
}
