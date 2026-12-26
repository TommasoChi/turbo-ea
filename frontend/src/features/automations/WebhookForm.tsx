/** The "Call another system" action: where to call and which stored secret signs the body. */
import { useTranslation } from "react-i18next";
import { Link as RouterLink } from "react-router";
import Box from "@mui/material/Box";
import Link from "@mui/material/Link";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useApiQuery } from "@/hooks/useApiQuery";
import type { AutomationAction, AutomationSettings, AutomationWebhookSecrets } from "@/types";
import { keeping } from "./actionModel";
import type { FormEnv } from "./actionForms";
import { settingsPath, webhookSecretsPath } from "./api";
import { isUnder } from "./ruleModel";

interface Props {
  action: AutomationAction;
  onChange: (action: AutomationAction) => void;
  env: FormEnv;
  path: string;
}

export default function WebhookForm({ action, onChange, env, path }: Props) {
  const { t } = useTranslation("automations");
  // Only someone who may change the rule may read the hosts and the secret names.
  const settings = useApiQuery<AutomationSettings>(env.disabled ? null : settingsPath);
  const secrets = useApiQuery<AutomationWebhookSecrets>(env.disabled ? null : webhookSecretsPath);
  const hosts = settings.data?.webhook_allow_hosts;
  const held = typeof action.secret === "string" ? action.secret : "";
  const names = secrets.data?.names ?? [];
  const bad = (name: string) => !!env.problems?.some((p) => isUnder(p.path, `${path}.${name}`));

  const sign = (name: string) => {
    const next: AutomationAction = { ...action, secret: name };
    if (!name) delete next.secret;
    onChange(next);
  };

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
      <Box data-problem-path={`${path}.url`}>
        <TextField
          fullWidth
          required
          size="small"
          label={t("webhook.url")}
          placeholder="https://…"
          value={typeof action.url === "string" ? action.url : ""}
          error={bad("url")}
          disabled={env.disabled}
          slotProps={{ htmlInput: { maxLength: 2000 } }}
          onChange={(e) => onChange({ ...action, url: e.target.value })}
        />
        {hosts && (
          <Typography variant="caption" color="text.secondary">
            {hosts.length ? (
              t("webhook.hosts", { hosts: hosts.join(", ") })
            ) : (
              <Link component={RouterLink} to="/admin/automations/settings">
                {t("webhook.off")}
              </Link>
            )}
          </Typography>
        )}
        {(settings.error || secrets.error) && (
          <Typography variant="caption" color="error" role="alert" sx={{ display: "block" }}>
            {t("webhook.loadFailed")}
          </Typography>
        )}
      </Box>
      <Box data-problem-path={`${path}.secret`}>
        <TextField
          select
          size="small"
          label={t("webhook.secret")}
          value={held}
          error={bad("secret")}
          disabled={env.disabled}
          onChange={(e) => sign(e.target.value)}
          slotProps={{ select: { displayEmpty: true } }}
          sx={{ minWidth: 260 }}
        >
          <MenuItem value="">{t("webhook.noSign")}</MenuItem>
          {keeping(names, held).map((name) => (
            <MenuItem key={name} value={name}>
              {name}
            </MenuItem>
          ))}
        </TextField>
      </Box>
      <Typography variant="body2" color="text.secondary">
        {t("webhook.help")}
      </Typography>
    </Box>
  );
}
