import { describe, expect, it } from "vitest";
import { MODEL } from "@/test/archimateModel";
import multiview from "./fixtures/multiview.xml?raw";
import { readExchange } from "./readExchange";
import {
  readViewAppearance,
  VIEW_APPEARANCE_DEFINITION,
  withViewAppearance,
} from "./viewAppearance";
import { writeExchange } from "./writeExchange";

describe("view appearance boundary", () => {
  it("keeps occurrence indexing bounded and skips shared labels for style-only metadata", () => {
    const model = structuredClone(MODEL);
    let idReads = 0;
    const nodes = Array.from({ length: 1000 }, (_, i) => {
      const node = { ...model.views[0].nodes[0], id: `indexed-${i}` };
      Object.defineProperty(node, "id", { get: () => { idReads++; return `indexed-${i}`; } });
      return node;
    });
    model.views[0].nodes = nodes;
    model.views[0].connections = [];
    for (const element of model.elements) Object.defineProperty(element, "name", { get: () => { throw new Error("Unneeded shared label read"); } });
    const appearance = { v: 1 as const, views: { "id-view": { nodes: Object.fromEntries(nodes.map((n) => [n.id, { size: 20 }])) } } };
    idReads = 0;
    expect(Object.keys(readViewAppearance(withViewAppearance(model, appearance)).views["id-view"].nodes!)).toHaveLength(1000);
    expect(idReads).toBeLessThan(10000);
  });

  it.each(["container", "untyped-connection"])("rejects appearance on a discarded %s occurrence", (kind) => {
    const appearance = kind === "container"
      ? { nodes: { "id-g1": { size: 20 } } }
      : { connections: { "id-c1": { dx: 20 } } };
    const xml = writeExchange(withViewAppearance(MODEL, { v: 1, views: { "id-view": appearance } }));
    const discarded = kind === "container"
      ? xml.replace('identifier="id-g1" xsi:type="Element" elementRef="id-group"', 'identifier="id-g1" xsi:type="Container"')
      : xml.replace(' relationshipRef="id-rel-access"', "");
    expect(() => readExchange(discarded)).toThrow();
  });

  it.each([
    '<property propertyDefinitionRef="propid-turboea-cardId"><value>c2</value></property>',
    '<property propertyDefinitionRef="propid-turboea-cardId"><value>c1</value></property>',
  ])("rejects duplicate reserved card values: %s", (duplicate) => {
    const xml = writeExchange(MODEL).replace('</properties>', `${duplicate}</properties>`);
    expect(() => readExchange(xml)).toThrow();
  });

  it("refuses to write an ambiguous card link", () => {
    const model = structuredClone(MODEL);
    model.elements[0].properties.push({ ...model.elements[0].properties[0] });
    expect(() => writeExchange(model)).toThrow();
  });

  it("rejects nested card values and duplicate property containers around reserved fields", () => {
    const xml = writeExchange(MODEL);
    expect(() => readExchange(xml.replace('>c1</value>', '>c1<name/></value>'))).toThrow();
    expect(() => readExchange(xml.replace('</properties>', '</properties><properties/>'))).toThrow();
    expect(() => readExchange(xml.replace('<elements>', '<properties/><properties/><elements>'))).toThrow();
  });

  it("keeps an untouched second view while editing one occurrence", () => {
    const model = readExchange(multiview);
    const second = model.views[1];
    second.nodes.push({ ...model.views[0].nodes[1], id: "second-process" });
    second.connections.push({
      ...model.views[0].connections[0],
      id: "second-edge",
      source: "id-multi-n3",
      target: "second-process",
    });
    const result = readExchange(
      writeExchange(
        withViewAppearance(model, {
          v: 1,
          views: {
            "id-multi-v1": {
              nodes: { "id-multi-n1": { localName: "First only" } },
              connections: { "id-multi-c1": { dy: 20 } },
            },
            "id-multi-v2": { connections: { "second-edge": { dy: -30 } } },
          },
        }),
      ),
    );
    expect(result.views[1]).toEqual(second);
    expect(readViewAppearance(result).views["id-multi-v2"]).toEqual({
      connections: { "second-edge": { dy: -30 } },
    });
    expect(result.elements[0].name).toBe("Customer");
  });

  it("round trips occurrence names, text and connection styling without touching shared names", () => {
    const model = structuredClone(MODEL);
    const appearance = {
      v: 1 as const,
      views: {
        "id-view": {
          nodes: {
            "id-n1": {
              font: "Arial" as const,
              size: 26,
              color: [21, 68, 110] as [number, number, number],
              horizontal: "left" as const,
              vertical: "middle" as const,
              localName: "Local CRM",
            },
          },
          connections: { "id-c1": { dx: -80, dy: 62, orientation: "vertical" as const } },
        },
      },
    };
    const result = readExchange(writeExchange(withViewAppearance(model, appearance)));
    expect(readViewAppearance(result)).toEqual(appearance);
    expect(result.elements[0].name).toBe("CRM <core>");
    expect(model.properties).toEqual([]);
  });

  it("writes no metadata for empty appearance and omits a redundant local name", () => {
    expect(writeExchange(withViewAppearance(MODEL, { v: 1, views: {} }))).not.toContain(
      VIEW_APPEARANCE_DEFINITION,
    );
    const model = withViewAppearance(MODEL, {
      v: 1,
      views: { "id-view": { nodes: { "id-n1": { localName: "CRM <core>" } } } },
    });
    expect(readViewAppearance(model)).toEqual({ v: 1, views: {} });
  });

  it.each([
    '{"v":1,"v":1,"views":{}}',
    '{"v":1,"views":{"id-view":{"nodes":{"id-n1":{"size":26,"size":27}}}}}',
    '{"v":2,"views":{}}',
    '{"v":1,"views":{},"css":"url(x)"}',
    '{"v":1,"views":{"wrong":{}}}',
    '{"v":1,"views":{"id-view":{"nodes":{"id-c1":{"size":26}}}}}',
    '{"v":1,"views":{"id-view":{"nodes":{"id-n1":{"font":"url(x)"}}}}}',
    '{"v":1,"views":{"id-view":{"nodes":{"id-n1":{"color":[256,0,0]}}}}}',
    '{"v":1,"views":{"id-view":{"nodes":{"id-n1":{"size":8.5}}}}}',
    '{"v":1,"views":{"id-view":{"nodes":{"id-n1":{"fill":[1,2,3]}}}}}',
    '{"v":1,"views":{"id-view":{"nodes":{"id-n1":{"localName":12}}}}}',
    '{"v":1,"views":{"id-view":{"connections":{"id-c1":{"localName":"wrong"}}}}}',
    '{"v":1,"views":{"id-view":{"connections":{"id-c1":{"dx":100001}}}}}',
    '{"v":1,"views":{"id-view":{"connections":{"id-c1":{"font":"Arial"}}}}}',
    '{"v":1,"views":{"id-view":{"nodes":null}}}',
    '{"v":1,"views":{"id-view":{"nodes":{"id-n1":{"font":["Arial"]}}}}}',
  ])("rejects malformed or misplaced reserved JSON: %s", (value) => {
    const model = structuredClone(MODEL);
    model.propertyDefinitions.push({
      id: VIEW_APPEARANCE_DEFINITION,
      name: "turboea:viewAppearance",
      type: "string",
    });
    model.properties.push({ ref: VIEW_APPEARANCE_DEFINITION, value });
    expect(() => writeExchange(model)).toThrow();
  });

  it("rejects malformed metadata on import and a non-string reserved definition", () => {
    const model = withViewAppearance(MODEL, {
      v: 1,
      views: { "id-view": { nodes: { "id-n1": { localName: "Billing <Cloud>" } } } },
    });
    const xml = writeExchange(model);
    expect(readViewAppearance(readExchange(xml)).views["id-view"].nodes?.["id-n1"].localName).toBe(
      "Billing <Cloud>",
    );
    expect(() =>
      readExchange(
        xml.replace(
          'identifier="propid-turboea-viewAppearance" type="string"',
          'identifier="propid-turboea-viewAppearance" type="boolean"',
        ),
      ),
    ).toThrow();
    expect(() => readExchange(xml.replace("&quot;v&quot;:1", "&quot;v&quot;:2"))).toThrow();
  });

  it("rejects a reserved value without its definition or with nested markup", () => {
    const xml = writeExchange(
      withViewAppearance(MODEL, {
        v: 1,
        views: { "id-view": { nodes: { "id-n1": { size: 20 } } } },
      }),
    );
    expect(() =>
      readExchange(
        xml.replace(
          /\s*<propertyDefinition identifier="propid-turboea-viewAppearance"[\s\S]*?<\/propertyDefinition>/,
          "",
        ),
      ),
    ).toThrow();
    expect(() =>
      readExchange(xml.replace('<value xml:lang="en">{', '<value xml:lang="en"><name/>{')),
    ).toThrow();
  });

  it("retains line colours on nodes and connections and unrelated properties", () => {
    const model = structuredClone(MODEL);
    model.views[0].nodes[0].style = { lineColor: { r: 12, g: 34, b: 56 } };
    model.views[0].connections[0].style = { lineColor: { r: 78, g: 90, b: 123 } };
    model.propertyDefinitions.push({ id: "custom", name: "custom", type: "string" });
    model.properties.push({ ref: "custom", value: "keep" });
    const result = readExchange(writeExchange(model));
    expect(result.views[0].nodes[0].style).toEqual({ lineColor: { r: 12, g: 34, b: 56 } });
    expect(result.views[0].connections[0].style).toEqual({ lineColor: { r: 78, g: 90, b: 123 } });
    expect(result.properties).toEqual([{ ref: "custom", value: "keep" }]);
  });
});
