/**
 * A spreadsheet (CSV, XLSX, XLS, ODS) as a read-only grid: one tab per sheet,
 * the sheet's own column letters and row numbers, cells as plain text.
 *
 * Loaded lazily by the preview dialog, so SheetJS stays out of the card page.
 * The cells are plain `<td>`s rather than MUI table cells: a full preview is
 * up to 100,000 of them.
 */
import { useState } from "react";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Typography from "@mui/material/Typography";
import { useTranslation } from "react-i18next";

import { useAbortableEffect } from "@/hooks/useLatestRequest";

import PreviewLoading from "./PreviewLoading";
import PreviewUnavailable from "./PreviewUnavailable";
import {
  MAX_SHEET_COLUMNS,
  MAX_SHEET_ROWS,
  columnLetter,
  type PreviewSheet,
  type SheetPreviewResult,
} from "./sheetLimits";
import { loadSheetPreview } from "./sheetWorker";

interface Props {
  blob: Blob;
}

function SheetTable({ sheet }: { sheet: PreviewSheet }) {
  const columns = Array.from({ length: sheet.columnCount }, (_, i) => columnLetter(i));
  return (
    <Box
      component="table"
      dir="ltr"
      data-testid="file-preview-sheet"
      sx={{
        borderCollapse: "separate",
        borderSpacing: 0,
        fontSize: "0.8125rem",
        "& th, & td": {
          borderBottom: 1,
          borderRight: 1,
          borderColor: "divider",
          px: 1,
          py: 0.5,
          whiteSpace: "nowrap",
          maxWidth: 320,
          overflow: "hidden",
          textOverflow: "ellipsis",
          textAlign: "left",
        },
        "& th": {
          position: "sticky",
          bgcolor: "background.default",
          color: "text.secondary",
          fontWeight: 500,
          textAlign: "center",
        },
        "& thead th": { top: 0, zIndex: 2 },
        "& tbody th": { left: 0, zIndex: 1 },
        "& thead th:first-of-type": { left: 0, zIndex: 3 },
      }}
    >
      <thead>
        <tr>
          <th />
          {columns.map((letter) => (
            <th key={letter} scope="col">
              {letter}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {sheet.rows.map((row, r) => (
          <tr key={r}>
            <th scope="row">{r + 1}</th>
            {columns.map((letter, c) => (
              <td key={letter} title={row[c] || undefined}>
                {row[c]}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </Box>
  );
}

function SheetLimits({ sheet }: { sheet: PreviewSheet }) {
  const { t, i18n } = useTranslation("common");
  if (!sheet.moreRows && !sheet.moreColumns) return null;
  const rowLimit =
    sheet.rows.length < MAX_SHEET_ROWS
      ? t("filePreview.textTruncated")
      : t("filePreview.rowsTruncated", { rows: MAX_SHEET_ROWS.toLocaleString(i18n.language) });
  return (
    <Alert severity="info" sx={{ m: 2, mb: 0, flexShrink: 0 }}>
      {sheet.moreRows && rowLimit}
      {sheet.moreRows && sheet.moreColumns && " "}
      {sheet.moreColumns &&
        t("filePreview.columnsTruncated", {
          columns: MAX_SHEET_COLUMNS.toLocaleString(i18n.language),
        })}
    </Alert>
  );
}

export default function SheetPreview({ blob }: Props) {
  const { t } = useTranslation("common");
  const [preview, setPreview] = useState<{
    blob: Blob;
    index: number;
    names: string[];
    result: SheetPreviewResult | "failed";
  } | null>(null);
  const [selection, setSelection] = useState({ blob, index: 0 });
  const active = selection.blob === blob ? selection.index : 0;

  useAbortableEffect(
    async ({ signal, isCurrent }) => {
      try {
        const result = await loadSheetPreview(blob, active, signal);
        if (isCurrent()) setPreview({ blob, index: active, names: result.names, result });
      } catch {
        if (isCurrent()) setPreview((current) => ({
          blob,
          index: active,
          names: current?.blob === blob ? current.names : [],
          result: "failed",
        }));
      }
    },
    [blob, active],
  );

  if (!preview || preview.blob !== blob) return <PreviewLoading />;
  const names = preview.names;
  const failed = preview.index === active && preview.result === "failed";
  const sheet = preview.index === active && preview.result !== "failed" ? preview.result.sheet : null;
  const isEmpty = sheet && (sheet.rows.length === 0 || sheet.columnCount === 0);

  return (
    <Box sx={{ height: "100%", display: "flex", flexDirection: "column" }}>
      {names.length > 1 && (
        <Tabs
          value={active}
          onChange={(_, index: number) => setSelection({ blob, index })}
          variant="scrollable"
          scrollButtons="auto"
          aria-label={t("filePreview.sheets")}
          sx={{ borderBottom: 1, borderColor: "divider", flexShrink: 0 }}
        >
          {names.map((name, i) => (
            <Tab key={`${i}:${name}`} value={i} label={name} sx={{ textTransform: "none" }} />
          ))}
        </Tabs>
      )}
      {sheet && <SheetLimits sheet={sheet} />}
      {failed ? <PreviewUnavailable /> : !sheet ? <PreviewLoading /> : isEmpty ? (
        <Typography variant="body2" color="text.secondary" sx={{ p: 2 }}>
          {t("filePreview.emptySheet")}
        </Typography>
      ) : (
        <Box sx={{ flex: 1, minHeight: 0, overflow: "auto" }}>
          <SheetTable sheet={sheet} />
        </Box>
      )}
    </Box>
  );
}
