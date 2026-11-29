import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/hooks/useDateFormat", () => import("@/test/hooks").then((m) => m.useDateFormatModule()));

import { mockApi } from "@/test/apiMock";
import type { Comment } from "@/types";
import LatestComments from "./LatestComments";

const PATH = "/cards/card-1/comments";

function comment(id: string, over: Partial<Comment> = {}): Comment {
  return { id, card_id: "card-1", user_id: "u1", user_display_name: "Ada", content: `Comment ${id}`, replies: [], ...over };
}

beforeEach(() => mockApi.reset());

describe("LatestComments", () => {
  it("shows the two latest comments in the Comments tab's order, and not the rest", async () => {
    mockApi.on("get", PATH, [comment("c3"), comment("c2"), comment("c1")]);
    render(<LatestComments cardId="card-1" onOpen={() => {}} />);
    const first = await screen.findByText("Comment c3");
    const second = screen.getByText("Comment c2");
    expect(first.compareDocumentPosition(second) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.queryByText("Comment c1")).not.toBeInTheDocument();
    expect(screen.getByText("Comments")).toHaveClass("MuiTypography-subtitle2");
  });

  it("is a region named by its heading", async () => {
    mockApi.on("get", PATH, []);
    render(<LatestComments cardId="card-1" onOpen={() => {}} />);
    const region = await screen.findByRole("region", { name: "Comments" });
    expect(region).not.toHaveAttribute("aria-label");
    expect(region.getAttribute("aria-labelledby")).toBe(screen.getByText("Comments").id);
  });

  it("shows the tab's empty text when there are no comments", async () => {
    mockApi.on("get", PATH, []);
    render(<LatestComments cardId="card-1" onOpen={() => {}} />);
    expect(await screen.findByText("No comments yet.")).toBeInTheDocument();
  });

  it("says so when the comments cannot be read", async () => {
    mockApi.fail("get", PATH, 500);
    render(<LatestComments cardId="card-1" onOpen={() => {}} />);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.queryByText("No comments yet.")).not.toBeInTheDocument();
  });

  it("View all opens the Comments tab", async () => {
    mockApi.on("get", PATH, [comment("c1")]);
    const onOpen = vi.fn();
    render(<LatestComments cardId="card-1" onOpen={onOpen} />);
    await screen.findByText("Comment c1");
    fireEvent.click(screen.getByRole("button", { name: "View all" }));
    expect(onOpen).toHaveBeenCalledTimes(1);
  });
});
