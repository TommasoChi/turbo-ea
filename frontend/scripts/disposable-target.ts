/** Shared destination validation for Playwright configuration, login and writable specs. */
export interface DisposableTarget {
  ok: boolean;
  reason: string;
}

type Env = Record<string, string | undefined>;

export function isDisposableTarget(env: Env): DisposableTarget {
  const stackKeys = ["E2E_BASE_URL", "E2E_PROJECT", "E2E_HOST_PORT", "E2E_PML_DISPOSABLE"];
  if (env.GITHUB_ACTIONS === "true") {
    return (env.CI === "true" || env.CI === "1") && stackKeys.every((key) => env[key] === undefined)
      ? { ok: true, reason: "" }
      : {
          ok: false,
          reason: "GitHub Actions requires its own preview with no inherited E2E stack settings.",
        };
  }
  const project = env.E2E_PROJECT ?? "";
  const port = Number(env.E2E_HOST_PORT);
  if (
    !/^tea-e2e-[a-z0-9]+(?:-[a-z0-9]+)*-[0-9a-f]{8}$/.test(project) ||
    !/^\d{5}$/.test(env.E2E_HOST_PORT ?? "") ||
    port < 19000 ||
    port > 19499 ||
    env.E2E_PML_DISPOSABLE !== "1"
  ) {
    return {
      ok: false,
      reason:
        "Run through scripts/e2e/docker-e2e.sh with its isolated project and assigned HTTP port.",
    };
  }
  return env.E2E_BASE_URL === `http://${project}:8080`
    ? { ok: true, reason: "" }
    : { ok: false, reason: "Only the isolated branch project's internal HTTP origin is allowed." };
}

/** Authentication and reads obey the same destination check as mutations. */
export function requireDisposableTarget(env: Env): string {
  const target = isDisposableTarget(env);
  if (!target.ok)
    throw new Error(
      `Refusing browser access outside the isolated E2E environment. ${target.reason}`,
    );
  return env.E2E_BASE_URL ?? "http://localhost:4173";
}

/** Viewer credentials are public, so the account belongs only in the same disposable environment. */
export const canCreateViewer = isDisposableTarget;
