import { useState } from "react";
import { useTranslation } from "react-i18next";
import Box from "@mui/material/Box";
import FormControlLabel from "@mui/material/FormControlLabel";
import MenuItem from "@mui/material/MenuItem";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useDateFormat } from "@/hooks/useDateFormat";
import NumberField from "./NumberField";
import { FORM_DEFAULTS, fromCron, nextRun, toCron, type ScheduleForm } from "./schedule";
import { intl } from "./summary";

interface Props {
  /** The five-field cron expression; times are UTC. */
  value: string;
  onChange: (cron: string) => void;
  disabled?: boolean;
  /** The server refuses more than one run a day for this rule. */
  atMostDaily?: boolean;
}

const EVERY: ScheduleForm["every"][] = ["hour", "day", "week", "month", "quarter"];

/** The time, in UTC, a run lands on: shown beside the local one because the server schedules in UTC. */
const utcTime = (d: Date, locale: string) =>
  intl(locale, { hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: "UTC" }, d);

function NextRun({ cron }: { cron: string }) {
  const { t, i18n } = useTranslation("automations");
  const { formatDateTime } = useDateFormat();
  const next = nextRun(cron, new Date());
  if (!next) {
    return (
      <Typography variant="body2" color="error" role="alert">
        {t("schedule.invalid")}
      </Typography>
    );
  }
  return (
    <Typography variant="body2" color="text.secondary">
      {t("schedule.next", { local: formatDateTime(next), utc: utcTime(next, i18n.language) })}
    </Typography>
  );
}

/** The schedule a person describes in words, or as the raw expression behind an Advanced switch. */
export default function SchedulePicker({ value, onChange, disabled, atMostDaily }: Props) {
  const { t, i18n } = useTranslation("automations");
  const form = fromCron(value);
  const [advancedOn, setAdvanced] = useState(form === null);
  // An expression the form cannot show has nowhere else to be edited.
  const advanced = advancedOn || form === null;
  const current = form ?? FORM_DEFAULTS;
  const set = (patch: Partial<ScheduleForm>) => onChange(toCron({ ...current, ...patch }));
  // 2023-01-01 was a Sunday.
  const weekday = (i: number) => intl(i18n.language, { weekday: "long", timeZone: "UTC" }, new Date(Date.UTC(2023, 0, 1 + i)));

  return (
    <Box data-problem-path="trigger.cron" sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
      {advanced ? (
        <TextField
          label={t("schedule.cron")}
          value={value}
          disabled={disabled}
          error={nextRun(value, new Date()) === null}
          helperText={t("schedule.cronHelp")}
          onChange={(e) => onChange(e.target.value)}
        />
      ) : (
        <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap" }}>
          <TextField select label={t("schedule.every")} value={current.every} disabled={disabled} onChange={(e) => set({ every: e.target.value as ScheduleForm["every"] })} sx={{ minWidth: 140 }}>
            {/* A stored hourly schedule stays shown. */}
            {EVERY.filter((e) => e !== "hour" || !atMostDaily || current.every === "hour").map((e) => (
              <MenuItem key={e} value={e}>
                {t(`schedule.everyOption.${e}`)}
              </MenuItem>
            ))}
          </TextField>
          {current.every === "week" && (
            <TextField select label={t("schedule.weekday")} value={current.weekday} disabled={disabled} onChange={(e) => set({ weekday: Number(e.target.value) })} sx={{ minWidth: 150 }}>
              {[1, 2, 3, 4, 5, 6, 0].map((d) => (
                <MenuItem key={d} value={d}>
                  {weekday(d)}
                </MenuItem>
              ))}
            </TextField>
          )}
          {(current.every === "month" || current.every === "quarter") && (
            <NumberField restoreOnBlur integer min={1} max={28} label={t("schedule.day")} value={current.day} disabled={disabled} onChange={(n) => n !== "" && set({ day: n })} />
          )}
          {current.every !== "hour" && (
            <NumberField restoreOnBlur integer min={0} max={23} label={t("schedule.hour")} value={current.hour} disabled={disabled} onChange={(n) => n !== "" && set({ hour: n })} />
          )}
          <NumberField restoreOnBlur integer min={0} max={59} label={t("schedule.minute")} value={current.minute} disabled={disabled} onChange={(n) => n !== "" && set({ minute: n })} />
        </Box>
      )}
      {value.trim() && <NextRun cron={value} />}
      <FormControlLabel
        control={<Switch checked={advanced} disabled={disabled || form === null} onChange={(_e, on) => setAdvanced(on)} slotProps={{ input: { role: "switch" } }} />}
        label={t("schedule.advanced")}
      />
    </Box>
  );
}
