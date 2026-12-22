import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/api/client";
import AutomationNoticeDetail from "./AutomationNoticeDetail";

vi.mock("@/api/client", () => ({ api: { get: vi.fn() } }));

const reply = (...names: string[]) => ({
  items: names.map((name) => ({ id: name.toLowerCase(), name })),
});

function renderDetail(data: Record<string, unknown>, onOpenCard?: (id: string) => void) {
  return render(<AutomationNoticeDetail data={data} onOpenCard={onOpenCard} />);
}

const data = (over: Record<string, unknown> = {}) => ({
  rule_id: "r1",
  rule_name: "Costly applications",
  count: 2,
  card_ids: ["billing", "crm"],
  ...over,
});

describe("AutomationNoticeDetail", () => {
  beforeEach(() => {
    vi.mocked(api.get).mockReset().mockResolvedValue(reply("Billing", "CRM"));
  });

  it("shows the rule's name, the count and one chip per card", async () => {
    renderDetail(data());
    expect(screen.getByText("Costly applications")).toBeInTheDocument();
    expect(screen.getByText("2 cards")).toBeInTheDocument();
    expect(await screen.findByText("Billing")).toBeInTheDocument();
    expect(screen.getByText("CRM")).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("/cards?ids=billing%2Ccrm", expect.anything());
    expect(screen.queryByText(/more$/)).not.toBeInTheDocument();
  });

  it("words a single card in the singular", () => {
    renderDetail(data({ count: 1, card_ids: ["billing"] }));
    expect(screen.getByText("1 card")).toBeInTheDocument();
  });

  it("shows nothing for a card the reader can no longer read", async () => {
    vi.mocked(api.get).mockResolvedValue(reply("Billing"));
    renderDetail(data());
    expect(await screen.findByText("Billing")).toBeInTheDocument();
    expect(screen.queryByText("CRM")).not.toBeInTheDocument();
    expect(screen.queryByText("crm")).not.toBeInTheDocument();
    expect(screen.queryByText(/more$/)).not.toBeInTheDocument();
  });

  it("ends with +k more when the count is larger than the ids sent", async () => {
    renderDetail(data({ count: 53 }));
    expect(await screen.findByText("+51 more")).toBeInTheDocument();
  });

  it("opens a card from its chip when the reader may", async () => {
    const onOpenCard = vi.fn();
    renderDetail(data(), onOpenCard);
    await userEvent.setup().click(await screen.findByRole("button", { name: "Billing" }));
    expect(onOpenCard).toHaveBeenCalledWith("billing");
  });

  it("asks for nothing when the payload holds no ids", async () => {
    renderDetail({ rule_name: "Old" });
    await waitFor(() => expect(screen.getByText("Old")).toBeInTheDocument());
    expect(api.get).not.toHaveBeenCalled();
    expect(screen.queryByText(/card/)).not.toBeInTheDocument();
  });
});
