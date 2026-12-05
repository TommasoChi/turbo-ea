import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import CardNameCell from "./CardNameCell";

const TYPE = { icon: "apps", label: "Application", color: "#0f7eb5" };

describe("CardNameCell", () => {
  it("shows the logo, the name under its test id and the type caption", () => {
    render(<CardNameCell id="A" name="Alpha" logoUpdatedAt="2026-01-01" type={TYPE} testId="n" />);
    expect(document.querySelector("img")?.getAttribute("src")).toContain("/api/v1/cards/A/logo");
    expect(screen.getByTestId("n")).toHaveTextContent("Alpha");
    expect(screen.getByText("Application")).toBeInTheDocument();
  });

  it("shows only the name for a type the metamodel does not know", () => {
    render(<CardNameCell id="A" name="Alpha" type={null} testId="n" />);
    expect(screen.getByTestId("n")).toHaveTextContent("Alpha");
    expect(document.querySelector("img")).toBeNull();
    expect(screen.queryByText("Application")).toBeNull();
  });
});
