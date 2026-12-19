import type { CalculationRunReport } from "@/types";

/** A manual run succeeds when calculations ran or fill rules updated cards. */
export type RunOutcome = "noCards" | "nothingActive" | "failed" | "clean";

export function runOutcome(report: CalculationRunReport): RunOutcome {
  if (report.calculations.length === 0 && !report.cards_filled) {
    return report.cards_processed === 0 ? "noCards" : "nothingActive";
  }
  return report.calculations_failed > 0 ? "failed" : "clean";
}

/** Render a manual-run report as plain text, for pasting into a ticket.
 *
 * Pure, and in its own module so it can be unit-tested without mounting the
 * admin page (same shape as `recurrenceLabel.ts` on the risk side).
 *
 * Deliberately not translated: this is meant to travel to somewhere the
 * reader's locale is unknown, and the error strings it quotes come back from
 * the backend in English regardless.
 */
export function formatRunReport(report: CalculationRunReport, typeName: string): string {
  const lines: string[] = [
    `Recalculation — ${typeName}`,
    `${report.cards_processed} cards processed, ` +
      `${report.calculations_succeeded} succeeded, ${report.calculations_failed} failed`,
  ];
  const emptyRunMessages: Partial<Record<RunOutcome, string>> = {
    noCards: "No active cards were available to you for this calculation.",
    nothingActive:
      "No formula ran on the available cards. Check whether rules are active and whether any target fields need filling.",
  };
  const emptyMessage = emptyRunMessages[runOutcome(report)];
  if (emptyMessage) lines.push(emptyMessage);
  if (report.cards_filled) {
    const noun = report.cards_filled === 1 ? "card" : "cards";
    lines.push(`${report.cards_filled} ${noun} filled by fill-when-empty rules`);
  }
  for (const calc of report.calculations) {
    lines.push(
      "",
      `${calc.name} (${calc.target_field}) — ${calc.succeeded} ok, ${calc.failed} failed`,
    );
    for (const group of calc.failures) {
      lines.push(`  ${group.count}x ${group.error}`);
      const names = group.cards.map((c) => c.name).join(", ");
      lines.push(`    ${names}${group.cards_truncated ? ", …" : ""}`);
    }
  }
  return lines.join("\n");
}
