/** PPM rollups own these Initiative fields; matches card_write_service._PPM_MANAGED_FIELDS. */
export const PPM_INITIATIVE_TYPE = "Initiative";
export const PPM_BUDGET_FIELD = "costBudget";
export const PPM_ACTUAL_FIELD = "costActual";
export const PPM_ERP_FIELD = "costErp";
export const PPM_COST_FIELDS: readonly string[] = [
  PPM_BUDGET_FIELD,
  PPM_ACTUAL_FIELD,
  PPM_ERP_FIELD,
];

/** Whether `fieldKey` on a card of `typeKey` is fed by PPM lines. */
export function isPpmCostField(typeKey: string | null | undefined, fieldKey: string): boolean {
  return typeKey === PPM_INITIATIVE_TYPE && PPM_COST_FIELDS.includes(fieldKey);
}
