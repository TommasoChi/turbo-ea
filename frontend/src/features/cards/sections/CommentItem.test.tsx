import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/hooks/useDateFormat", () => import("@/test/hooks").then((m) => m.useDateFormatModule()));

import type { Comment } from "@/types";
import CommentItem from "./CommentItem";

const comment: Comment = {
  id: "c1",
  card_id: "card-1",
  user_id: "u1",
  user_display_name: "Ada",
  content: "<b>x</b> https://e.example",
  replies: [],
};

describe("CommentItem", () => {
  it("renders comment HTML as text and links the URL to a new tab", () => {
    const { container } = render(<CommentItem comment={comment} />);
    expect(screen.getByText(/<b>x<\/b>/)).toBeInTheDocument();
    expect(container.querySelector("b")).toBeNull();
    const link = screen.getByRole("link", { name: "https://e.example" });
    expect(link).toHaveAttribute("target", "_blank");
    expect(link.getAttribute("rel")).toContain("noopener");
    expect(link.getAttribute("rel")).toContain("noreferrer");
  });
});
