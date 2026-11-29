/**
 * Estimated earned value from the work-package completion and the cost lines.
 * An estimate: completion is the share of work packages done, not a measured
 * plan-to-date value.
 */

/** completion: percentage 0-100 from GET /completion, null when the initiative has no work packages. */
export interface EarnedValueInput {
  completion: number | null;
  budget: number;
  cost: number;
}

/** null = n/a. */
export interface EarnedValue {
  ev: number | null;
  cpi: number | null;
  eac: number | null;
  vac: number | null;
}

export interface CombinedEarnedValue {
  cpi: number | null;
  eac: number | null;
  vac: number | null;
  included: number;
  excluded: number;
}

function computable(i: EarnedValueInput): i is EarnedValueInput & { completion: number } {
  return i.completion != null && i.budget > 0 && i.cost > 0;
}

/** EAC and variance at completion (EAC − budget); n/a when CPI is 0. */
function forecast(cpi: number, budget: number): { eac: number | null; vac: number | null } {
  if (cpi === 0) return { eac: null, vac: null };
  const eac = budget / cpi;
  return { eac, vac: eac - budget };
}

export function earnedValue(input: EarnedValueInput): EarnedValue {
  if (!computable(input)) return { ev: null, cpi: null, eac: null, vac: null };
  const ev = (input.completion / 100) * input.budget;
  const cpi = ev / input.cost;
  return { ev, cpi, ...forecast(cpi, input.budget) };
}

export function combineEarnedValue(inputs: readonly EarnedValueInput[]): CombinedEarnedValue {
  const included = inputs.filter(computable);
  const excluded = inputs.length - included.length;
  if (included.length === 0) {
    return { cpi: null, eac: null, vac: null, included: 0, excluded };
  }
  let ev = 0;
  let cost = 0;
  let budget = 0;
  for (const i of included) {
    ev += (i.completion / 100) * i.budget;
    cost += i.cost;
    budget += i.budget;
  }
  const cpi = ev / cost;
  return { cpi, ...forecast(cpi, budget), included: included.length, excluded };
}
