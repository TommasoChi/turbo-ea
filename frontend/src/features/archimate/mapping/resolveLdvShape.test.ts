import { describe, expect, it } from "vitest";
import cases from "../../../../../backend/tests/fixtures/archimate/ldv_mapping.json";
import { resolveLdvShape } from "./resolveLdvShape";

describe("resolveLdvShape", () => {
  for (const test of cases) {
    it(test.name, () => {
      expect(resolveLdvShape(test.type_key, test.subtype_key, test.scopes)).toEqual(test.result);
      expect(
        resolveLdvShape(
          test.type_key,
          test.subtype_key,
          test.scopes.map((scope) => ({ ...scope, candidates: [...scope.candidates].reverse() })),
        ),
      ).toEqual(test.result);
    });
  }
});
