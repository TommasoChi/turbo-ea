import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import ComingSoonPage from "./ComingSoonPage";

describe("ComingSoonPage", () => {
  it("shows the nav label it was given as its title, plus the generic not-available message", () => {
    render(<ComingSoonPage titleKey="dataFlow" />);
    expect(screen.getByText("Data Flow")).toBeInTheDocument();
    expect(screen.getByText(/isn't available yet/i)).toBeInTheDocument();
  });

  it("navigation hierarchy renders Customer Journey with its own translated construction body", () => {
    const props = { titleKey: "customerJourney", bodyKey: "comingSoon.underConstruction" };
    render(<ComingSoonPage {...props} />);
    expect(screen.getByRole("heading", { name: "Customer Journey" })).toBeInTheDocument();
    expect(screen.getByText("This page is under construction.")).toBeInTheDocument();
    expect(screen.queryByText(/isn't available yet/i)).not.toBeInTheDocument();
  });
});
