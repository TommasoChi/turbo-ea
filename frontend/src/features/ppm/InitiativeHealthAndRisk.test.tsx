import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/hooks/useDateFormat", () => import("@/test/hooks").then((m) => m.useDateFormatModule()));
vi.mock("./StatusReportDialog", () => ({
  default: ({ initiativeId, report, onSaved, onClose }: { initiativeId: string; report?: unknown; onSaved: () => void; onClose: () => void }) => (
    <div role="dialog" aria-label="report editor" data-initiative={initiativeId} data-edit={String(!!report)}>
      <button onClick={onSaved}>save report</button>
      <button onClick={onClose}>close editor</button>
    </div>
  ),
}));

import { mockApi } from "@/test/apiMock";
import { InitiativeHealthGroup, InitiativeRiskGroup } from "./InitiativeHealthAndRisk";

const BASE = "/ppm/initiatives/i1";

function renderIt(props: { canManage?: boolean; onManageRisks?: () => void; onChanged?: () => void } = {}) {
  const { onManageRisks = () => {}, onChanged = () => {}, canManage } = props;
  return render(
    <>
      <InitiativeHealthGroup initiativeId="i1" revision={0} canManage={canManage} onChanged={onChanged} />
      <InitiativeRiskGroup initiativeId="i1" revision={0} canManage={canManage} onManageRisks={onManageRisks} />
    </>,
  );
}

beforeEach(() => {
  mockApi.reset();
  mockApi.on("get", BASE + "/reports", [
    { id: "r1", report_date: "2026-03-01", created_at: "x", schedule_health: "onTrack", scope_health: "onTrack", cost_health: "atRisk", summary: "Latest words", accomplishments: "", next_steps: "" },
  ]);
  mockApi.on("get", BASE + "/risks", []);
});

describe("InitiativeHealthAndRisk", () => {
  it("each group stands alone: the health group reads no risks and the risk group no reports", async () => {
    render(<InitiativeHealthGroup initiativeId="i1" revision={0} onChanged={() => {}} />);
    expect(await screen.findByText("Latest words")).toBeInTheDocument();
    expect(screen.queryByText("Risk Management")).not.toBeInTheDocument();
    expect(mockApi.calls.some((c) => c.path.endsWith("/risks"))).toBe(false);
  });

  it("the risk group reads no status reports", async () => {
    render(<InitiativeRiskGroup initiativeId="i1" revision={0} onManageRisks={() => {}} />);
    expect(await screen.findByText("No risks yet")).toBeInTheDocument();
    expect(screen.queryByText("Health Summary")).not.toBeInTheDocument();
    expect(mockApi.calls.some((c) => c.path.endsWith("/reports"))).toBe(false);
  });

  it("shows the latest report in Health Summary and the risks in Risk Management", async () => {
    renderIt({ canManage: true });
    expect(await screen.findByText("Latest words")).toBeInTheDocument();
    expect(screen.getByText("Health Summary")).toBeInTheDocument();
    expect(await screen.findByText("Risk Management")).toBeInTheDocument();
    expect(await screen.findByText("No risks yet")).toBeInTheDocument();
  });

  it("both group titles are drawn as attribute group headers", async () => {
    renderIt();
    expect(await screen.findByText("Health Summary")).toHaveClass("MuiTypography-subtitle2");
    expect(await screen.findByText("Risk Management")).toHaveClass("MuiTypography-subtitle2");
  });

  it("draws the Cost dot from the report and reads no schedule", async () => {
    renderIt();
    expect(await screen.findByText("Cost")).toBeInTheDocument();
    expect(mockApi.calls.some((c) => c.path.endsWith("/schedule"))).toBe(false);
  });

  it("shows the error instead of claiming there are no reports", async () => {
    mockApi.fail("get", BASE + "/reports", 500);
    renderIt();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.queryByText("No status reports yet")).not.toBeInTheDocument();
    expect(await screen.findByText("No risks yet")).toBeInTheDocument();
  });

  it("keeps the section headers and Manage buttons above a failed read", async () => {
    mockApi.fail("get", BASE + "/reports", 500);
    mockApi.fail("get", BASE + "/risks", 500);
    const onManageRisks = vi.fn();
    renderIt({ canManage: true, onManageRisks });
    expect(await screen.findAllByRole("alert")).toHaveLength(2);
    expect(screen.getByText("Health Summary")).toBeInTheDocument();
    expect(screen.getByText("Risk Management")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /manage risks/i }));
    expect(onManageRisks).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: /manage health summary/i }));
    expect(await screen.findByRole("dialog", { name: "report editor" })).toBeInTheDocument();
  });

  it("offers no Manage button above a failed read without canManage", async () => {
    mockApi.fail("get", BASE + "/reports", 500);
    mockApi.fail("get", BASE + "/risks", 500);
    renderIt({ canManage: false });
    expect(await screen.findAllByRole("alert")).toHaveLength(2);
    expect(screen.getByText("Health Summary")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /manage/i })).not.toBeInTheDocument();
  });

  it("shows the error instead of loading risks forever", async () => {
    mockApi.fail("get", BASE + "/risks", 500);
    renderIt();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.queryByText("Loading risks…")).not.toBeInTheDocument();
    expect(await screen.findByText("Latest words")).toBeInTheDocument();
  });

  it("opens the report editor in create mode and refreshes the reports after a save", async () => {
    const onChanged = vi.fn();
    renderIt({ canManage: true, onChanged });
    fireEvent.click(await screen.findByRole("button", { name: /manage health summary/i }));
    const dialog = await screen.findByRole("dialog", { name: "report editor" });
    expect(dialog).toHaveAttribute("data-initiative", "i1");
    expect(dialog).toHaveAttribute("data-edit", "false");
    fireEvent.click(screen.getByRole("button", { name: "save report" }));
    expect(onChanged).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("closes the editor without a refresh when it is dismissed", async () => {
    const onChanged = vi.fn();
    renderIt({ canManage: true, onChanged });
    fireEvent.click(await screen.findByRole("button", { name: /manage health summary/i }));
    fireEvent.click(await screen.findByRole("button", { name: "close editor" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(onChanged).not.toHaveBeenCalled();
  });

  it("calls onManageRisks from the Risk Management Manage button", async () => {
    const onManageRisks = vi.fn();
    renderIt({ canManage: true, onManageRisks });
    fireEvent.click(await screen.findByRole("button", { name: /manage risks/i }));
    expect(onManageRisks).toHaveBeenCalledTimes(1);
  });

  it("offers no Manage button without canManage", async () => {
    renderIt({ canManage: false });
    expect(await screen.findByText("Latest words")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /manage/i })).not.toBeInTheDocument();
  });

  it("reads both again when the revision changes", async () => {
    const view = renderIt();
    await screen.findByText("Latest words");
    const reads = () => mockApi.calls.filter((c) => c.method === "get").length;
    const before = reads();
    view.rerender(
      <>
        <InitiativeHealthGroup initiativeId="i1" revision={1} onChanged={() => {}} />
        <InitiativeRiskGroup initiativeId="i1" revision={1} onManageRisks={() => {}} />
      </>,
    );
    await waitFor(() => expect(reads()).toBe(before + 2));
  });
});
