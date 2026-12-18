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
import { fromCron, nextRun, toCron, type ScheduleForm } from "./schedule";

interface Props {
  /** The five-field cron expression; times are UTC. */
  value: string;
  onChange: (cron: string) => void;
  disabled?: boolean;
}

const EVERY: ScheduleForm["every"][] = ["hour", "day", "week", "month", "quarter"];
const FORM_DEFAULTS: ScheduleForm = { every: "day", minute: 0, hour: 6, weekday: 1, day: 1 };

/** The time, in UTC, a run lands on: shown beside the local one because the server schedules in UTC. */
const utcTime = (d: Date, locale: string) => {
  const options: Intl.DateTimeFormatOptions = { hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: "UTC" };
  try {
    return new Intl.DateTimeFormat(locale, options).format(d);
  } catch {
    return new Intl.DateTimeFormat("en", options).format(d);
  }
};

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
export default function SchedulePicker({ value, onChange, disabled }: Props) {
  const { t, i18n } = useTranslation("automations");
  const form = fromCron(value);
  const [advancedOn, setAdvanced] = useState(form === null);
  // An expression the form cannot show has nowhere else to be edited.
  const advanced = advancedOn || form === null;
  const current = form ?? FORM_DEFAULTS;
  const set = (patch: Partial<ScheduleForm>) => onChange(toCron({ ...current, ...patch }));
  const weekday = (i: number) => {
    // 2023-01-01 was a Sunday.
    const date = new Date(Date.UTC(2023, 0, 1 + i));
    try {
      return new Intl.DateTimeFormat(i18n.language, { weekday: "long", timeZone: "UTC" }).format(date);
    } catch {
      return new Intl.DateTimeFormat("en", { weekday: "long", timeZone: "UTC" }).format(date);
    }
  };

  return (
    <Box data-problem-path="trigger.cron" sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
      {advanced ? (
        <TextField
          size="small"
          label={t("schedule.cron")}
          value={value}
          disabled={disabled}
          error={nextRun(value, new Date()) === null}
          helperText={t("schedule.cronHelp")}
          onChange={(e) => onChange(e.target.value)}
        />
      ) : (
        <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap" }}>
          <TextField select size="small" label={t("schedule.every")} value={current.every} disabled={disabled} onChange={(e) => set({ every: e.target.value as ScheduleForm["every"] })} sx={{ minWidth: 140 }}>
            {EVERY.map((e) => (
              <MenuItem key={e} value={e}>
                {t(`schedule.everyOption.${e}`)}
              </MenuItem>
            ))}
          </TextField>
          {current.every === "week" && (
            <TextField select size="small" label={t("schedule.weekday")} value={current.weekday} disabled={disabled} onChange={(e) => set({ weekday: Number(e.target.value) })} sx={{ minWidth: 150 }}>
              {[1, 2, 3, 4, 5, 6, 0].map((d) => (
                <MenuItem key={d} value={d}>
                  {weekday(d)}
                </MenuItem>
              ))}
            </TextField>
          )}
          {(current.every === "month" || current.every === "quarter") && (
            <NumberField integer min={1} max={28} label={t("schedule.day")} value={current.day} disabled={disabled} onChange={(n) => n !== "" && set({ day: n })} />
          )}
          {current.every !== "hour" && (
            <NumberField integer min={0} max={23} label={t("schedule.hour")} value={current.hour} disabled={disabled} onChange={(n) => n !== "" && set({ hour: n })} />
          )}
          <NumberField integer min={0} max={59} label={t("schedule.minute")} value={current.minute} disabled={disabled} onChange={(n) => n !== "" && set({ minute: n })} />
        </Box>
      )}
      {value.trim() && <NextRun cron={value} />}
      <FormControlLabel
        control={<Switch size="small" checked={advanced} disabled={disabled || form === null} onChange={(_e, on) => setAdvanced(on)} slotProps={{ input: { role: "switch" } }} />}
        label={t("schedule.advanced")}
      />
    </Box>
  );
}
