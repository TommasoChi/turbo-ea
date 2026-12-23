import { StrictMode } from "react";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

/**
 * End-to-end pin for where an unauthenticated deep link lands.
 *
 * The whole deep-link feature rests on a contract that was previously
 * untested: `App`'s unauthenticated catch-all renders `LoginPage` *in place*,
 * without navigating, so the URL the user asked for survives an email/password
 * sign-in. These tests fail if anyone turns that catch-all into a redirect.
 */

vi.mock("@/api/client", () => ({
  api: { get: vi.fn().mockResolvedValue([]), post: vi.fn(), put: vi.fn(), delete: vi.fn() },
  auth: {
    login: vi.fn(),
    register: vi.fn(),
    me: vi.fn(),
    refresh: vi.fn(),
    logout: vi.fn(),
    ssoConfig: vi.fn().mockResolvedValue({ enabled: false }),
    ssoCallback: vi.fn(),
    setPassword: vi.fn(),
    validateResetToken: vi.fn(),
    proxySession: vi.fn().mockRejectedValue(new Error("no proxy")),
  },
  setToken: vi.fn(),
  clearToken: vi.fn(),
  hasToken: vi.fn(),
  setAuthenticated: vi.fn(),
  isAuthenticated: vi.fn().mockReturnValue(false),
  getRaw: vi.fn(),
  upload: vi.fn(),
  ApiError: class ApiError extends Error {},
}));

vi.mock("@/api/bootstrap", () => ({
  primeBootstrap: vi.fn().mockResolvedValue(undefined),
  resetBootstrap: vi.fn(),
}));

// Module flags are irrelevant to most tests here — permission gating is what is
// under test, and the real ModuleGate would otherwise sit on its loading
// spinner forever. The value-chain tests flip `gate.real` to exercise it.
const gate = vi.hoisted(() => ({ real: false }));
vi.mock("@/components/ModuleGate", async () => {
  const actual = await vi.importActual<typeof import("@/components/ModuleGate")>(
    "@/components/ModuleGate",
  );
  const Real = actual.default;
  return {
    default: (props: React.ComponentProps<typeof Real>) =>
      gate.real ? <Real {...props} /> : <>{props.children}</>,
  };
});
vi.mock("@/hooks/useValueChainEnabled", () =>
  import("@/test/hooks").then((m) => m.useValueChainEnabledModule()),
);
vi.mock("@/hooks/useArchimateEnabled", () =>
  import("@/test/hooks").then((m) => m.useArchimateEnabledModule()),
);
vi.mock("@/hooks/useBpmEnabled", () =>
  import("@/test/hooks").then((m) => m.useBpmEnabledModule()),
);

// Stub the lazy pages these tests reach, so AG Grid / ECharts stay out of
// the suite. The value-chain stubs record mounting: a gated page must never
// mount (it would fire its API calls on mount).
const mounted = vi.hoisted(() => ({
  valueChain: vi.fn(),
  valueStream: vi.fn(),
  archimateSandbox: vi.fn(),
  archimateEditor: vi.fn(),
}));
vi.mock("@/features/dashboard/Dashboard", () => ({
  default: () => <div>dashboard page</div>,
}));
vi.mock("@/features/ppm/PpmHome", () => ({
  default: () => <div>ppm page</div>,
}));
vi.mock("@/features/value-chain/ValueChainPage", () => ({
  default: () => {
    mounted.valueChain();
    return <div>value chain page</div>;
  },
}));
vi.mock("@/features/value-chain/ValueStreamPage", () => ({
  default: () => {
    mounted.valueStream();
    return <div>value stream page</div>;
  },
}));

vi.mock("@/features/archimate/ArchimateSandboxPage", () => ({
  default: () => {
    mounted.archimateSandbox();
    return <div>archimate sandbox page</div>;
  },
}));
vi.mock("@/features/archimate/ArchimateEditorPage", () => ({
  default: () => {
    mounted.archimateEditor();
    return <div>archimate editor page</div>;
  },
}));

import { api, auth } from "@/api/client";
import i18n from "@/i18n";
import { registerCustomLocale } from "@/i18n/customLocaleRegistry";
import { hookState } from "@/test/hooks";

import App from "./App";

const MEMBER = {
  id: "u1",
  email: "member@example.com",
  display_name: "Member",
  role: "member",
  is_active: true,
  permissions: { "ppm.view": true, "inventory.view": true },
};

const NO_PPM = { ...MEMBER, permissions: { "inventory.view": true } };

beforeEach(() => {
  vi.clearAllMocks();
  gate.real = false;
  hookState.reset();
  sessionStorage.clear();
  window.history.pushState({}, "", "/ppm");
});

describe("navigation hierarchy Customer Journey route", () => {
  const route = "/business-architecture/customer-journey";

  beforeEach(() => {
    gate.real = true;
    window.history.pushState({}, "", route);
  });

  it("renders the construction page at the authenticated deep link", async () => {
    vi.mocked(auth.me).mockResolvedValue({ ...MEMBER, permissions: { "bpm.view": true } });
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Customer Journey" })).toBeInTheDocument();
    expect(screen.getByText("This page is under construction.")).toBeInTheDocument();
    expect(window.location.pathname).toBe(route);
  });

  it("denies the deep link without bpm.view", async () => {
    vi.mocked(auth.me).mockResolvedValue(NO_PPM);
    render(<App />);
    expect(await screen.findByText("Access denied")).toBeInTheDocument();
    expect(screen.queryByText("This page is under construction.")).not.toBeInTheDocument();
    expect(window.location.pathname).toBe(route);
  });

  it("uses the BPM module gate before rendering the construction page", async () => {
    hookState.bpm = { bpmEnabled: false, bpmLoaded: true };
    vi.mocked(auth.me).mockResolvedValue({ ...MEMBER, permissions: { "bpm.view": true } });
    render(<App />);
    expect(await screen.findByText("BPM is disabled")).toBeInTheDocument();
    expect(screen.queryByText("This page is under construction.")).not.toBeInTheDocument();
  });
});

describe("deep link through sign-in", () => {
  it("shows the login form at the requested URL, without redirecting", async () => {
    vi.mocked(auth.me).mockRejectedValue(new Error("Unauthorized"));

    render(<App />);

    expect(await screen.findByLabelText(/email/i)).toBeInTheDocument();
    expect(window.location.pathname).toBe("/ppm");
  });

  it("lands on the requested page after an email/password sign-in", async () => {
    vi.mocked(auth.me).mockRejectedValueOnce(new Error("Unauthorized"));
    const user = userEvent.setup();

    render(<App />);

    await screen.findByLabelText(/email/i);

    vi.mocked(auth.login).mockResolvedValue({ access_token: "tok" });
    vi.mocked(auth.me).mockResolvedValue(MEMBER);

    await user.type(screen.getByLabelText(/email/i), "member@example.com");
    await user.type(screen.getByLabelText(/password/i), "hunter2");
    await user.click(screen.getByRole("button", { name: /^login$/i }));

    expect(await screen.findByText("ppm page")).toBeInTheDocument();
    expect(window.location.pathname).toBe("/ppm");
  });

  it("shows Access denied at that URL when the role cannot open the page", async () => {
    vi.mocked(auth.me).mockRejectedValueOnce(new Error("Unauthorized"));
    const user = userEvent.setup();

    render(<App />);

    await screen.findByLabelText(/email/i);

    vi.mocked(auth.login).mockResolvedValue({ access_token: "tok" });
    vi.mocked(auth.me).mockResolvedValue(NO_PPM);

    await user.type(screen.getByLabelText(/email/i), "member@example.com");
    await user.type(screen.getByLabelText(/password/i), "hunter2");
    await user.click(screen.getByRole("button", { name: /^login$/i }));

    expect(await screen.findByText("Access denied")).toBeInTheDocument();
    expect(screen.queryByText("ppm page")).not.toBeInTheDocument();
    expect(window.location.pathname).toBe("/ppm");
  });

  describe("value chain routes", () => {
    const VC_USER = { ...MEMBER, permissions: { "bpm.value_chain": true } };
    const apiPaths = () => vi.mocked(api.get).mock.calls.map((c) => String(c[0]));

    beforeEach(() => {
      gate.real = true;
    });

    it.each([
      ["/value-chain", "value chain page"],
      ["/value-chain/value-stream", "value stream page"],
    ])("renders %s for bpm.value_chain with the module on", async (path, text) => {
      window.history.pushState({}, "", path);
      vi.mocked(auth.me).mockResolvedValue(VC_USER);

      render(<App />);

      expect(await screen.findByText(text)).toBeInTheDocument();
    });

    it("shows the disabled card with the BPM settings link and never mounts the page when the module is off", async () => {
      hookState.valueChain = {
        valueChainEnabled: false,
        valueChainRawEnabled: false,
        valueChainLoaded: true,
      };
      window.history.pushState({}, "", "/value-chain");
      vi.mocked(auth.me).mockResolvedValue(VC_USER);
      const user = userEvent.setup();

      render(<App />);

      const open = await screen.findByRole("button", { name: /Open settings/ });
      expect(mounted.valueChain).not.toHaveBeenCalled();
      expect(apiPaths().filter((p) => p.includes("value-chain"))).toEqual([]);

      await user.click(open);
      await waitFor(() => {
        expect(window.location.pathname + window.location.search).toBe("/admin/settings?tab=bpm");
      });
      expect(mounted.valueChain).not.toHaveBeenCalled();
    });

    it("shows Access denied to a user with bpm.view but not bpm.value_chain, and the page never mounts", async () => {
      window.history.pushState({}, "", "/value-chain/value-stream");
      vi.mocked(auth.me).mockResolvedValue({ ...MEMBER, permissions: { "bpm.view": true } });

      render(<App />);

      expect(await screen.findByText("Access denied")).toBeInTheDocument();
      expect(mounted.valueStream).not.toHaveBeenCalled();
    });

    it("lets permission outrank the module flag: Access denied, not the disabled card, when both fail", async () => {
      hookState.valueChain = {
        valueChainEnabled: false,
        valueChainRawEnabled: false,
        valueChainLoaded: true,
      };
      window.history.pushState({}, "", "/value-chain");
      vi.mocked(auth.me).mockResolvedValue({ ...MEMBER, permissions: { "bpm.view": true } });

      render(<App />);

      expect(await screen.findByText("Access denied")).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /Open settings/ })).not.toBeInTheDocument();
      expect(mounted.valueChain).not.toHaveBeenCalled();
    });
  });

  describe("archimate sandbox routes", () => {
    // admin.settings opens the sandbox list; the editor (:id) needs an
    // ArchiMate manage key on some layer — this user holds both.
    const ADMIN_SETTINGS = {
      ...MEMBER,
      permissions: { "admin.settings": true, "archimatediagrams.business.manage": true },
    };

    beforeEach(() => {
      gate.real = true;
      hookState.archimate = { archimateEnabled: true, archimateLoaded: true };
    });

    it.each([
      ["/admin/architectureStudio", "archimate sandbox page"],
      ["/admin/architectureStudio/d1", "archimate editor page"],
    ])("renders %s for admin.settings with the module on", async (path, text) => {
      window.history.pushState({}, "", path);
      vi.mocked(auth.me).mockResolvedValue(ADMIN_SETTINGS);

      render(<App />);

      expect(await screen.findByText(text)).toBeInTheDocument();
    });

    it.each(["/admin/architectureStudio", "/admin/architectureStudio/d1"])(
      "shows the disabled card at %s and never mounts the page when the module is off",
      async (path) => {
        hookState.archimate = { archimateEnabled: false, archimateLoaded: true };
        window.history.pushState({}, "", path);
        vi.mocked(auth.me).mockResolvedValue(ADMIN_SETTINGS);
        const user = userEvent.setup();

        render(<App />);

        const open = await screen.findByRole("button", { name: /Open settings/ });
        expect(screen.getByRole("heading", { name: /Architecture Studio/ })).toBeInTheDocument();
        await user.click(open);
        await waitFor(() => expect(window.location.pathname).toBe("/admin/settings"));
        expect(mounted.archimateSandbox).not.toHaveBeenCalled();
        expect(mounted.archimateEditor).not.toHaveBeenCalled();
      },
    );

    it.each(["/admin/architectureStudio", "/admin/architectureStudio/d1"])(
      "shows Access denied at %s to a user without admin.settings, and the page never mounts",
      async (path) => {
        window.history.pushState({}, "", path);
        vi.mocked(auth.me).mockResolvedValue({ ...MEMBER, permissions: { "admin.metamodel": true } });

        render(<App />);

        expect(await screen.findByText("Access denied")).toBeInTheDocument();
        expect(mounted.archimateSandbox).not.toHaveBeenCalled();
        expect(mounted.archimateEditor).not.toHaveBeenCalled();
      },
    );

    it.each([
      ["/admin/archimate", "/admin/architectureStudio", "archimate sandbox page"],
      ["/admin/archimate/d1", "/admin/architectureStudio/d1", "archimate editor page"],
    ])(
      "redirects the pre-rebrand %s to %s, preserving any :id",
      async (oldPath, newPath, text) => {
        window.history.pushState({}, "", oldPath);
        vi.mocked(auth.me).mockResolvedValue(ADMIN_SETTINGS);

        render(<App />);

        expect(await screen.findByText(text)).toBeInTheDocument();
        expect(window.location.pathname).toBe(newPath);
      },
    );
  });

  it("still renders an ungated page for a role with nothing granted", async () => {
    window.history.pushState({}, "", "/");
    vi.mocked(auth.me).mockResolvedValue({ ...MEMBER, permissions: {} });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("dashboard page")).toBeInTheDocument();
    });
  });
});

describe("pre-auth pages are code-split", () => {
  it.each(["set-password", "reset-password"])(
    "cleans the %s link before auth completes and validates the fragment once in StrictMode",
    async (page) => {
      const path = `/auth/${page}?lang=en`;
      const state = { idx: 4, usr: { source: "invitation" } };
      window.history.pushState(state, "", `${path}&token=ignored#token=a%2Fb%2Bc`);
      const length = window.history.length;
      vi.mocked(auth.me).mockRejectedValue(new Error("Unauthorized"));
      vi.mocked(api.post).mockResolvedValue({ email: "ada@example.com", display_name: "Ada" });
      vi.mocked(auth.validateResetToken).mockResolvedValue({ email: "ada@example.com" });

      render(<StrictMode><App /></StrictMode>);

      expect(window.location.href).toBe(window.location.origin + path);
      expect(window.history.state).toEqual(state);
      expect(window.history.length).toBe(length);
      expect(await screen.findByLabelText(/^New Password/)).toBeInTheDocument();
      if (page === "set-password") {
        expect(vi.mocked(api.post).mock.calls).toEqual([["/auth/validate-setup-token", { token: "a/b+c" }]]);
      } else {
        expect(vi.mocked(auth.validateResetToken).mock.calls).toEqual([["a/b+c"]]);
      }
    },
  );

  it("also cleans password links with a trailing slash and leaves other fragment fields alone", async () => {
    window.history.pushState({}, "", "/auth/reset-password/#lang=en&token=fresh");
    vi.mocked(auth.me).mockRejectedValue(new Error("Unauthorized"));
    vi.mocked(auth.validateResetToken).mockResolvedValue({ email: "ada@example.com" });

    render(<App />);

    expect(window.location.hash).toBe("#lang=en");
    expect(await screen.findByLabelText(/^New Password/)).toBeInTheDocument();
    expect(auth.validateResetToken).toHaveBeenCalledWith("fresh");
  });

  it("renders the lazily loaded set-password page for a signed-out visitor", async () => {
    window.history.pushState({}, "", "/auth/set-password");
    vi.mocked(auth.me).mockRejectedValue(new Error("Unauthorized"));

    render(<App />);

    // No token in the link: the page says so instead of falling to the login form.
    expect(await screen.findByText("Invalid Setup Link")).toBeInTheDocument();
    expect(screen.queryByLabelText(/email/i)).not.toBeInTheDocument();
  });

  it("renders the lazily loaded SSO callback for a signed-out visitor", async () => {
    window.history.pushState({}, "", "/auth/callback?error=access_denied");
    vi.mocked(auth.me).mockRejectedValue(new Error("Unauthorized"));

    render(<App />);

    expect(await screen.findByText(/access_denied/)).toBeInTheDocument();
  });
});

describe("document direction", () => {
  it("follows a custom right-to-left language, and its flag when the admin changes it", async () => {
    vi.mocked(auth.me).mockRejectedValue(new Error("Unauthorized"));
    registerCustomLocale({ code: "he", name: "עברית", rtl: true, hash: "" });
    try {
      render(<App />);
      await screen.findByLabelText(/email/i);
      expect(document.documentElement.dir).toBe("ltr");

      await act(() => i18n.changeLanguage("he"));
      expect(document.documentElement.dir).toBe("rtl");
      expect(document.documentElement.lang).toBe("he");

      // The admin turned right-to-left off; the language event re-reads it.
      registerCustomLocale({ code: "he", name: "עברית", rtl: false, hash: "" });
      await act(() => i18n.changeLanguage("he"));
      expect(document.documentElement.dir).toBe("ltr");
    } finally {
      await act(() => i18n.changeLanguage("en"));
    }
  });

  it("keeps a custom left-to-right language left to right", async () => {
    vi.mocked(auth.me).mockRejectedValue(new Error("Unauthorized"));
    registerCustomLocale({ code: "hi", name: "हिन्दी", rtl: false, hash: "" });
    try {
      render(<App />);
      await screen.findByLabelText(/email/i);
      await act(() => i18n.changeLanguage("hi"));
      expect(document.documentElement.dir).toBe("ltr");
      await act(() => i18n.changeLanguage("ar"));
      expect(document.documentElement.dir).toBe("rtl");
    } finally {
      await act(() => i18n.changeLanguage("en"));
    }
  });
});
