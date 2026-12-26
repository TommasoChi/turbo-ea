import { screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { mockApi } from "@/test/apiMock";
import { renderWithProviders } from "@/test/render";
import SaveReportDialog from "./SaveReportDialog";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));

it.each([0, 1])("saves a report with a PNG data URL 2 MiB plus %i bytes long", async (extra) => {
  mockApi.reset();
  mockApi.on("post", "/saved-reports", { id: "report" });
  const image = "data:image/png;base64,".padEnd(2 * 1024 * 1024 + extra, "a");
  const saved = vi.fn();
  const { user } = renderWithProviders(
    <SaveReportDialog
      open
      onClose={vi.fn()}
      onSaved={saved}
      config={{}}
      reportType="portfolio"
      thumbnail={image}
    />,
  );
  await user.type(screen.getByRole("textbox", { name: /name/i }), "Portfolio");
  await user.click(screen.getByRole("button", { name: /Save$/ }));
  await waitFor(() => expect(saved).toHaveBeenCalledWith("report"));
  const body = mockApi.callsOf("post", "/saved-reports")[0].body as {
    name: string;
    thumbnail: string | null;
  };
  expect(body.name).toBe("Portfolio");
  expect(body.thumbnail?.length ?? null).toBe(extra ? null : image.length);
});
