import { useState, useCallback, useEffect, useMemo, useRef } from "react";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import Button from "@mui/material/Button";
import Autocomplete from "@mui/material/Autocomplete";
import TextField from "@mui/material/TextField";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import Alert from "@mui/material/Alert";
import IconButton from "@mui/material/IconButton";
import List from "@mui/material/List";
import ListItem from "@mui/material/ListItem";
import ListItemText from "@mui/material/ListItemText";
import MuiCard from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import Divider from "@mui/material/Divider";
import Chip from "@mui/material/Chip";
import Tooltip from "@mui/material/Tooltip";
import { useTranslation } from "react-i18next";
import MaterialSymbol from "@/components/MaterialSymbol";
import StakeholderHoverCard from "@/components/StakeholderHoverCard";
import HelpTip from "@/components/HelpTip";
import LinkifiedText from "@/components/LinkifiedText";
import { useTypeDescription, useTypeLabel } from "@/hooks/useResolveLabel";
import { useAuth } from "@/hooks/useAuth";
import { focusFirstControl, useEditRequest, type EditRequest } from "@/hooks/useEditRequest";
import { api } from "@/api/client";
import { useApiQuery } from "@/hooks/useApiQuery";
import type { Card, DataQualityRequiredRole, StakeholderRef, StakeholderRoleDef, User, InheritedStakeholderRole, StakeholderCandidate } from "@/types";

// Loose email check — server-side EmailStr is authoritative; this just decides
// whether to surface the "Invite this email" sentinel in the dropdown.
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

type UserOption = { kind: "user"; user: User };
type InviteOption = { kind: "invite"; email: string };
type PickerOption = UserOption | InviteOption;

function StakeholdersTab({
  card,
  onRefresh,
  canManageStakeholders = true,
  addOn,
  inheritedRoles = [],
  missingRoles = [],
}: {
  card: Card;
  onRefresh: () => void;
  canManageStakeholders?: boolean;
  /** A data-quality jump: open the add form (for a user who may manage). */
  addOn?: EditRequest;
  inheritedRoles?: InheritedStakeholderRole[];
  missingRoles?: DataQualityRequiredRole[];
}) {
  const { t } = useTranslation(["cards", "common"]);
  const roleLabel = useTypeLabel();
  const roleDescription = useTypeDescription();
  const { user: currentUser } = useAuth();

  const [subs, setSubs] = useState<StakeholderRef[]>([]);
  const [roles, setRoles] = useState<StakeholderRoleDef[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [addOpen, setAddOpen] = useState(false);
  const [addRole, setAddRole] = useState<StakeholderRoleDef | null>(null);
  const [addUser, setAddUser] = useState<UserOption | null>(null);
  const [userQuery, setUserQuery] = useState("");
  const [replacing, setReplacing] = useState<StakeholderRef | null>(null);
  const [replacement, setReplacement] = useState<StakeholderCandidate | null>(null);
  const [replacementSaving, setReplacementSaving] = useState(false);
  const replacementSavingRef = useRef(false);
  const [mutationError, setMutationError] = useState("");
  const eligibleUsers = useApiQuery<StakeholderCandidate[]>(replacing ? "/users?eligible_for_stakeholder=true" : null);
  const mutationMessage = (error: unknown) => {
    if (error && typeof error === "object" && "detail" in error) {
      const detail = error.detail;
      if (detail && typeof detail === "object" && "code" in detail && detail.code === "required_stakeholder_last_holder") {
        return t("stakeholders.requiredLastHolder");
      }
    }
    return error instanceof Error ? error.message : t("common:errors.generic");
  };
  const replaceHolder = async () => {
    if (!replacing || !replacement || replacementSavingRef.current) return;
    replacementSavingRef.current = true;
    setReplacementSaving(true);
    setMutationError("");
    try {
      await api.post(`/stakeholders/${replacing.id}/replace`, { user_id: replacement.id });
      load();
      onRefresh();
      setReplacing(null);
      setReplacement(null);
    } catch (error) {
      setMutationError(mutationMessage(error));
    } finally {
      replacementSavingRef.current = false;
      setReplacementSaving(false);
    }
  };

  // A data-quality jump opens the add form and focuses its role picker, which
  // also scrolls the form (rendered below every role's list) into view.
  const addCardRef = useRef<HTMLDivElement>(null);
  const [focusAdd, setFocusAdd] = useState(false);
  useEditRequest(addOn, canManageStakeholders, () => {
    setAddOpen(true);
    setFocusAdd(true);
  });
  useEffect(() => {
    if (!focusAdd) return;
    focusFirstControl(addCardRef.current);
    setFocusAdd(false);
  }, [focusAdd]);

  // Inline invite-new-user form (revealed when the user picks the "Invite ..." row).
  // ``inviteMode`` is the visibility flag; ``inviteEmail`` is the field value
  // (which may legitimately be empty while the user is still typing).
  const [inviteMode, setInviteMode] = useState(false);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteDisplayName, setInviteDisplayName] = useState("");
  const [inviteSendEmail, setInviteSendEmail] = useState(false);
  const [inviteSubmitting, setInviteSubmitting] = useState(false);
  const [inviteFeedback, setInviteFeedback] = useState<
    { kind: "info" | "warning" | "error"; message: string } | null
  >(null);

  const canInvite = !!(
    currentUser?.permissions?.["*"] ||
    currentUser?.permissions?.["users.invite"] ||
    currentUser?.permissions?.["admin.users"]
  );

  const load = useCallback(() => {
    api.get<StakeholderRef[]>(`/cards/${card.id}/stakeholders`).then(setSubs).catch(() => {});
  }, [card.id]);

  useEffect(() => {
    load();
    api
      .get<StakeholderRoleDef[]>(`/stakeholder-roles?type_key=${card.type}`)
      .then(setRoles)
      .catch(() => {});
    api.get<User[]>("/users").then(setUsers).catch(() => {});
  }, [load, card.type]);

  const resetAddForm = useCallback(() => {
    setAddOpen(false);
    setAddRole(null);
    setAddUser(null);
    setUserQuery("");
    setInviteMode(false);
    setInviteEmail("");
    setInviteDisplayName("");
    setInviteSendEmail(false);
    setInviteFeedback(null);
    setInviteSubmitting(false);
  }, []);

  // Users already assigned to the currently-selected role — hidden from the
  // picker so we don't render duplicates that would just 409 on add.
  const alreadyAssignedUserIds = useMemo(() => {
    if (!addRole) return new Set<string>();
    return new Set(subs.filter((s) => s.role === addRole.key).map((s) => s.user_id));
  }, [addRole, subs]);

  const userOptions: UserOption[] = useMemo(
    () =>
      users
        .filter((u) => u.is_active && !alreadyAssignedUserIds.has(u.id))
        .map((u) => ({ kind: "user" as const, user: u })),
    [users, alreadyAssignedUserIds]
  );

  const handleAdd = async () => {
    if (!addRole || !addUser) return;
    try {
      await api.post(`/cards/${card.id}/stakeholders`, {
        user_id: addUser.user.id,
        role: addRole.key,
      });
      load();
      onRefresh();
      resetAddForm();
    } catch {
      /* silently ignore duplicates */
    }
  };

  const handleInviteAndAdd = async () => {
    if (!addRole || !EMAIL_RE.test(inviteEmail) || !inviteDisplayName.trim()) return;
    setInviteSubmitting(true);
    setInviteFeedback(null);
    try {
      const created = await api.post<{
        id: string;
        email: string;
        email_sent?: boolean;
        email_error?: string;
      }>("/users", {
        email: inviteEmail,
        display_name: inviteDisplayName.trim(),
        // No role: the server applies the admin-configured default role.
        send_email: inviteSendEmail,
      });
      await api.post(`/cards/${card.id}/stakeholders`, {
        user_id: created.id,
        role: addRole.key,
      });
      // Refresh the users list so the new user shows up immediately if the
      // admin reopens the picker.
      api.get<User[]>("/users").then(setUsers).catch(() => {});
      load();
      onRefresh();
      // If an invite email was requested but couldn't be sent, keep the form
      // open with a warning. Otherwise the account is created (password-less
      // users set their password via «Forgot password» on the login page).
      if (inviteSendEmail && created.email_error) {
        setInviteFeedback({ kind: "warning", message: created.email_error });
        setInviteSubmitting(false);
        return;
      }
      resetAddForm();
    } catch (e: unknown) {
      const detail =
        (e && typeof e === "object" && "detail" in e && (e as { detail?: string }).detail) ||
        t("stakeholders.inviteFailed");
      setInviteFeedback({ kind: "error", message: String(detail) });
      setInviteSubmitting(false);
    }
  };

  // Group displayed stakeholders by role, in the order the admin set. Passive
  // roles (those not counting toward data quality: Observer by default) follow
  // the owners under their own heading, so watching a card never reads as
  // owning it (#1439).
  const grouped = roles.map((role) => ({
    role,
    items: subs.filter((s) => s.role === role.key),
  }));
  const owning = grouped.filter(({ role }) => role.counts_for_quality !== false);
  const following = grouped.filter(({ role }) => role.counts_for_quality === false);

  const renderRole = (
    role: StakeholderRoleDef,
    items: StakeholderRef[],
    passive: boolean,
  ) => (
        <MuiCard
          key={role.key}
          // `color` is null for a role with no definition row (the legacy
          // card_types mirror and the hardcoded defaults carry none), so the
          // accent is omitted rather than invented — matching how the survey
          // builder renders the same payload. Spread, not interpolated: a bare
          // `4px solid undefined` is invalid CSS.
          variant={passive ? "outlined" : undefined}
          data-testid={`stakeholder-role-${role.key}`}
          sx={{
            mb: passive ? 1 : 2,
            ...(role.color ? { borderLeft: `4px solid ${role.color}` } : {}),
          }}
        >
          <CardContent sx={passive ? { py: 1, "&:last-child": { pb: 1 } } : undefined}>
            <Box sx={{ display: "flex", alignItems: "center", gap: 1, mb: 0.5 }}>
              {role.color && (
                <Box
                  data-testid={`stakeholder-role-color-${role.key}`}
                  sx={{
                    width: 10,
                    height: 10,
                    borderRadius: "50%",
                    bgcolor: role.color,
                    flexShrink: 0,
                  }}
                />
              )}
              <Typography variant="subtitle2" fontWeight={600}>
                {roleLabel(role)}
                {/* A required role (#1527) is marked like a required field. */}
                {role.is_required && (
                  <Tooltip title={t("common:labels.required")}>
                    <Box
                      component="span"
                      data-testid={`stakeholder-role-required-${role.key}`}
                      sx={{ color: "error.main", ml: 0.25 }}
                    >
                      *
                    </Box>
                  </Tooltip>
                )}
                <HelpTip text={roleDescription(role)} />
              </Typography>
              {role.is_required && (!items.length || missingRoles.some((missing) => missing.key === role.key)) && (
                <Chip
                  size="small"
                  color="warning"
                  variant="outlined"
                  data-testid={`stakeholder-role-missing-${role.key}`}
                  label={t("common:labels.required")}
                  sx={{ height: 20, fontSize: "0.65rem" }}
                />
              )}
            </Box>
            {items.length === 0 ? (
              // A passive role nobody holds is just its title: "No observer
              // assigned" is not a gap to fill — unless the type requires it.
              (!passive || role.is_required) && (
                <Typography variant="body2" color="text.secondary">
                  {t("stakeholders.noneAssigned", {
                    role: roleLabel(role).toLowerCase(),
                  })}
                </Typography>
              )
            ) : (
              <List dense disablePadding>
                {items.map((s) => (
                  <ListItem
                    key={s.id}
                    secondaryAction={
                      canManageStakeholders ? (
                        <Box sx={{ display: "flex" }}>
                        <IconButton
                          size="small"
                          aria-label={t("stakeholders.replaceHolder", { name: s.user_display_name || s.user_email })}
                          disabled={replacementSaving}
                          onClick={() => { setReplacing(s); setReplacement(null); setMutationError(""); }}
                        >
                          <MaterialSymbol icon="swap_horiz" size={16} />
                        </IconButton>
                        <IconButton
                          size="small"
                          aria-label={t("stakeholders.removeHolder", { name: s.user_display_name || s.user_email })}
                          disabled={replacementSaving}
                          onClick={async () => {
                            setMutationError("");
                            try {
                              await api.delete(`/stakeholders/${s.id}`);
                              load();
                              onRefresh();
                            } catch (error) {
                              setMutationError(mutationMessage(error));
                            }
                          }}
                        >
                          <MaterialSymbol icon="close" size={16} />
                        </IconButton>
                        </Box>
                      ) : undefined
                    }
                  >
                    <MaterialSymbol icon="person" size={20} />
                    <StakeholderHoverCard
                      userId={s.user_id}
                      userName={s.user_display_name || s.user_email || ""}
                      display="block"
                    >
                      <ListItemText
                        primary={s.user_display_name || s.user_email}
                        secondary={s.user_display_name ? s.user_email : undefined}
                        sx={{ ml: 1 }}
                        slotProps={{ secondary: { sx: { fontSize: "0.75rem" } } }}
                      />
                    </StakeholderHoverCard>
                  </ListItem>
                ))}
              </List>
            )}
          </CardContent>
        </MuiCard>
      );

  return (
    <Box>
      {mutationError && <Alert severity="error" sx={{ mb: 2 }}>{mutationError}</Alert>}
      {canManageStakeholders && (
        <Box sx={{ display: "flex", justifyContent: "flex-end", mb: 2 }}>
          <Button
            size="small"
            variant="outlined"
            startIcon={<MaterialSymbol icon="person_add" size={16} />}
            onClick={() => setAddOpen(true)}
          >
            {t("stakeholders.add")}
          </Button>
        </Box>
      )}
      {owning.map(({ role, items }) => renderRole(role, items, false))}
      {following.length > 0 && (
        <Box data-testid="stakeholders-following" sx={{ mt: owning.length ? 3 : 0 }}>
          {owning.length > 0 && <Divider sx={{ mb: 1.5 }} />}
          <Typography
            variant="overline"
            color="text.secondary"
            component="h3"
            sx={{ display: "flex", alignItems: "center", lineHeight: 2 }}
          >
            {t("stakeholders.followingHeading")}
            <HelpTip text={t("stakeholders.followingHelp")} />
          </Typography>
          {following.map(({ role, items }) => renderRole(role, items, true))}
        </Box>
      )}
      {replacing && canManageStakeholders && (
        <MuiCard sx={{ mb: 2 }}>
          <CardContent>
            <Typography variant="subtitle2" sx={{ mb: 1.5 }}>
              {t("stakeholders.replaceHolder", { name: replacing.user_display_name || replacing.user_email })}
            </Typography>
            {eligibleUsers.error && <Alert severity="error" action={<Button onClick={eligibleUsers.refetch}>{t("common:actions.retry")}</Button>}>{t("create.stakeholderUsersFailed")}</Alert>}
            <Autocomplete
              options={eligibleUsers.data ?? []}
              value={replacement}
              onChange={(_, person) => setReplacement(person)}
              getOptionLabel={(person) => person.display_name}
              isOptionEqualToValue={(a, b) => a.id === b.id}
              loading={eligibleUsers.loading}
              disabled={replacementSaving}
              renderInput={(params) => <TextField {...params} label={t("stakeholders.user")} />}
            />
            <Box sx={{ display: "flex", gap: 1, mt: 2 }}>
              <Button variant="contained" disabled={!replacement || eligibleUsers.loading || !!eligibleUsers.error || replacementSaving} onClick={() => void replaceHolder()}>{t("stakeholders.replace")}</Button>
              <Button disabled={replacementSaving} onClick={() => { setReplacing(null); setReplacement(null); }}>{t("common:actions.cancel")}</Button>
            </Box>
          </CardContent>
        </MuiCard>
      )}
      {inheritedRoles.length > 0 && (
        <MuiCard sx={{ mb: 2 }}>
          <CardContent>
            <Typography variant="subtitle2">{t("stakeholders.inherited")}</Typography>
            {inheritedRoles.map((entry) => {
              const role = roles.find((item) => item.key === entry.role_key);
              return (
                <Box key={entry.role_key} sx={{ mt: 1 }}>
                  {role && <Typography variant="body2">{roleLabel(role)}</Typography>}
                  <Typography variant="body2" color="text.secondary">
                    {entry.source_kind === "visible" && entry.holder && entry.path
                      ? t("stakeholders.inheritedVisible", {
                          holder: entry.holder.display_name,
                          path: entry.path.map((part) => part.name).join(" → "),
                        })
                      : t("stakeholders.inheritedGeneric")}
                  </Typography>
                </Box>
              );
            })}
          </CardContent>
        </MuiCard>
      )}
      {/* Add stakeholder inline */}
      {addOpen && (
        <MuiCard
          ref={addCardRef}
          data-testid="stakeholder-add-form"
          sx={{ mb: 2, border: "1px solid", borderColor: "primary.main" }}
        >
          <CardContent>
            <Typography variant="subtitle2" fontWeight={600} sx={{ mb: 1.5 }}>
              {t("stakeholders.add")}
            </Typography>
            <Box sx={{ display: "flex", gap: 2, alignItems: "flex-start", flexWrap: "wrap" }}>
              <Autocomplete<StakeholderRoleDef, false, false, false>
                size="small"
                sx={{ minWidth: 200 }}
                options={roles}
                value={addRole}
                onChange={(_, next) => {
                  setAddRole(next);
                  // Clearing or changing the role invalidates the user selection
                  // (since "already assigned" filtering is role-scoped) and the
                  // invite-in-progress form.
                  setAddUser(null);
                  setInviteMode(false);
                  setInviteEmail("");
                  setInviteFeedback(null);
                }}
                getOptionLabel={(o) => roleLabel(o)}
                isOptionEqualToValue={(a, b) => a.key === b.key}
                renderOption={(props, option) => {
                  const description = roleDescription(option);
                  return (
                    <li {...props} key={option.key}>
                      <Box sx={{ display: "flex", flexDirection: "column", py: 0.25 }}>
                        <Typography variant="body2">{roleLabel(option)}</Typography>
                        {description && (
                          <Typography
                            variant="caption"
                            color="text.secondary"
                            sx={{ whiteSpace: "pre-wrap" }}
                          >
                            <LinkifiedText text={description} />
                          </Typography>
                        )}
                      </Box>
                    </li>
                  );
                }}
                renderInput={(params) => (
                  <TextField {...params} label={t("stakeholders.role")} />
                )}
              />
              <Autocomplete<PickerOption, false, false, false>
                size="small"
                sx={{ minWidth: 320, flex: 1 }}
                options={userOptions}
                value={addUser}
                inputValue={userQuery}
                onInputChange={(_, q, reason) => {
                  if (reason !== "reset") setUserQuery(q);
                }}
                onChange={(_, next) => {
                  if (!next) {
                    setAddUser(null);
                    return;
                  }
                  if (next.kind === "invite") {
                    setAddUser(null);
                    setInviteMode(true);
                    setInviteEmail(next.email);
                    setInviteDisplayName("");
                    setInviteSendEmail(false);
                    setInviteFeedback(null);
                  } else {
                    setAddUser(next);
                    setInviteMode(false);
                  }
                }}
                getOptionLabel={(o) => (o.kind === "user" ? o.user.display_name : "")}
                isOptionEqualToValue={(a, b) =>
                  a.kind === "user" && b.kind === "user" && a.user.id === b.user.id
                }
                filterOptions={(opts, { inputValue }) => {
                  const q = inputValue.trim().toLowerCase();
                  const matches = q
                    ? opts.filter((o) => {
                        if (o.kind !== "user") return false;
                        return (
                          (o.user.display_name || "").toLowerCase().includes(q) ||
                          (o.user.email || "").toLowerCase().includes(q)
                        );
                      })
                    : opts;
                  // Always surface an "Invite a new user…" row at the bottom of
                  // the dropdown for accounts that can invite — discoverability
                  // matters more than purity. If the typed text already looks
                  // like an email, prefill it so one click skips straight to
                  // the form. If an existing user has that exact email, skip
                  // the sentinel (it'd just be a duplicate row).
                  if (
                    canInvite &&
                    !opts.some((o) => o.kind === "user" && o.user.email?.toLowerCase() === q)
                  ) {
                    const prefill = EMAIL_RE.test(q) ? q : "";
                    return [...matches, { kind: "invite", email: prefill } as InviteOption];
                  }
                  return matches;
                }}
                renderOption={(props, option) => {
                  if (option.kind === "invite") {
                    return (
                      <li {...props} key="invite-new-user">
                        <Box
                          sx={{
                            display: "flex",
                            alignItems: "center",
                            gap: 1,
                            color: "primary.main",
                          }}
                        >
                          <MaterialSymbol icon="person_add" size={18} />
                          <Typography variant="body2">
                            {option.email
                              ? t("stakeholders.inviteOption", { email: option.email })
                              : t("stakeholders.inviteNewUser")}
                          </Typography>
                        </Box>
                      </li>
                    );
                  }
                  return (
                    <li {...props} key={option.user.id}>
                      <Box sx={{ display: "flex", flexDirection: "column", py: 0.25 }}>
                        <Typography variant="body2">{option.user.display_name}</Typography>
                        <Typography variant="caption" color="text.secondary">
                          {option.user.email}
                        </Typography>
                      </Box>
                    </li>
                  );
                }}
                renderInput={(params) => (
                  <TextField
                    {...params}
                    label={t("stakeholders.user")}
                    placeholder={t("stakeholders.userPlaceholder")}
                  />
                )}
                noOptionsText={t("stakeholders.userPlaceholder")}
                disabled={!addRole}
              />
            </Box>

            {/* Invite-new-user inline form, revealed when the user picks "Invite ..." */}
            {inviteMode && (
              <Box
                sx={{
                  mt: 2,
                  pt: 2,
                  borderTop: "1px dashed",
                  borderColor: "divider",
                  display: "flex",
                  flexDirection: "column",
                  gap: 1.5,
                }}
              >
                <Typography variant="subtitle2" fontWeight={600}>
                  {t("stakeholders.inviteFormTitle")}
                </Typography>
                <Box sx={{ display: "flex", gap: 2, flexWrap: "wrap" }}>
                  <TextField
                    size="small"
                    label={t("stakeholders.inviteEmail")}
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                    sx={{ minWidth: 240, flex: 1 }}
                  />
                  <TextField
                    size="small"
                    label={t("stakeholders.inviteDisplayName")}
                    value={inviteDisplayName}
                    onChange={(e) => setInviteDisplayName(e.target.value)}
                    required
                    autoFocus
                    sx={{ minWidth: 240, flex: 1 }}
                  />
                </Box>
                <FormControlLabel
                  control={
                    <Checkbox
                      size="small"
                      checked={inviteSendEmail}
                      onChange={(e) => setInviteSendEmail(e.target.checked)}
                    />
                  }
                  label={t("stakeholders.inviteSendEmail")}
                />
                {inviteFeedback && (
                  <Alert
                    severity={inviteFeedback.kind === "info" ? "info" : inviteFeedback.kind}
                    sx={{ py: 0 }}
                  >
                    {inviteFeedback.message}
                  </Alert>
                )}
              </Box>
            )}

            <Box sx={{ display: "flex", gap: 1, mt: 2 }}>
              {inviteMode ? (
                <Button
                  size="small"
                  variant="contained"
                  onClick={handleInviteAndAdd}
                  disabled={
                    inviteSubmitting ||
                    !addRole ||
                    !inviteDisplayName.trim() ||
                    !EMAIL_RE.test(inviteEmail)
                  }
                >
                  {t("stakeholders.inviteAndAdd")}
                </Button>
              ) : (
                <Button
                  size="small"
                  variant="contained"
                  onClick={handleAdd}
                  disabled={!addRole || !addUser}
                >
                  {t("common:actions.add")}
                </Button>
              )}
              <Button size="small" onClick={resetAddForm}>
                {t("common:actions.cancel")}
              </Button>
            </Box>
          </CardContent>
        </MuiCard>
      )}
    </Box>
  );
}

export default StakeholdersTab;
