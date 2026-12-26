import { useEffect, useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import FormHelperText from "@mui/material/FormHelperText";
import IconButton from "@mui/material/IconButton";
import ListItemIcon from "@mui/material/ListItemIcon";
import ListItemText from "@mui/material/ListItemText";
import ListSubheader from "@mui/material/ListSubheader";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import Snackbar from "@mui/material/Snackbar";
import Typography from "@mui/material/Typography";
import { hasPermission } from "@/components/RequirePermission";
import { useAuthContext } from "@/hooks/AuthContext";
import { useMetamodel } from "@/hooks/useMetamodel";
import { useSubtypeLabel } from "@/hooks/useResolveLabel";
import type { AutomationAction, AutomationProblem, AutomationVocabulary, TagGroup } from "@/types";
import { ActionForm, type FormEnv } from "./actionForms";
import { ACTION_ICONS, CATEGORIES, defaultAction, ONCE_PER_RULE, ROLE_ACTIONS, SURVEY_SUBJECT } from "./actionModel";
import { focusField } from "./focusField";
import Glyph from "./Glyph";
import { problemText } from "./problemWords";
import { isUnder } from "./ruleModel";
import { summarizeAction, type SummaryLabels } from "./summary";

interface Props {
  actions: AutomationAction[];
  /** The new list, and the parts of the rule's server problems it makes stale (path prefixes; none for an addition). */
  onChange: (actions: AutomationAction[], touched: string[]) => void;
  vocabulary: AutomationVocabulary;
  labels: SummaryLabels;
  subjectType: string;
  triggerKind: string;
  tagGroups: TagGroup[];
  /** Every problem of the rule, the client's and the server's: each action shows the ones under its own path. */
  problems: AutomationProblem[];
  disabled?: boolean;
}

interface Removed {
  action: AutomationAction;
  index: number;
}

interface CardProps {
  action: AutomationAction;
  index: number;
  count: number;
  /** The problems under this action's own path. */
  problems: AutomationProblem[];
  authorable: boolean;
  canGrant: boolean;
  disabled: boolean;
  labels: SummaryLabels;
  onMove: (by: number) => void;
  onRemove: () => void;
  /** The action's form, shown when the caller may change the action. */
  children: ReactNode;
}

/** An action the caller cannot author is read-only: it can be taken out of the rule, never moved or changed. */
function Controls({ index, count, locked, onMove, onRemove }: Pick<CardProps, "index" | "count" | "onMove" | "onRemove"> & { locked: boolean }) {
  const { t } = useTranslation("automations");
  const n = index + 1;
  return (
    <>
      {!locked && (
        <>
          <IconButton size="small" aria-label={t("actions.moveUp", { n })} disabled={index === 0} onClick={() => onMove(-1)}>
            <Glyph icon="arrow_upward" size={18} />
          </IconButton>
          <IconButton size="small" aria-label={t("actions.moveDown", { n })} disabled={index === count - 1} onClick={() => onMove(1)}>
            <Glyph icon="arrow_downward" size={18} />
          </IconButton>
        </>
      )}
      <IconButton size="small" aria-label={t("actions.remove", { n })} onClick={onRemove}>
        <Glyph icon="delete" size={18} />
      </IconButton>
    </>
  );
}

/** Every problem of an action, in words, each one kept. */
function Problems({ problems, fieldNames }: { problems: AutomationProblem[]; fieldNames: Record<string, string> }) {
  const { t } = useTranslation("automations");
  return (
    <Box component="ul" sx={{ m: 0, mb: 1, pl: 2.5, color: "error.main" }}>
      {problems.map((p) => (
        <li key={`${p.code}:${p.path}`}>
          <Typography variant="body2" component="span">
            {problemText(t, p, fieldNames)}
          </Typography>
        </li>
      ))}
    </Box>
  );
}

/** One action: its name and controls, what is wrong with it, then its form (or, read-only, what it does and why it cannot be changed). */
function ActionCard({ action, index, count, problems, authorable, canGrant, disabled, labels, onMove, onRemove, children }: CardProps) {
  const { t, i18n } = useTranslation("automations");
  const name = t(`act.${action.kind}`, { defaultValue: t("act.generic") });
  const reason = ROLE_ACTIONS.includes(action.kind) && !canGrant ? "actions.lockedRole" : "actions.lockedUnavailable";
  return (
    <Box
      component="li"
      aria-label={t("actions.card", { n: index + 1, name })}
      data-problem-path={`actions[${index}]`}
      tabIndex={-1}
      sx={{ border: 1, borderColor: problems.length ? "error.main" : "divider", borderRadius: 1, p: 1.5, bgcolor: "background.paper" }}
    >
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, mb: 1 }}>
        <Box aria-hidden="true" sx={{ width: 28, height: 28, borderRadius: "50%", bgcolor: "action.selected", display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0 }}>
          <Glyph icon={ACTION_ICONS[action.kind] ?? "bolt"} size={16} />
        </Box>
        <Typography variant="subtitle2" component="h3" sx={{ flexGrow: 1 }}>
          {name}
        </Typography>
        {!disabled && <Controls index={index} count={count} locked={!authorable} onMove={onMove} onRemove={onRemove} />}
      </Box>
      {problems.length > 0 && <Problems problems={problems} fieldNames={labels.fieldNames} />}
      {authorable ? (
        children
      ) : (
        <Box sx={{ display: "flex", flexDirection: "column", gap: 0.5 }}>
          <Typography variant="body2">{summarizeAction(action, labels, i18n.language)}</Typography>
          <Typography variant="caption" color="text.secondary">
            {t(reason)}
          </Typography>
        </Box>
      )}
    </Box>
  );
}

/** The "Then" step: the rule's actions in the order they run, each a small form, and a menu to add more. */
export default function ActionsEditor({ actions, onChange, vocabulary, labels, subjectType, triggerKind, tagGroups, problems, disabled }: Props) {
  const { t } = useTranslation(["automations", "common"]);
  const { user } = useAuthContext();
  const { types, relationTypes } = useMetamodel();
  const subtypeLabel = useSubtypeLabel();
  const canGrant = hasPermission(user?.permissions, "automations.grant_roles");
  const canManageSurveys = hasPermission(user?.permissions, "surveys.manage");
  const [menu, setMenu] = useState<HTMLElement | null>(null);
  const [removed, setRemoved] = useState<Removed | null>(null);
  const [focusAt, setFocusAt] = useState<number | null>(null);
  const addButton = useRef<HTMLButtonElement>(null);
  const focusAdd = useRef(false);
  // A key that follows an action through every edit and move, so what a card shows is its own; it is never part of the action.
  const keys = useRef(new WeakMap<object, string>());
  const counter = useRef(0);
  const keyOf = (a: AutomationAction) => {
    let k = keys.current.get(a);
    if (!k) {
      k = `a${counter.current++}`;
      keys.current.set(a, k);
    }
    return k;
  };

  useEffect(() => {
    if (focusAt === null) return;
    focusField(`actions[${focusAt}]`);
    setFocusAt(null);
  }, [focusAt]);
  useEffect(() => {
    if (!focusAdd.current) return;
    focusAdd.current = false;
    addButton.current?.focus();
  });

  const type = types.find((k) => k.key === subjectType);
  const env: FormEnv = {
    vocabulary,
    labels,
    subjectType,
    triggerKind,
    tagGroups,
    roles: (type?.stakeholder_roles ?? []).map((r) => ({ key: r.key, label: labels.roleNames[r.key] ?? r.label })),
    hasHierarchy: !!type?.has_hierarchy,
    subtypes: (type?.subtypes ?? []).map((s) => ({ key: s.key, label: subtypeLabel(s) })),
    subtypesOf: (key) => (types.find((k) => k.key === key)?.subtypes ?? []).map((s) => ({ key: s.key, label: subtypeLabel(s) })),
    relations: relationTypes
      .filter((r) => r.source_type_key === subjectType || r.target_type_key === subjectType)
      .map((r) => {
        const other = r.source_type_key === subjectType ? r.target_type_key : r.source_type_key;
        return {
          key: r.key,
          otherType: other,
          label: t("actions.relationOption", { verb: labels.relationNames[r.key] ?? t("names.relation"), type: labels.typeNames[other] ?? t("list.unknownType") }),
        };
      }),
    disabled: !!disabled,
    problems,
  };

  const offered = vocabulary.actions.filter((a) => canGrant || !ROLE_ACTIONS.includes(a.kind));
  // A parent needs a hierarchy, a survey a schedule and `surveys.manage`; a stored action of either kind stays editable.
  const addable = offered.filter(
    (a) =>
      (a.kind !== "set_parent" || env.hasHierarchy) &&
      (a.kind !== "send_survey" || (triggerKind === "schedule" && canManageSurveys)) &&
      !(ONCE_PER_RULE.includes(a.kind) && actions.some((held) => held.kind === a.kind)),
  );
  const authorable = (kind: string) => offered.some((a) => a.kind === kind);
  const full = actions.length >= vocabulary.limits.max_actions;

  const edit = (i: number, next: AutomationAction) => {
    keys.current.set(next, keyOf(actions[i]));
    onChange(actions.map((a, j) => (j === i ? next : a)), [`actions[${i}]`]);
  };
  const move = (i: number, by: number) => {
    const next = [...actions];
    [next[i], next[i + by]] = [next[i + by], next[i]];
    onChange(next, ["actions"]);
  };
  const remove = (i: number) => {
    setRemoved({ action: actions[i], index: i });
    focusAdd.current = true;
    onChange(actions.filter((_, j) => j !== i), ["actions"]);
  };
  const add = (kind: string) => {
    setMenu(null);
    setFocusAt(actions.length);
    onChange([...actions, defaultAction(kind, subjectType === SURVEY_SUBJECT)], []);
  };
  const undo = () => {
    if (removed) {
      const at = Math.min(removed.index, actions.length);
      onChange([...actions.slice(0, at), removed.action, ...actions.slice(at)], ["actions"]);
    }
    setRemoved(null);
  };

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
      {actions.length === 0 && (
        <Typography variant="body2" color="text.secondary">
          {t("steps.noActions")}
        </Typography>
      )}
      {actions.length > 0 && (
        <Box component="ol" sx={{ listStyle: "none", m: 0, p: 0, display: "flex", flexDirection: "column", gap: 1.5 }}>
          {actions.map((action, i) => (
            <ActionCard
              key={keyOf(action)}
              action={action}
              index={i}
              count={actions.length}
              problems={problems.filter((p) => isUnder(p.path, `actions[${i}]`))}
              authorable={authorable(action.kind)}
              canGrant={canGrant}
              disabled={!!disabled}
              labels={labels}
              onMove={(by) => move(i, by)}
              onRemove={() => remove(i)}
            >
              <ActionForm action={action} onChange={(next) => edit(i, next)} env={env} path={`actions[${i}]`} />
            </ActionCard>
          ))}
        </Box>
      )}
      {!disabled && (
        <Box>
          <Button ref={addButton} variant="outlined" size="small" disabled={full} onClick={(e) => setMenu(e.currentTarget)} startIcon={<Glyph icon="add" />}>
            {t("actions.add")}
          </Button>
          {full && <FormHelperText>{t("problems.too_many_actions", { max: vocabulary.limits.max_actions })}</FormHelperText>}
        </Box>
      )}
      <Menu open={!!menu} anchorEl={menu} onClose={() => setMenu(null)} slotProps={{ list: { "aria-label": t("actions.menu"), dense: true }, paper: { sx: { maxHeight: 480, minWidth: 280 } } }}>
        {CATEGORIES.flatMap((cat) => {
          const kinds = addable.filter((a) => a.category === cat);
          return kinds.length
            ? [
                <ListSubheader key={`h-${cat}`}>{t(`actions.category.${cat}`)}</ListSubheader>,
                ...kinds.map((a) => (
                  <MenuItem key={a.kind} onClick={() => add(a.kind)}>
                    <ListItemIcon>
                      <Glyph icon={ACTION_ICONS[a.kind] ?? "bolt"} />
                    </ListItemIcon>
                    <ListItemText primary={t(`act.${a.kind}`, { defaultValue: t("act.generic") })} />
                  </MenuItem>
                )),
              ]
            : [];
        })}
      </Menu>
      <Snackbar
        open={!!removed}
        autoHideDuration={12000}
        onClose={(_e, reason) => reason !== "clickaway" && setRemoved(null)}
        message={t("actions.removed")}
        action={
          <Button color="inherit" size="small" onClick={undo}>
            {t("common:actions.undo")}
          </Button>
        }
      />
    </Box>
  );
}
