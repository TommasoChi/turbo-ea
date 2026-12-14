/**
 * The API logins of the run. `/auth/login` is rate-limited and locks an
 * account after five failures, so every spec reuses these saved sessions (the
 * admin's, and a read-only viewer's for the "a lesser role cannot" specs); only
 * `login.spec.ts` goes through the form, with a fresh context.
 */
import { expect, test as setup } from "@playwright/test";

import { requireDisposableTarget } from "../scripts/disposable-target";
import { ADMIN, STORAGE_STATE, VIEWER, VIEWER_STORAGE_STATE } from "./fixtures";

// The viewer has a committed password, so it is only created on a disposable stack
// (and never on a developer's dev-backend database).
requireDisposableTarget(process.env);

setup("sign in as the demo admin through the API", async ({ request }) => {
  const res = await request.post("/api/v1/auth/login", { data: ADMIN, maxRedirects: 0 });
  expect(res.ok(), `POST /auth/login answered ${res.status()}: ${await res.text()}`).toBeTruthy();
  // The httpOnly access_token cookie rides along in the storage state.
  await request.storageState({ path: STORAGE_STATE });

  // The viewer: created with the admin session; 409 means an earlier run
  // already made it, so it is reused.
  const created = await request.post("/api/v1/users", {
    maxRedirects: 0,
    data: { ...VIEWER, display_name: "E2E Viewer", role: "viewer", auth_provider: "local" },
  });
  expect(
    created.ok() || created.status() === 409,
    `POST /users answered ${created.status()}: ${await created.text()}`,
  ).toBeTruthy();
});

setup("sign in as the viewer through the API", async ({ request }) => {
  const res = await request.post("/api/v1/auth/login", { data: VIEWER, maxRedirects: 0 });
  expect(res.ok(), `viewer login answered ${res.status()}: ${await res.text()}`).toBeTruthy();
  await request.storageState({ path: VIEWER_STORAGE_STATE });
});
