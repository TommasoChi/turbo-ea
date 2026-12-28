import { getContrastRatio, ThemeProvider } from "@mui/material/styles";
import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { invalidateCardTypeCategories } from "@/hooks/useCardTypeCategories";
import i18n from "@/i18n";
import { contrastRatio, inkOn } from "@/lib/color";
import { mockApi } from "@/test/apiMock";
import { installCanvas } from "@/test/dom";
import { makeCardType, makeRelationType } from "@/test/fixtures/metamodel";
import { buildTheme } from "@/theme";
import type { CardTypeCategory, RelationType } from "@/types";
import { LABEL_H, LAYER_LABEL_W, NODE_H, PAD_Y } from "./constants";
import MetamodelGraph from "./MetamodelGraph";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));

const cat = (over: Partial<CardTypeCategory> & { key: string }): CardTypeCategory => ({
  id: over.key,
  label: over.key,
  color: "#999999",
  sort_order: 0,
  built_in: false,
  translations: {},
  ...over,
});

const TYPES = [
  makeCardType({ key: "Application", label: "Application", category: "Application & Data" }),
  makeCardType({ key: "Firewall", label: "Firewall", category: "Security" }),
  makeCardType({ key: "Objective", label: "Objective", category: "Strategy & Transformation" }),
  makeCardType({ key: "Loose", label: "Loose", category: null }),
  makeCardType({ key: "Ghost", label: "Ghost", category: "Security", is_hidden: true }),
];

/** The layer labels, top to bottom. */
function layerLabels(): string[] {
  return Array.from(document.querySelectorAll('svg > g > text[x="16"]')).map(
    (n) => n.querySelector("title")?.textContent ?? n.textContent ?? "",
  );
}

beforeEach(() => {
  mockApi.reset();
  const restore = installCanvas();
  restore.context.measureText.mockImplementation((value: string) => ({ width: value.length * 9 }));
  return restore;
});

afterEach(() => {
  act(() => invalidateCardTypeCategories([]));
});

describe("MetamodelGraph layers", () => {
  it("gives a custom category its own layer, in registry order", () => {
    invalidateCardTypeCategories([
      cat({ key: "Strategy & Transformation", sort_order: 0, built_in: true }),
      cat({ key: "Security", label: "Security Layer", sort_order: 1 }),
      cat({ key: "Application & Data", sort_order: 2, built_in: true }),
    ]);
    render(<MetamodelGraph types={TYPES} relationTypes={[]} onNodeClick={() => {}} />);
    expect(layerLabels()).toEqual([
      "Strategy & Transformation",
      "Security Layer",
      "Application & Data",
      "Uncategorized",
    ]);
    // Hidden types are not drawn.
    expect(screen.queryByText("Ghost")).not.toBeInTheDocument();
  });

  it("translates the layer names", async () => {
    invalidateCardTypeCategories([
      cat({
        key: "Application & Data",
        sort_order: 0,
        built_in: true,
        translations: { fr: "Application et données" },
      }),
    ]);
    await act(async () => {
      await i18n.changeLanguage("fr");
    });
    try {
      render(
        <MetamodelGraph types={TYPES.slice(0, 1)} relationTypes={[]} onNodeClick={() => {}} />,
      );
      expect(layerLabels()).toEqual(["Application et données"]);
    } finally {
      await act(async () => {
        await i18n.changeLanguage("en");
      });
    }
  });

  it.each(["fr", "ar"])(
    "fits long translated category labels inside their margin in %s",
    async (locale) => {
      const full = "Catégorie longue ".repeat(20);
      invalidateCardTypeCategories([
        cat({ key: "Application & Data", translations: { [locale]: full } }),
      ]);
      await act(async () => {
        await i18n.changeLanguage(locale);
      });
      try {
        render(
          <MetamodelGraph types={TYPES.slice(0, 1)} relationTypes={[]} onNodeClick={() => {}} />,
        );
        const label = document.querySelector('svg > g > text[x="16"]')!;
        expect(label.querySelector("title")).toHaveTextContent(full.trim());
        const caption = Array.from(label.childNodes)
          .filter((node) => node.nodeType === Node.TEXT_NODE)
          .map((node) => node.textContent)
          .join("");
        expect(caption).toMatch(/…$/);
        expect(caption.length * 9 + 16).toBeLessThan(LAYER_LABEL_W - 4);
        expect(label.getAttribute("direction")).toBe(locale === "ar" ? "rtl" : "ltr");
      } finally {
        await act(async () => {
          await i18n.changeLanguage("en");
        });
      }
    },
  );

  it("falls back to the built-in order without a registry, keeping unknown layers", () => {
    invalidateCardTypeCategories([]);
    render(<MetamodelGraph types={TYPES} relationTypes={[]} onNodeClick={() => {}} />);
    expect(layerLabels()).toEqual([
      "Strategy & Transformation",
      "Application & Data",
      "Security",
      "Uncategorized",
    ]);
  });

  it("says so when there is nothing to draw", () => {
    render(<MetamodelGraph types={[]} relationTypes={[]} onNodeClick={() => {}} />);
    expect(screen.getByText(i18n.t("admin:metamodel.graph.noTypes"))).toBeInTheDocument();
  });
});

describe("MetamodelGraph text direction", () => {
  it.each([
    { locale: "en", direction: "ltr", caption: "API service", anchor: "start" },
    { locale: "ar", direction: "rtl", caption: "خدمة API", anchor: "end" },
  ] as const)(
    "keeps physical text anchors and native bidi in $locale",
    async ({ locale, direction, caption, anchor }) => {
      await act(async () => {
        await i18n.changeLanguage(locale);
      });
      invalidateCardTypeCategories([cat({ key: "Layer", label: "Strategy", sort_order: 0 })]);
      const types = [
        makeCardType({ key: "Service", label: "Service", category: "Layer", built_in: false }),
        makeCardType({ key: "API", label: caption, category: "Layer", built_in: false }),
      ];
      const relations = [
        makeRelationType({
          key: "uses",
          label: "uses",
          source_type_key: "Service",
          target_type_key: "API",
          built_in: false,
        }),
      ];
      try {
        render(
          <ThemeProvider theme={buildTheme("light", direction)}>
            <div dir={direction}>
              <MetamodelGraph types={types} relationTypes={relations} onNodeClick={vi.fn()} />
            </div>
          </ThemeProvider>,
        );
        const svg = document.querySelector("svg")!;
        expect(svg).toHaveAttribute("direction", "ltr");
        const layer = screen.getByText("Strategy");
        expect(layer).toHaveAttribute("x", "16");
        const labels = [layer];
        for (const type of types) {
          const node = screen.getByRole("button", { name: type.label });
          const rect = node.querySelector("rect")!;
          const [icon, label] = node.querySelectorAll("text");
          expect(icon).toHaveAttribute("direction", "ltr");
          expect(icon).toHaveAttribute("text-anchor", "start");
          expect(Number(icon.getAttribute("x"))).toBe(Number(rect.getAttribute("x")) + 14);
          expect(Number(label.getAttribute("x"))).toBe(Number(rect.getAttribute("x")) + 42);
          labels.push(label);
        }
        for (const text of labels) {
          expect(text).toHaveAttribute("direction", direction);
          // SVG end in RTL anchors the physical left edge, preserving the reserved icon space.
          expect(text).toHaveAttribute("text-anchor", anchor);
        }
        expect(screen.getByText(caption)).toHaveTextContent(caption);
        const verb = screen.getByText("uses");
        expect(verb).toHaveAttribute("direction", direction);
        expect(verb).toHaveAttribute("text-anchor", "middle");
      } finally {
        await act(async () => {
          await i18n.changeLanguage("en");
        });
      }
    },
  );
});

describe("MetamodelGraph keyboard", () => {
  it.each(["click", "Enter", "Space"])("opens the translated node once on %s", async (action) => {
    const onNodeClick = vi.fn();
    const type = makeCardType({
      key: "Outcome",
      translations: { label: { en: "Customer outcome" } },
    });
    render(<MetamodelGraph types={[type]} relationTypes={[]} onNodeClick={onNodeClick} />);
    const node = screen.getByRole("button", { name: "Customer outcome" });
    expect(node).toBe(screen.getByTestId("metamodel-type-Outcome"));
    expect(node).toHaveAttribute("tabindex", "0");
    if (action === "click") await userEvent.click(node);
    else {
      node.focus();
      await userEvent.keyboard(action === "Enter" ? "{Enter}" : " ");
    }
    expect(onNodeClick).toHaveBeenCalledTimes(1);
    expect(onNodeClick).toHaveBeenCalledWith("Outcome");
  });

  it("resolves long labels before layout", () => {
    const name = "Long-term customer outcome";
    const verb = "sets priorities for";
    const types = [
      makeCardType({ key: "Outcome", category: "Top", translations: { label: { en: name } } }),
      makeCardType({
        key: "internalSlug",
        label: "Custom team",
        category: "Lower",
        built_in: false,
      }),
    ];
    const relations = [
      makeRelationType({
        key: "drives",
        source_type_key: "Outcome",
        target_type_key: "internalSlug",
        translations: { label: { en: verb }, reverse_label: { en: "is driven by" } },
      }),
      makeRelationType({
        key: "customVerb",
        label: "reports to",
        source_type_key: "internalSlug",
        target_type_key: "Outcome",
        built_in: false,
      }),
    ];
    const context = document.createElement("canvas").getContext("2d")!;
    render(<MetamodelGraph types={types} relationTypes={relations} onNodeClick={vi.fn()} />);
    expect(screen.getByTitle(i18n.t("admin:metamodel.graph.title"))).toBeInTheDocument();
    const node = screen.getByRole("button", { name });
    expect(context.measureText).toHaveBeenCalledWith(name);
    expect(context.measureText).toHaveBeenCalledWith(verb);
    expect(node.querySelector("text:last-child")?.textContent).toMatch(/^Long-term.*…$/);
    expect(screen.getByRole("button", { name: "Custom team" })).toHaveTextContent("Custom team");
    expect(screen.getByText(/^sets.*…$/)).toHaveAttribute("aria-label", verb);
    expect(screen.getByText(/^report.*…$/)).toHaveAttribute("aria-label", "reports to");
    expect(screen.queryByText("is driven by")).not.toBeInTheDocument();
  });
});

describe("relation lines", () => {
  // Three layers: "Top" holds A-D, "Middle" M-P, "Bottom" W-Z.
  const LAYERED_TYPES = [
    ...["A", "B", "C", "D"].map((key) => makeCardType({ key, category: "Top" })),
    ...["M", "N", "O", "P"].map((key) => makeCardType({ key, category: "Middle" })),
    ...["W", "X", "Y", "Z"].map((key) => makeCardType({ key, category: "Bottom" })),
    makeCardType({ key: "Hidden", category: "Top", is_hidden: true }),
  ];

  /** One relation type per "source-target" pair. */
  const relations = (...pairs: string[]): RelationType[] =>
    pairs.map((pair, i) => {
      const [source_type_key, target_type_key] = pair.split("-");
      return makeRelationType({
        key: `rel${i}`,
        label: `verb${i}`,
        source_type_key,
        target_type_key,
      });
    });

  function renderGraph(relationTypes: RelationType[]) {
    invalidateCardTypeCategories(
      ["Top", "Middle", "Bottom"].map((key, i) => cat({ key, sort_order: i })),
    );
    render(
      <MetamodelGraph types={LAYERED_TYPES} relationTypes={relationTypes} onNodeClick={() => {}} />,
    );
  }

  const num = (el: Element, name: string) => Number(el.getAttribute(name));
  const svg = () => document.querySelector("svg")!;
  const nodeRect = (key: string) => screen.getByText(key).parentElement!.querySelector("rect")!;
  const nodeY = (key: string) => num(nodeRect(key), "y");
  const labelRects = () => Array.from(document.querySelectorAll(".mm-edge-label rect"));

  /** The points of each drawn line, in relation order. */
  const lines = () =>
    Array.from(document.querySelectorAll(".mm-edge > path[marker-end]")).map((p) =>
      Array.from(p.getAttribute("d")!.matchAll(/(-?[\d.]+)[, ](-?[\d.]+)/g), (m) => ({
        x: Number(m[1]),
        y: Number(m[2]),
      })),
    );

  /** Everything drawn for the relations: line points and label corners. */
  const extent = () => [
    ...lines().flat(),
    ...labelRects().flatMap((r) => [
      { x: num(r, "x"), y: num(r, "y") },
      { x: num(r, "x") + num(r, "width"), y: num(r, "y") + num(r, "height") },
    ]),
  ];

  function expectInsideDrawing(last = "W") {
    const points = extent();
    expect(Math.min(...points.map((p) => p.y))).toBeGreaterThanOrEqual(0);
    expect(Math.min(...points.map((p) => p.x))).toBeGreaterThanOrEqual(LAYER_LABEL_W);
    expect(Math.max(...points.map((p) => p.x))).toBeLessThanOrEqual(num(svg(), "width"));
    // The drawing ends with the usual padding below the lowest layer, nothing under it.
    const bottom = nodeY(last) + NODE_H;
    expect(Math.max(...points.map((p) => p.y))).toBeLessThanOrEqual(bottom);
    expect(num(svg(), "height")).toBe(bottom + PAD_Y);
  }

  it.each(["Application", "Firewall", "Loose"])(
    "places the label on the route from Objective to %s, clear of nodes",
    (target) => {
      invalidateCardTypeCategories([]);
      render(
        <MetamodelGraph
          types={TYPES}
          relationTypes={relations("Objective-" + target)}
          onNodeClick={vi.fn()}
        />,
      );
      const [label] = labelRects();
      const x = num(label, "x");
      const y = num(label, "y");
      const w = num(label, "width");
      const h = num(label, "height");
      const [points] = lines();
      expect(
        points.slice(1).some((b, i) => {
          const a = points[i];
          return (
            x + w / 2 >= Math.min(a.x, b.x) &&
            x + w / 2 <= Math.max(a.x, b.x) &&
            y + h / 2 >= Math.min(a.y, b.y) &&
            y + h / 2 <= Math.max(a.y, b.y)
          );
        }),
      ).toBe(true);
      for (const node of document.querySelectorAll('g[role="button"] rect')) {
        expect(
          x + w <= num(node, "x") ||
            x >= num(node, "x") + num(node, "width") ||
            y + h <= num(node, "y") ||
            y >= num(node, "y") + num(node, "height"),
        ).toBe(true);
      }
      expectInsideDrawing("Loose");
    },
  );

  it.each(["light", "dark"] as const)(
    "uses contrasting strokes, arrows and highlighted text in %s mode",
    (mode) => {
      const theme = buildTheme(mode);
      render(
        <ThemeProvider theme={theme}>
          <MetamodelGraph
            types={LAYERED_TYPES}
            relationTypes={relations("A-D")}
            onNodeClick={vi.fn()}
          />
        </ThemeProvider>,
      );
      expect(contrastRatio(inkOn("#f57c00"), "#f57c00")).toBeGreaterThanOrEqual(4.5);
      const line = svg().querySelector("path[marker-end]")!.getAttribute("stroke")!;
      expect(svg().querySelector("#mm-arrow path")).toHaveAttribute("fill", line);
      const highlight = svg().querySelector("#mm-arrow-hover path")!.getAttribute("fill")!;
      for (const ink of [line, highlight]) {
        expect(getContrastRatio(ink, theme.palette.background.paper)).toBeGreaterThanOrEqual(3);
      }
      const styles = svg().querySelector("style")!.textContent;
      expect(styles).toContain("fill: " + inkOn("#f57c00"));
    },
  );

  it("keeps every line and label of a crowded top layer inside the drawing (#1556)", () => {
    renderGraph(relations("A-B", "B-C", "C-D", "A-C", "B-D", "A-D", "A-B", "D-A", "A-A"));

    expect(lines()).toHaveLength(9);
    expect(labelRects()).toHaveLength(9);
    expectInsideDrawing();
    // The room is made above the top layer; the layers below keep their distance.
    expect(nodeY("A")).toBe(174);
    expect(nodeY("M") - nodeY("A")).toBe(196);
    const names = Array.from(document.querySelectorAll('svg > g > text[x="16"]'));
    expect(names.map((n) => num(n, "y"))).toEqual([207, 403, 599]);
    expect(names.map((n) => num(n.previousElementSibling!, "y"))).toEqual([158, 354, 550]);
  });

  it("keeps the lines of a crowded lower layer clear of the layer above", () => {
    renderGraph(
      relations("A-M", "M-O", "N-P", "M-P", "P-M", "M-N", "M-N", "M-M", "D-W", "Z-A", "B-P", "O-A"),
    );

    expect(lines()).toHaveLength(12);
    expectInsideDrawing();
    const arcs = lines().slice(1, 8).flat();
    expect(Math.min(...arcs.map((p) => p.y))).toBeGreaterThan(nodeY("A") + NODE_H);
    const labels = labelRects().map((r) => num(r, "y"));
    expect(Math.min(...labels)).toBeGreaterThan(nodeY("A") + NODE_H);
  });

  it("separates all label boxes across four top arcs and a crowded lower row", () => {
    const types = ["ABCDE", "MNO", "VWXYZ"].flatMap((keys, i) =>
      [...keys].map((key) => makeCardType({ key, category: ["Top", "Middle", "Bottom"][i] })),
    );
    const links = relations(
      "A-C",
      "B-D",
      "A-C",
      "C-E",
      "B-M",
      "C-N",
      "D-O",
      "E-Z",
      "M-Y",
      "N-V",
      "O-W",
      "O-X",
      "V-X",
      "W-Y",
      "X-X",
      "V-Z",
      "W-Z",
      "Y-V",
    );
    render(<MetamodelGraph types={types} relationTypes={links} onNodeClick={vi.fn()} />);
    const boxes = labelRects();
    expect(boxes).toHaveLength(18);
    expectInsideDrawing();
    boxes.forEach((box, i) => {
      for (const other of boxes.slice(i + 1)) {
        const dx = Math.abs(num(box, "x") - num(other, "x"));
        const dy = Math.abs(num(box, "y") - num(other, "y"));
        expect(dx >= num(box, "width") || dy >= num(box, "height")).toBe(true);
      }
    });
  });

  it("draws nothing and reserves no room for lineage and hidden types", () => {
    renderGraph([
      // Lineage relations, one per type.
      ...["A", "B", "C", "D"].map((key) =>
        makeRelationType({ key: `rel${key}Successor`, source_type_key: key, target_type_key: key }),
      ),
      // Relations with a type that is not on the graph.
      ...relations("A-Hidden", "Hidden-A", "Hidden-Hidden"),
      makeRelationType({
        key: "removed",
        source_type_key: "A",
        target_type_key: "B",
        is_hidden: true,
      }),
    ]);

    expect(document.querySelectorAll(".mm-edge")).toHaveLength(0);
    expect(["A", "M", "W"].map(nodeY)).toEqual([80, 276, 472]);
    expect([num(svg(), "width"), num(svg(), "height")]).toEqual([1124, 608]);
  });

  it("draws one line per relation type of the same pair", () => {
    renderGraph(relations("A-M", "A-M", "A-B", "A-B"));

    expect(lines()).toHaveLength(4);
    const starts = lines().map((l) => `${l[0].x},${l[0].y}`);
    expect(new Set(starts).size).toBe(4);
    expect(["verb0", "verb1", "verb2", "verb3"].every((v) => screen.getByText(v))).toBe(true);
  });

  it("ends every line, and so its arrowhead, at the relation's target", () => {
    renderGraph(relations("B-N", "O-C", "D-D"));

    const [down, up, self] = lines();
    expect([down[0].y, down[down.length - 1].y]).toEqual([nodeY("B") + NODE_H, nodeY("N")]);
    expect([up[0].y, up[up.length - 1].y]).toEqual([nodeY("O"), nodeY("C") + NODE_H]);
    // A self-relation leaves the top of its node and comes back to it.
    const middle = num(nodeRect("D"), "x") + num(nodeRect("D"), "width") / 2;
    expect([self[0], self[self.length - 1]]).toEqual([
      { x: middle - 16, y: nodeY("D") },
      { x: middle + 16, y: nodeY("D") },
    ]);
    const label = labelRects()[2];
    expect([num(label, "x") + num(label, "width") / 2, num(label, "y") + LABEL_H / 2]).toEqual([
      middle,
      nodeY("D") - 28,
    ]);
  });

  it("highlights the lines of the hovered type only", () => {
    renderGraph(relations("B-N", "O-B", "C-D"));
    const highlighted = () =>
      Array.from(document.querySelectorAll(".mm-edge")).map((g) =>
        g.classList.contains("mm-edge-hl"),
      );

    fireEvent.mouseEnter(screen.getByText("B").parentElement!);
    expect(highlighted()).toEqual([true, true, false]);
    fireEvent.mouseLeave(screen.getByText("B").parentElement!);
    expect(highlighted()).toEqual([false, false, false]);
  });
});
