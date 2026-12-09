import { render } from "@testing-library/react";
import { expect, it } from "vitest";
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
