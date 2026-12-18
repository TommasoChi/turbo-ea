import Box from "@mui/material/Box";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import MenuItem from "@mui/material/MenuItem";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";
import { accessFromCrud, type CrudFlags } from "../mapping/resolveMapping";
import { ACCESS_TYPES, isRelationshipType, RELATIONSHIP_TYPES } from "../taxonomy/relationships";
import {
  ARCHIMATE_RELATIONSHIP_IDS,
  ARCHIMATE_RELATIONSHIPS,
  isArchimateRelationship,
} from "./catalogue";

/** The ArchiMate half of a relation type: its relationship and direction. */
interface ArchimateMapping {
  relationship: string | null;
  inverse: boolean;
  access?: string | null;
}

/**
 * The ArchiMate relationship a relation type is drawn as, and whether it runs
 * against the relation (from the target card type to the source one). The
 * helper text says which way it runs in the relation's own words; the switch
 * means nothing, and is disabled, until a relationship is chosen.
 */
export function ArchimateRelationshipControls({
  value,
  onChange,
  sourceLabel,
  targetLabel,
  verb,
  reverseVerb,
  disabled = false,
  native = false,
  applicationData = false,
}: {
  value: ArchimateMapping;
  onChange: (value: ArchimateMapping) => void;
  sourceLabel: string;
  targetLabel: string;
  verb: string;
  reverseVerb: string;
  disabled?: boolean;
  native?: boolean;
  applicationData?: boolean;
}) {
  const { t } = useTranslation(["admin", "common"]);
  const hintId = useId();
  const [flags, setFlags] = useState<CrudFlags>({ read: true });
  const { relationship } = value;
  const isAccess = relationship === (native ? "Access" : "access");
  const canonical = native && isAccess;
  const inverse = !!relationship && !canonical && value.inverse;
  const label = (id: string) => {
    if (native && isRelationshipType(id)) return t("relationships." + id, { ns: "archimate" });
    return !native && isArchimateRelationship(id) ? t(ARCHIMATE_RELATIONSHIPS[id].labelKey) : id;
  };

  const shownVerb = inverse ? reverseVerb : verb;
  const vars = {
    relationship: label(relationship ?? ""),
    from: inverse ? targetLabel : sourceLabel,
    to: inverse ? sourceLabel : targetLabel,
    verb: shownVerb,
  };
  return (
    <Box sx={{ mt: 2 }}>
      <RelationshipChoice
        disabled={disabled}
        native={native}
        relationship={relationship}
        inverse={inverse}
        label={label}
        onChange={onChange}
      />
      {isAccess && (
        <AccessFields
          disabled={disabled}
          native={native}
          value={value}
          onChange={onChange}
          flags={flags}
          setFlags={setFlags}
        />
      )}
      <FormControlLabel
        sx={{ mt: 1 }}
        control={
          <Switch
            checked={inverse}
            disabled={disabled || !relationship || canonical}
            onChange={(e) => onChange({ ...value, inverse: e.target.checked })}
            inputProps={{ "aria-describedby": hintId }}
          />
        }
        label={t(
          native ? "metamodel.relationsMapping.archimateReversed" : "metamodel.archimate.inverse",
        )}
      />
      <DirectionPreview
        hintId={hintId}
        value={value}
        native={native}
        flags={flags}
        applicationData={applicationData}
        vars={vars}
      />
    </Box>
  );
}

function RelationshipChoice({
  native,
  disabled,
  relationship,
  inverse,
  label,
  onChange,
}: {
  native: boolean;
  disabled: boolean;
  relationship: string | null;
  inverse: boolean;
  label: (id: string) => string;
  onChange: (value: ArchimateMapping) => void;
}) {
  const { t } = useTranslation("admin");
  const ids = native ? RELATIONSHIP_TYPES : ARCHIMATE_RELATIONSHIP_IDS;
  const unknown = relationship && !ids.some((id) => id === relationship) ? relationship : null;
  return (
    <TextField
      disabled={disabled}
      select
      fullWidth
      label={t(
        native ? "metamodel.relationsMapping.archimateType" : "metamodel.archimate.relationship",
      )}
      value={relationship ?? ""}
      onChange={(e) => {
        const next = e.target.value || null;
        // Clearing the relationship clears its direction with it.
        const enteringAccess = next === (native ? "Access" : "access");
        onChange({
          relationship: next,
          inverse: !!next && inverse && !(native && enteringAccess),
          ...(enteringAccess ? { access: "Access" } : {}),
        });
      }}
      SelectProps={{ displayEmpty: true }}
    >
      <MenuItem value="">
        <em>
          {t(native ? "metamodel.relationsMapping.archimateNone" : "metamodel.archimate.notMapped")}
        </em>
      </MenuItem>
      {ids.map((id) => (
        <MenuItem key={id} value={id}>
          {label(id)}
        </MenuItem>
      ))}
      {unknown && <MenuItem value={unknown}>{unknown}</MenuItem>}
    </TextField>
  );
}

function previewDirection(value: ArchimateMapping, native: boolean, flags: CrudFlags) {
  const { relationship, access } = value;
  const isAccess = relationship === (native ? "Access" : "access");
  const mode =
    access === "crud"
      ? accessFromCrud(flags)
      : (ACCESS_TYPES.find((item) => item === access) ?? "Access");
  const accessArrows = { Read: "←", ReadWrite: "↔", Write: "→", Access: native ? "—" : "→" };
  const normalArrow = relationship?.toLowerCase() === "association" ? "—" : "→";
  const arrow = isAccess ? accessArrows[mode] : normalArrow;
  return { arrow, mode, isAccess, canonical: native && isAccess };
}

function DirectionPreview({
  hintId,
  value,
  native,
  flags,
  applicationData,
  vars,
}: {
  hintId: string;
  value: ArchimateMapping;
  native: boolean;
  flags: CrudFlags;
  applicationData: boolean;
  vars: { relationship: string; from: string; to: string; verb: string };
}) {
  const { t } = useTranslation("admin");
  const { relationship } = value;
  const { arrow, mode, isAccess, canonical } = previewDirection(value, native, flags);
  const hint = !relationship
    ? t("metamodel.archimate.inverseNeedsRelationship")
    : vars.verb.trim()
      ? t("metamodel.archimate.direction", vars)
      : t("metamodel.archimate.directionNoVerb", vars);
  return (
    <>
      <Typography id={hintId} variant="caption" color="text.secondary" component="div">
        {hint}
      </Typography>
      {relationship && (
        <Box aria-live="polite">
          <Typography variant="body2">
            {vars.from} {arrow} {vars.to}
          </Typography>
          {isAccess && (
            <Typography variant="body2">{t("metamodel.archimate." + mode, vars)}</Typography>
          )}
          {canonical && (
            <Typography variant="caption" component="p">
              {t("metamodel.archimate.canonical")}
            </Typography>
          )}
          {relationship === "flow" && (
            <Typography variant="caption" component="p">
              {t("metamodel.archimate.flow")}
            </Typography>
          )}
        </Box>
      )}
      {!native && applicationData && (isAccess || relationship === "assignment") && (
        <Typography variant="caption" component="p">
          {t("metamodel.archimate.ownership")}
        </Typography>
      )}
    </>
  );
}

function AccessFields({
  disabled,
  native,
  value,
  onChange,
  flags,
  setFlags,
}: {
  disabled: boolean;
  native: boolean;
  value: ArchimateMapping;
  onChange: (value: ArchimateMapping) => void;
  flags: CrudFlags;
  setFlags: (flags: CrudFlags) => void;
}) {
  const { t } = useTranslation("admin");
  const access = value.access;
  return (
    <>
      <TextField
        disabled={disabled}
        fullWidth
        select
        sx={{ mt: 2 }}
        label={t("metamodel.relationsMapping.archimateAccess")}
        value={access ?? (native ? "" : "Access")}
        onChange={(event) => onChange({ ...value, access: event.target.value || null })}
      >
        {native && <MenuItem value="">{t("metamodel.relationsMapping.archimateNone")}</MenuItem>}
        {ACCESS_TYPES.map((item) => (
          <MenuItem key={item} value={item}>
            {t("access." + item, { ns: "archimate" })}
          </MenuItem>
        ))}
        <MenuItem value="crud">{t("metamodel.archimate.crud")}</MenuItem>
      </TextField>
      {access === "crud" && (
        <Box component="fieldset" sx={{ border: 0, p: 0, m: 0, mt: 1 }}>
          <Typography component="legend" variant="caption">
            {t("metamodel.archimate.simulation")}
          </Typography>
          {(["create", "read", "update", "delete"] as const).map((flag) => (
            <FormControlLabel
              key={flag}
              label={flag[0].toUpperCase()}
              control={
                <Checkbox
                  disabled={disabled}
                  checked={!!flags[flag]}
                  onChange={(_, checked) => setFlags({ ...flags, [flag]: checked })}
                />
              }
            />
          ))}
        </Box>
      )}
    </>
  );
}
