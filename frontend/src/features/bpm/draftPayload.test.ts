import { describe, expect, it } from "vitest";
import { draftPayload } from "./draftPayload";

describe("draftPayload", () => {
  const mib = 1024 * 1024;

  it("keeps an SVG of exactly 10 MiB and omits only an oversized preview", () => {
    const svg = "é".repeat(5 * mib);
    expect(draftPayload("xml", svg).svg_thumbnail?.length).toBe(5 * mib);
    expect(draftPayload("xml", svg + "x").svg_thumbnail).toBeNull();
    expect(draftPayload("xml")).toEqual({ bpmn_xml: "xml" });
  });

  it("measures the JSON after escaping quotes and keeps the model when the body exceeds 32 MiB", () => {
    const xml = '"'.repeat(8 * mib);
    // Each quote adds two bytes and the JSON object itself uses 34.
    const svg = '"'.repeat(8 * mib - 17);
    expect(draftPayload(xml, svg).svg_thumbnail?.length).toBe(svg.length);
    const larger = draftPayload(xml, svg + "x");
    expect(larger.bpmn_xml.length).toBe(xml.length);
    expect(larger.svg_thumbnail).toBeNull();
  });
});
