/**
 * PpmHome — the /ppm tab container (Building cost + Portfolio).
 *
 * Both tab bodies are lazy and heavy, so they are stubbed: what is pinned is
 * which one renders for a given `?tab=`, that switching tabs rewrites the URL
 * (Building cost is the default and carries no `tab`), and that the active tab
 * names the page.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, screen, waitFor } from "@testing-library/react";
import { useLocation, useNavigate, useNavigationType } from "react-router";

vi.mock("@/features/ppm/PpmPortfolio", () => ({ default: () => <div data-testid="ppm-portfolio" /> }));
vi.mock("@/features/ppm/BuildCostReport", () => ({
  default: () => <div data-testid="build-cost" />,
}));

import { renderWithProviders, userWith } from "@/test/render";
import { resetPageTitle, usePageTitleSlots } from "@/hooks/usePageTitle";
import i18n from "@/i18n";
import PpmHome from "./PpmHome";

function Probe() {
  const location = useLocation();
  const navigationType = useNavigationType();
  const navigate = useNavigate();
  const { section } = usePageTitleSlots();
  return (
    <>
      <div data-testid="search">{location.search}</div>
      <div data-testid="nav-type">{navigationType}</div>
      <div data-testid="section">{section?.text ?? ""}</div>
      {/* A link elsewhere in the app pointing at a tab while the page is open. */}
      <button onClick={() => navigate("/ppm?tab=portfolio")}>go to Portfolio</button>
      <button onClick={() => navigate("/ppm")}>go to Building cost</button>
    </>
  );
}

function renderHome(route = "/ppm", user?: ReturnType<typeof userWith>) {
  return renderWithProviders(
    <>
      <PpmHome />
      <Probe />
    </>,
    { route, routes: [{ path: "/ppm" }], ...(user ? { user } : {}) },
  );
}

beforeEach(() => {
  resetPageTitle();
});

describe("PpmHome", () => {
  it.each([["/ppm"], ["/ppm?tab=ea-delivery"], ["/ppm?tab=nope"]])(
    "opens Building cost with no tab, with tab=ea-delivery and with an unknown tab (%s)",
    async (route) => {
      renderHome(route);
      expect(await screen.findByTestId("build-cost")).toBeInTheDocument();
      expect(screen.queryByTestId("ppm-portfolio")).not.toBeInTheDocument();
      expect(screen.getByRole("tab", { name: /Building cost/ })).toHaveAttribute("aria-selected", "true");
      expect(screen.getByTestId("section")).toHaveTextContent("Building cost");
    },
  );

  it("Building cost is the first tab for every ppm.view user, with no EA Delivery tab", async () => {
    renderHome("/ppm", userWith("ppm.view"));
    expect(await screen.findByTestId("build-cost")).toBeInTheDocument();
    const tabs = screen.getAllByRole("tab");
    expect(tabs).toHaveLength(2);
    expect(tabs[0]).toHaveAccessibleName(/Building cost/);
    expect(tabs[1]).toHaveAccessibleName(/Portfolio/);
    expect(screen.queryByRole("tab", { name: /EA Delivery/ })).not.toBeInTheDocument();
  });

  it("opens Portfolio at tab=portfolio", async () => {
    renderHome("/ppm?tab=portfolio");
    expect(await screen.findByTestId("ppm-portfolio")).toBeInTheDocument();
    expect(screen.queryByTestId("build-cost")).not.toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Portfolio/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByTestId("section")).toHaveTextContent("Portfolio");
  });

  it("choosing Portfolio writes tab=portfolio, keeps the board params and drops saved_report_id", async () => {
    const { user } = renderHome("/ppm?groupBy=Organization&saved_report_id=r1");
    await screen.findByTestId("build-cost");

    await user.click(screen.getByRole("tab", { name: /Portfolio/ }));
    expect(await screen.findByTestId("ppm-portfolio")).toBeInTheDocument();
    const search = screen.getByTestId("search");
    expect(search).toHaveTextContent("groupBy=Organization");
    expect(search).toHaveTextContent("tab=portfolio");
    expect(search).not.toHaveTextContent("saved_report_id");
    await waitFor(() => expect(screen.getByTestId("section")).toHaveTextContent("Portfolio"));
  });

  it("choosing Building cost deletes tab and drops saved_report_id", async () => {
    const { user } = renderHome("/ppm?tab=portfolio&groupBy=Organization&saved_report_id=r1");
    await screen.findByTestId("ppm-portfolio");

    await user.click(screen.getByRole("tab", { name: /Building cost/ }));
    expect(await screen.findByTestId("build-cost")).toBeInTheDocument();
    expect(screen.getByTestId("search")).toHaveTextContent("?groupBy=Organization");
    expect(screen.getByTestId("search")).not.toHaveTextContent("tab=");
    expect(screen.getByTestId("search")).not.toHaveTextContent("saved_report_id");
  });

  it("replaces the history entry when switching tabs instead of pushing one", async () => {
    const { user } = renderHome();
    await screen.findByTestId("build-cost");
    expect(screen.getByTestId("nav-type")).toHaveTextContent("POP");
    await user.click(screen.getByRole("tab", { name: /Portfolio/ }));
    expect(await screen.findByTestId("ppm-portfolio")).toBeInTheDocument();
    expect(screen.getByTestId("nav-type")).toHaveTextContent("REPLACE");
  });

  it("follows the URL when it changes under the open page", async () => {
    const { user } = renderHome();
    await screen.findByTestId("build-cost");

    await user.click(screen.getByRole("button", { name: "go to Portfolio" }));
    expect(await screen.findByTestId("ppm-portfolio")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Portfolio/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.queryByTestId("build-cost")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "go to Building cost" }));
    expect(await screen.findByTestId("build-cost")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Building cost/ })).toHaveAttribute("aria-selected", "true");
  });

  it("relabels the tabs and the page section when the language changes", async () => {
    renderHome("/ppm?tab=portfolio");
    await screen.findByTestId("ppm-portfolio");
    try {
      await act(async () => {
        await i18n.changeLanguage("es");
      });
      expect(screen.getByRole("tab", { name: /Portafolio/ })).toHaveAttribute("aria-selected", "true");
      expect(screen.getByRole("tab", { name: /Coste de construcción/ })).toHaveAttribute(
        "aria-selected",
        "false",
      );
      await waitFor(() => expect(screen.getByTestId("section")).toHaveTextContent("Portafolio"));
    } finally {
      await act(async () => {
        await i18n.changeLanguage("en");
      });
    }
  });
});
