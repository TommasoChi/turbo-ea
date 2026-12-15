import { act, renderHook, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { useArchimateVersion } from "./useArchimateVersion";

describe("useArchimateVersion", () => {
  it("defaults to keeping the draft and discards only after confirmation", async () => {
    const user = userEvent.setup();
    const discard = vi.fn();
    const hook = renderHook(() => useArchimateVersion("3.2"));
    act(() => hook.result.current.requestVersion("4.0", true, false, discard));
    const view = render(hook.result.current.confirmation);
    expect(screen.getByRole("button", { name: "Keep editing" })).toHaveFocus();
    await user.click(screen.getByRole("button", { name: "Keep editing" }));
    expect(hook.result.current.version).toBe("3.2");
    expect(discard).not.toHaveBeenCalled();
    act(() => hook.result.current.requestVersion("4.0", true, false, discard));
    view.rerender(hook.result.current.confirmation);
    await user.click(screen.getByRole("button", { name: "Discard and switch" }));
    expect(hook.result.current.version).toBe("4.0");
    expect(discard).toHaveBeenCalledOnce();
  });
  it("restores keyboard focus to the version trigger after keeping the draft", async () => {
    function Form() {
      const version = useArchimateVersion("3.2");
      return (
        <>
          <button onClick={() => version.requestVersion("4.0", true, false, vi.fn())}>4.0</button>
          <button>Next field</button>
          {version.confirmation}
        </>
      );
    }
    const user = userEvent.setup();
    render(<Form />);
    const trigger = screen.getByRole("button", { name: "4.0" });
    await user.tab();
    await user.keyboard(" ");
    expect(screen.getByRole("button", { name: "Keep editing" })).toHaveFocus();
    await user.keyboard("{Enter}");
    await waitFor(() => expect(trigger).toHaveFocus());
    await user.tab();
    expect(screen.getByRole("button", { name: "Next field" })).toHaveFocus();
  });
  it("locks while busy and never deselects or resets a clean same-version draft", () => {
    const discard = vi.fn();
    const hook = renderHook(() => useArchimateVersion("3.2"));
    act(() => hook.result.current.requestVersion("4.0", true, true, discard));
    expect(hook.result.current.version).toBe("3.2");
    act(() => hook.result.current.requestVersion("3.2", false, false, discard));
    expect(discard).not.toHaveBeenCalled();
  });
  it("seeds a reopened child from the new parent independently", () => {
    const parent = renderHook(() => useArchimateVersion("4.0"));
    const child = renderHook(() => useArchimateVersion(parent.result.current.version));
    act(() => child.result.current.requestVersion("3.2", false, false, vi.fn()));
    expect(parent.result.current.version).toBe("4.0");
    child.unmount();
    act(() => parent.result.current.requestVersion("3.2", false, false, vi.fn()));
    const reopened = renderHook(() => useArchimateVersion(parent.result.current.version));
    expect(reopened.result.current.version).toBe("3.2");
  });
  it("confirms navigation without changing the selected profile", async () => {
    const user = userEvent.setup();
    const navigate = vi.fn();
    function Form() {
      const profile = useArchimateVersion("4.0");
      return <><button onClick={() => profile.requestNavigation(navigate, true, false)}>Other tab</button><span>{profile.version}</span>{profile.confirmation}</>;
    }
    render(<Form />);
    await user.click(screen.getByRole("button", { name: "Other tab" }));
    await user.click(screen.getByRole("button", { name: "Keep editing" }));
    expect(navigate).not.toHaveBeenCalled();
    await user.click(await screen.findByRole("button", { name: "Other tab" }));
    await user.click(screen.getByRole("button", { name: "Discard and switch" }));
    expect(navigate).toHaveBeenCalledOnce();
    expect(screen.getByText("4.0")).toBeInTheDocument();
  });

});
