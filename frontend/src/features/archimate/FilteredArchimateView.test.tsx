import { fireEvent, screen } from "@testing-library/react";
import { renderWithProviders } from "@/test/render";
import FilteredArchimateView from "./FilteredArchimateView";

it("draws only the projection, including a vertical offset label, with pan and zoom only", () => {
  const { container } = renderWithProviders(
    <FilteredArchimateView
      view={{
        nodes: [
          {
            id: "a",
            element_type: "ApplicationComponent",
            label: "Readable app",
            x: 0,
            y: 0,
            width: 120,
            height: 60,
            fill: [21, 43, 65],
            border: [87, 109, 131],
            text: {
              font: "Georgia",
              size: 18,
              color: [153, 175, 197],
              horizontal: "right",
              vertical: "bottom",
            },
          },
          {
            id: "b",
            element_type: "ApplicationComponent",
            label: "Other app",
            x: 300,
            y: 0,
            width: 120,
            height: 60,
          },
        ],
        connections: [
          {
            id: "edge",
            source_id: "a",
            target_id: "b",
            relationship_type: "Serving",
            label: "Permitted serving",
            bendpoints: [],
            label_dx: -20,
            label_dy: 40,
            label_orientation: "vertical",
            line_color: [12, 34, 56],
          },
        ],
      }}
    />,
  );
  const label = screen.getByText("Permitted serving");
  expect(label).toHaveAttribute("transform", "rotate(-90 190 70)");
  expect(container.querySelector("path[data-connection]")).toHaveAttribute("stroke", "#0c2238");
  expect(container.querySelector("path[data-connection]")).toHaveAttribute("d", "M120 30 L300 30");
  expect(container.querySelector("path[fill='#152b41']")).toHaveAttribute("stroke", "#576d83");
  expect(container.querySelector("text[font-family='Georgia, sans-serif']")).toHaveAttribute(
    "fill",
    "#99afc5",
  );
  expect(container.querySelector("marker path")).toHaveAttribute("stroke", "#0c2238");
  expect(
    screen.queryByRole("button", { name: /save|export|sync|undo|import/i }),
  ).not.toBeInTheDocument();
  const svg = screen.getByRole("img");
  const initial = svg.getAttribute("viewBox");
  fireEvent.click(screen.getByRole("button", { name: "Zoom in" }));
  expect(svg.getAttribute("viewBox")).not.toBe(initial);
  fireEvent.click(screen.getByRole("button", { name: "Fit to screen" }));
  expect(svg.getAttribute("viewBox")).toBe(initial);
  vi.stubGlobal("PointerEvent", MouseEvent);
  Object.defineProperty(svg, "setPointerCapture", { value: vi.fn() });
  vi.spyOn(svg, "getBoundingClientRect").mockReturnValue({ width: 600, height: 400 } as DOMRect);
  fireEvent.pointerDown(svg, { clientX: 20, clientY: 30 });
  fireEvent.pointerMove(svg, { clientX: 60, clientY: 70 });
  expect(svg.getAttribute("viewBox")).not.toBe(initial);
  fireEvent.pointerUp(svg);
  const panned = svg.getAttribute("viewBox");
  fireEvent.pointerMove(svg, { clientX: 80, clientY: 90 });
  expect(svg.getAttribute("viewBox")).toBe(panned);
  vi.unstubAllGlobals();
});

it("shows a generic empty state without hidden counts", () => {
  renderWithProviders(<FilteredArchimateView view={{ nodes: [], connections: [] }} />);
  expect(screen.getByText("No visible content is available in this diagram.")).toBeInTheDocument();
  expect(screen.queryByRole("img")).not.toBeInTheDocument();
});
