import Autocomplete from "@mui/material/Autocomplete";
import Box from "@mui/material/Box";
import InputAdornment from "@mui/material/InputAdornment";
import TextField from "@mui/material/TextField";
import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import ArchimateElementIcon from "@/components/ArchimateElementIcon";
import { LAYER_ORDER } from "@/features/archimate/taxonomy/elements";
import { compareByRank, searchRank } from "@/lib/searchRank";
import type { ArchimateElementPickerProps } from "@/types";

export type { ArchimateElementPickerProps } from "@/types";

export default function ArchimateElementPicker({
  value,
  onChange,
  label,
  options,
  placeholder,
  helperText,
  disabled,
  size = "small",
}: ArchimateElementPickerProps) {
  const { t } = useTranslation(["admin", "archimate"]);
  const eligible = useMemo(
    () =>
      options
        .filter((option) => option.eligible)
        .sort((a, b) => LAYER_ORDER.indexOf(a.layer) - LAYER_ORDER.indexOf(b.layer)),
    [options],
  );
  const selected = options.find((option) => option.key === value) ?? null;
  return (
    <Autocomplete
      size={size}
      fullWidth
      disabled={disabled}
      options={eligible}
      value={selected}
      isOptionEqualToValue={(option, current) => option.key === current.key}
      onChange={(_, next) => onChange(next?.key ?? null)}
      groupBy={(option) => t(`archimate:layers.${option.layer}`)}
      getOptionLabel={(option) => option.name}
      filterOptions={(choices, { inputValue }) =>
        choices
          .filter((option) => searchRank(option.name, inputValue) >= 0)
          .sort(
            (a, b) =>
              LAYER_ORDER.indexOf(a.layer) - LAYER_ORDER.indexOf(b.layer) ||
              compareByRank(inputValue)(a, b),
          )
      }
      renderOption={(props, option) => {
        const { key, ...rest } = props;
        return (
          <Box component="li" key={key} {...rest} sx={{ display: "flex", gap: 1 }}>
            <ArchimateElementIcon elementId={option.key} color={option.color} />
            {option.name}
          </Box>
        );
      }}
      renderInput={(params) => (
        <TextField
          {...params}
          label={label}
          placeholder={placeholder ?? t("metamodel.archimateShape.unmapped")}
          helperText={helperText}
          InputProps={{
            ...params.InputProps,
            startAdornment: selected ? (
              <InputAdornment position="start" sx={{ ml: 0.5, mr: 0 }}>
                <ArchimateElementIcon
                  elementId={selected.key}
                  color={selected.color}
                  size={size === "small" ? 20 : 24}
                />
              </InputAdornment>
            ) : (
              params.InputProps.startAdornment
            ),
          }}
        />
      )}
    />
  );
}
