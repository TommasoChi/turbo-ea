/**
 * Shared multi-select user picker — an MUI Autocomplete with chips over
 * `GET /users` (the least-privilege lite payload for non-admins), browse-on-open
 * with client-side filtering. Generalizes the owner/signatory picker pattern
 * used across the app (SignatureRequestDialog, MitigationTaskDialog, …) into a
 * reusable component; also exposed to UI extensions on `window.TurboEA.sdk`
 * (SDK 1.8) so they never hand-roll a weaker user picker.
 *
 * The user list is cached module-wide with an inflight-promise guard so several
 * pickers mounting in the same tick share one request.
 */

import Autocomplete from "@mui/material/Autocomplete";
import Chip from "@mui/material/Chip";
import ListItemText from "@mui/material/ListItemText";
import TextField from "@mui/material/TextField";
import { useEffect, useMemo, useState } from "react";

import { api } from "@/api/client";

export interface UserOption {
  id: string;
  display_name: string;
  email: string | null;
}

let _cache: UserOption[] | null = null;
let _inflight: Promise<UserOption[]> | null = null;

/**
 * The cached user list. Shared with other user pickers (the decision people
 * field) so every picker on a page rides one request and one cache.
 */
export function fetchUserOptions(): Promise<UserOption[]> {
  if (_cache) return Promise.resolve(_cache);
  if (_inflight) return _inflight;
  const request: Promise<UserOption[]> = api
    .get<UserOption[]>("/users")
    .then((users) => {
      // A request dropped by `invalidateUserOptions` (another user signed in)
      // does not refill the cache with the previous caller's view.
      if (_inflight === request) _cache = users;
      return users;
    })
    .finally(() => {
      if (_inflight === request) _inflight = null;
    });
  _inflight = request;
  return request;
}

/** The cached user list, or null before the first fetch settles. */
export function cachedUserOptions(): UserOption[] | null {
  return _cache;
}

/** Cache bust after user admin changes, and whenever the caller changes (e-mails depend on who asks). */
export function invalidateUserOptions(): void {
  _cache = null;
  _inflight = null;
}

interface Props {
  value: UserOption[];
  onChange: (users: UserOption[]) => void;
  label?: string;
  placeholder?: string;
  disabled?: boolean;
  size?: "small" | "medium";
  excludeIds?: string[];
  // Render the dropdown inline instead of in a body-level portal. Needed when
  // the picker lives inside an AG Grid popup cell editor, where a portalled
  // popper counts as an outside click and cancels the edit.
  disablePortal?: boolean;
  /** The id of a line under the picker that explains it, for a screen reader. */
  describedBy?: string;
}

export default function UserMultiSelect({
  value,
  onChange,
  label,
  placeholder,
  disabled = false,
  size = "small",
  excludeIds,
  disablePortal = false,
  describedBy,
}: Props) {
  const [options, setOptions] = useState<UserOption[]>(_cache ?? []);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    // Another picker may have filled the cache after this one mounted.
    if (_cache) {
      setOptions(_cache);
      return;
    }
    let cancelled = false;
    setLoading(true);
    fetchUserOptions()
      .then((users) => {
        if (!cancelled) setOptions(users);
      })
      .catch(() => {
        /* leave empty — picker degrades to no suggestions */
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [open]);

  const visibleOptions = useMemo(() => {
    if (!excludeIds?.length) return options;
    const excluded = new Set(excludeIds);
    return options.filter((u) => !excluded.has(u.id));
  }, [options, excludeIds]);

  return (
    <Autocomplete
      multiple
      size={size}
      disablePortal={disablePortal}
      open={open}
      onOpen={() => setOpen(true)}
      onClose={() => setOpen(false)}
      options={visibleOptions}
      loading={loading}
      disabled={disabled}
      value={value}
      onChange={(_, next) => onChange(next)}
      getOptionLabel={(u) => u.display_name || u.email || ""}
      isOptionEqualToValue={(a, b) => a.id === b.id}
      filterOptions={(opts, state) => {
        const q = state.inputValue.trim().toLowerCase();
        if (!q) return opts;
        return opts.filter(
          (u) =>
            u.display_name.toLowerCase().includes(q) || (u.email ?? "").toLowerCase().includes(q),
        );
      }}
      renderOption={(props, u) => (
        <li {...props} key={u.id}>
          <ListItemText primary={u.display_name} secondary={u.email} />
        </li>
      )}
      renderTags={(selected, getTagProps) =>
        selected.map((u, index) => (
          <Chip
            {...getTagProps({ index })}
            key={u.id}
            label={u.display_name || u.email || ""}
            size="small"
          />
        ))
      }
      renderInput={(params) => (
        <TextField
          {...params}
          label={label}
          placeholder={placeholder}
          inputProps={describedBy ? { ...params.inputProps, "aria-describedby": describedBy } : params.inputProps}
        />
      )}
    />
  );
}
