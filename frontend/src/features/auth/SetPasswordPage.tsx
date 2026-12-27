import { useState } from "react";
import { useNavigate } from "react-router";
import Box from "@mui/material/Box";
import Card from "@mui/material/Card";
import TextField from "@mui/material/TextField";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import Alert from "@mui/material/Alert";
import CircularProgress from "@mui/material/CircularProgress";
import { useTranslation } from "react-i18next";
import MaterialSymbol from "@/components/MaterialSymbol";
import { NAVBAR_DEFAULTS, RAG_COLORS, brand } from "@/theme/tokens";
import { api } from "@/api/client";
import { usePasswordToken, usePasswordValidation } from "./usePasswordLink";

interface Props {
  onSetPassword: (token: string, password: string) => Promise<void>;
}

function validateSetupToken(token: string) {
  return api.post<{ email: string; display_name: string }>("/auth/validate-setup-token", { token });
}

export default function SetPasswordPage({ onSetPassword }: Props) {
  const token = usePasswordToken();
  return <SetPasswordForm key={token} token={token} onSetPassword={onSetPassword} />;
}

function SetPasswordForm({ token, onSetPassword }: Props & { token: string }) {
  const { t } = useTranslation("auth");
  const navigate = useNavigate();
  const user = usePasswordValidation(token, validateSetupToken);

  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");

    if (password.length < 6) {
      setError(t("setPassword.minLength"));
      return;
    }
    if (password !== confirmPassword) {
      setError(t("setPassword.passwordMismatch"));
      return;
    }

    setLoading(true);
    try {
      await onSetPassword(token, password);
      void navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : t("setPassword.failedToSet"));
    } finally {
      setLoading(false);
    }
  };

  if (user === undefined) {
    return (
      <Box
        sx={{
          minHeight: "100vh",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          bgcolor: NAVBAR_DEFAULTS.bg,
        }}
      >
        <CircularProgress sx={{ color: brand.primaryLight }} />
      </Box>
    );
  }

  if (user === null) {
    return (
      <Box
        sx={{
          minHeight: "100vh",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          bgcolor: NAVBAR_DEFAULTS.bg,
        }}
      >
        <Card sx={{ p: 4, width: 400, maxWidth: "90vw", textAlign: "center" }}>
          <MaterialSymbol icon="error" size={48} color={RAG_COLORS.red} />
          <Typography variant="h6" sx={{ mt: 2, mb: 1 }}>
            {t("setPassword.invalidLink.title")}
          </Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
            {t("setPassword.invalidLink.description")}
          </Typography>
          <Button
            variant="contained"
            onClick={() => navigate("/", { replace: true })}
          >
            {t("setPassword.goToLogin")}
          </Button>
        </Card>
      </Box>
    );
  }

  return (
    <Box
      sx={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        bgcolor: NAVBAR_DEFAULTS.bg,
      }}
    >
      <Card sx={{ p: 4, width: 400, maxWidth: "90vw" }}>
        <Box sx={{ textAlign: "center", mb: 3 }}>
          <MaterialSymbol icon="hub" size={48} color={brand.primary} />
          <Typography variant="h5" fontWeight={700} sx={{ mt: 1 }}>
            {t("setPassword.title")}
          </Typography>
          <Typography variant="body2" color="text.secondary">
            {user.display_name
              ? t("setPassword.welcomeUser", { name: user.display_name, email: user.email })
              : t("setPassword.welcomeGeneric", { email: user.email })}
          </Typography>
        </Box>

        {error && (
          <Alert severity="error" sx={{ mb: 2 }}>
            {error}
          </Alert>
        )}

        <form onSubmit={handleSubmit}>
          <TextField
            fullWidth
            label={t("setPassword.newPassword")}
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            sx={{ mb: 2 }}
            autoFocus
          />
          <TextField
            fullWidth
            label={t("setPassword.confirmPassword")}
            type="password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            required
            sx={{ mb: 3 }}
          />
          <Button
            fullWidth
            variant="contained"
            type="submit"
            disabled={loading}
            size="large"
          >
            {loading ? t("setPassword.submitting") : t("setPassword.button")}
          </Button>
        </form>
      </Card>
    </Box>
  );
}
