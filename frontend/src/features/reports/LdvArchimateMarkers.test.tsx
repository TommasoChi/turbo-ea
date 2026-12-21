import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SCREEN_INK, STATUS_COLORS } from "@/theme/tokens";
import LdvArchimateMarkers from "./LdvArchimateMarkers";

it("draws native relationship ends at their own terminals and recolours them", () => {
  const props = {
    atStart: "diamond-hollow" as const,
    atEnd: "arrow-open" as const,
    start: { x: 10, y: 20, angle: 90 },
    end: { x: 70, y: 80, angle: -90 },
    color: STATUS_COLORS.error,
    backdrop: SCREEN_INK.paper,
    strokeWidth: 2,
  };
  const { container, rerender } = render(
    <svg aria-hidden>
      <LdvArchimateMarkers {...props} />
    </svg>,
  );
  const start = container.querySelector('[data-archimate-marker="diamond-hollow"]');
  expect(start).toHaveAttribute("fill", SCREEN_INK.paper);
  expect(start).toHaveAttribute("transform", "translate(10 20) rotate(90) translate(-10 -5)");
  expect(container.querySelector('[data-archimate-marker="arrow-open"]')).toHaveAttribute(
    "fill",
    "none",
  );
  rerender(
    <svg aria-hidden>
      <LdvArchimateMarkers {...props} color={STATUS_COLORS.success} />
    </svg>,
  );
  expect(start).toHaveAttribute("stroke", STATUS_COLORS.success);
});

describe("native marker vocabulary", () => {
  it.each([
    ["diamond-filled", "ink", "M0 5L5 0L10 5L5 10Z"],
    ["diamond-hollow", "paper", "M0 5L5 0L10 5L5 10Z"],
    ["arrow-open", "none", "M0 0L10 5L0 10"],
    ["arrow-filled", "ink", "M0 0L10 5L0 10Z"],
    ["triangle-hollow", "paper", "M0 0L10 5L0 10Z"],
    ["dot", "ink", null],
  ] as const)(
    "draws %s with its own silhouette and fill at the target terminal",
    (marker, fill, path) => {
      const { container } = render(
        <svg aria-hidden>
          <LdvArchimateMarkers
            atStart={null}
            atEnd={marker}
            start={{ x: 11, y: 23, angle: 90 }}
            end={{ x: 79, y: 83, angle: -45 }}
            color={STATUS_COLORS.error}
            backdrop={SCREEN_INK.paper}
            strokeWidth={3}
          />
        </svg>,
      );
      const ends = container.querySelectorAll("[data-archimate-marker]");
      expect(ends).toHaveLength(1);
      const end = ends[0];
      expect(end).toHaveAttribute("data-archimate-marker", marker);
      expect(end).toHaveAttribute("transform", "translate(79 83) rotate(-45) translate(-10 -5)");
      expect(end).toHaveAttribute(
        "fill",
        fill === "ink" ? STATUS_COLORS.error : fill === "paper" ? SCREEN_INK.paper : "none",
      );
      expect(end).toHaveAttribute("stroke", STATUS_COLORS.error);
      expect(end).toHaveAttribute("stroke-width", "3");
      expect(end).toHaveStyle({ pointerEvents: "none" });
      expect(end.children).toHaveLength(1);
      if (path) {
        expect(end.firstElementChild?.localName).toBe("path");
        expect(end.firstElementChild).toHaveAttribute("d", path);
      } else {
        expect(end.firstElementChild?.localName).toBe("circle");
        expect(end.firstElementChild).toHaveAttribute("cx", "5");
        expect(end.firstElementChild).toHaveAttribute("cy", "5");
        expect(end.firstElementChild).toHaveAttribute("r", "3.5");
      }
    },
  );

  it("removes both native marker ends when an edge falls back to Standard notation", () => {
    const { container, rerender } = render(
      <svg aria-hidden>
        <LdvArchimateMarkers
          atStart="dot"
          atEnd="arrow-filled"
          start={{ x: 0, y: 0, angle: 0 }}
          end={{ x: 30, y: 40, angle: 180 }}
          color={STATUS_COLORS.error}
          backdrop={SCREEN_INK.paper}
          strokeWidth={2}
        />
      </svg>,
    );
    expect(container.querySelectorAll("[data-archimate-marker]")).toHaveLength(2);
    rerender(
      <svg aria-hidden>
        <LdvArchimateMarkers
          atStart={null}
          atEnd={null}
          start={{ x: 0, y: 0, angle: 0 }}
          end={{ x: 30, y: 40, angle: 180 }}
          color={STATUS_COLORS.error}
          backdrop={SCREEN_INK.paper}
          strokeWidth={2}
        />
      </svg>,
    );
    expect(container.querySelectorAll("[data-archimate-marker]")).toHaveLength(0);
  });
});



import { ARCHIMATE_RELATIONSHIPS } from "@/features/archimate/drawio4/catalogue";


const R = ARCHIMATE_RELATIONSHIPS;
const START = { x: 10, y: 20, angle: -90 };
const END = { x: 110, y: 220, angle: 90 };

function draw(props: Partial<Parameters<typeof LdvArchimateMarkers>[0]> = {}) {
  const { container } = render(
    <svg aria-hidden>
      <LdvArchimateMarkers
        atStart={null}
        atEnd={null}
        start={START}
        end={END}
        color="red"
        backdrop="white"
        strokeWidth={1.2}
        {...props}
      />
    </svg>,
  );
  return [...container.querySelectorAll("g[data-archimate-marker]")] as SVGGElement[];
}

/** The drawn primitive inside a marker group (its only shape). */
const shapeOf = (g: Element) => g.querySelector("path, ellipse")!;

describe("LdvArchimateMarkers", () => {
  it("draws nothing for a line with no marker at either end (Association)", () => {
    expect(draw({ atStart: R.association.source, atEnd: R.association.target })).toEqual([]);
  });

  it("places each end at its live point, rotated into the terminal, scaled 1.4", () => {
    const [start, end] = draw({ atStart: R.assignment.source, atEnd: R.assignment.target });
    expect(start.getAttribute("data-archimate-marker")).toBe("oval-filled");
    // The ball is centred on its terminal, so it is drawn its radius back:
    // its foremost point, not its centre, touches the card.
    expect(start.getAttribute("transform")).toBe(
      "translate(10 20) rotate(-90) scale(1.4) translate(-3 0)",
    );
    expect(end.getAttribute("data-archimate-marker")).toBe("block-filled");
    expect(end.getAttribute("transform")).toBe(
      "translate(110 220) rotate(90) scale(1.4) translate(0 0)",
    );
    expect(start.style.pointerEvents).toBe("none");
  });

  it("keeps Assignment's whole ball outside the card it touches", () => {
    // A line entering a card's left side at (100, 50), running rightwards.
    const [ball] = draw({ atStart: null, atEnd: R.assignment.source, end: { x: 100, y: 50, angle: 0 } });
    expect(ball.getAttribute("transform")).toBe(
      "translate(100 50) rotate(0) scale(1.4) translate(-3 0)",
    );
    // So, on the page: centre at 100 - 3 × 1.4 = 95.8, radius 4.2 — from
    // 91.6 to exactly 100, the outline, and no further.
    const disc = ball.querySelector("ellipse")!;
    expect([disc.getAttribute("cx"), disc.getAttribute("rx")]).toEqual(["0", "3"]);
  });

  it("draws only the end that has a marker", () => {
    const [only] = draw({ atStart: null, atEnd: R.triggering.target });
    expect(only.getAttribute("transform")).toBe(
      "translate(110 220) rotate(90) scale(1.4) translate(0 0)",
    );
    const [first] = draw({ atStart: R.composition.source, atEnd: null });
    expect(first.getAttribute("data-archimate-marker")).toBe("diamondThin-filled-10");
    expect(first.getAttribute("transform")).toBe(
      "translate(10 20) rotate(-90) scale(1.4) translate(0 0)",
    );
  });

  it("fills a filled marker with the line colour, stroked at the line's width", () => {
    const [g] = draw({ atEnd: R.triggering.target });
    const p = shapeOf(g);
    expect(p.getAttribute("d")).toBe("M -1.1 0 L -8.1 3.5 L -8.1 -3.5 Z");
    expect(p.getAttribute("fill")).toBe("red");
    expect(p.getAttribute("stroke")).toBe("red");
    expect(Number(p.getAttribute("stroke-width"))).toBeCloseTo(1.2 / 1.4, 10);
    expect(p.getAttribute("stroke-dasharray")).toBeNull();
  });

  it("fills a closed hollow marker with the opaque backdrop, so the line beneath is hidden", () => {
    for (const marker of [R.realization.target, R.specialization.target, R.aggregation.source]) {
      const [g] = draw({ atEnd: marker });
      const p = shapeOf(g);
      expect(p.getAttribute("fill")).toBe("white");
      expect(p.getAttribute("stroke")).toBe("red");
    }
  });

  it("leaves an open marker unfilled (Serving, Access, Influence, directed Association)", () => {
    for (const marker of [
      R.serving.target,
      R.access.target,
      R.influence.target,
      R["association-directed"].target,
    ]) {
      const [g] = draw({ atEnd: marker });
      const p = shapeOf(g);
      expect(p.getAttribute("fill")).toBe("none");
      expect(p.getAttribute("stroke")).toBe("red");
    }
  });

  it("paints in whatever colour and width the line has now", () => {
    const [g] = draw({ atEnd: R.triggering.target, color: "blue", strokeWidth: 2.8 });
    const p = shapeOf(g);
    expect(p.getAttribute("fill")).toBe("blue");
    expect(p.getAttribute("stroke")).toBe("blue");
    expect(Number(p.getAttribute("stroke-width"))).toBeCloseTo(2, 10);
  });

  it("fades with a faded line, keeping a hollow marker's backdrop opaque", () => {
    const [filled] = draw({ atEnd: R.triggering.target, opacity: 0.5 });
    const fade = shapeOf(filled).parentElement!;
    expect(fade.getAttribute("stroke-opacity")).toBe("0.5");
    expect(fade.getAttribute("fill-opacity")).toBe("0.5");
    const [hollow] = draw({ atEnd: R.realization.target, opacity: 0.7 });
    const keep = shapeOf(hollow).parentElement!;
    expect(keep.getAttribute("stroke-opacity")).toBe("0.7");
    expect(keep.getAttribute("fill-opacity")).toBe("1");
    const [open] = draw({ atEnd: R.serving.target, opacity: 0.7 });
    expect(shapeOf(open).parentElement!.getAttribute("fill-opacity")).toBe("0.7");
  });

  it("adds no fade wrapper on a line at full strength", () => {
    const [g] = draw({ atEnd: R.triggering.target });
    expect(shapeOf(g).parentElement).toBe(g);
  });
});

describe("LdvArchimateMarkers with a marker the table may gain", () => {
  it("backs a hollow closed shape that is not a path, and moves a tip off the origin onto the end", async () => {
    // Today's table has no hollow oval and every tip at the origin
    // (archimateNodeShapes.test.ts); a regenerated one may have either, and the
    // marker must still close over the line and touch the end with its tip.
    vi.resetModules();
    vi.doMock("@/lib/archimateNodeShapes", async (importOriginal) => {
      const real = await importOriginal<typeof import("@/lib/archimateNodeShapes")>();
      return {
        ...real,
        ARCHIMATE_MARKERS: {
          ...real.ARCHIMATE_MARKERS,
          "oval-hollow": {
            prims: [
              { tag: "ellipse", attrs: { cx: -2, cy: 1, rx: 3, ry: 3 }, fill: "none", stroke: "ink" },
            ],
            tip: [1, 2],
            lineEnd: [-5, 0],
            filled: false,
          },
        },
      };
    });
    try {
      const { default: Fresh } = await import("./LdvArchimateMarkers");
      const { container } = render(
        <svg aria-hidden>
          <Fresh
            atStart={null}
            atEnd={{ arrow: "oval", fill: false }}
            start={START}
            end={END}
            color="red"
            backdrop="white"
            strokeWidth={1.2}
          />
        </svg>,
      );
      const g = container.querySelector("g[data-archimate-marker]")!;
      expect(g.getAttribute("data-archimate-marker")).toBe("oval-hollow");
      expect(g.getAttribute("transform")).toBe(
        "translate(110 220) rotate(90) scale(1.4) translate(-1 -2)",
      );
      const disc = g.querySelector("ellipse")!;
      expect(disc.getAttribute("fill")).toBe("white");
      expect(disc.getAttribute("stroke")).toBe("red");
    } finally {
      vi.doUnmock("@/lib/archimateNodeShapes");
      vi.resetModules();
    }
  });
});

it.each([0.7, 0.5])("fades both native arrowheads with their line at %s opacity", opacity => {
  const point = { x: 0, y: 1, angle: 90 };
  const { container } = render(<svg aria-hidden><LdvArchimateMarkers
    atStart="arrow-open" atEnd="arrow-filled" color={STATUS_COLORS.error}
    backdrop={SCREEN_INK.paper} strokeWidth={2} start={point} end={point} opacity={opacity}
  /></svg>);
  const markers = container.querySelectorAll("[data-archimate-marker]");
  expect(markers).toHaveLength(2);
  for (const marker of markers) {
    expect(marker).toHaveAttribute("stroke-opacity", String(opacity));
    expect(marker).toHaveAttribute("fill-opacity", String(opacity));
  }
});
