import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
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
