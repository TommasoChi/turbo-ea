import { randomUUID } from "node:crypto";
import type { APIRequestContext, Locator, Page, Response } from "@playwright/test";
import { expect, gotoApp, test } from "./fixtures";
import { t } from "./i18n";
import { json, requireDisposableStack, Scratch } from "./ppm-support";

interface Role {
  key: string;
  label: string;
  is_required: boolean;
  is_archived?: boolean;
}
interface Holder { id: string; role: string; user_id: string }
interface Person { id: string; display_name: string }
const rolePath = (type: string) => `/api/v1/metamodel/types/${type}/stakeholder-roles`;
const labelSuffix = (text: string) => new RegExp(text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "$");
const holders = async (request: APIRequestContext, id: string) =>
  json<Holder[]>(await request.get(`/api/v1/cards/${id}/stakeholders`));
const requiredRoles = async (request: APIRequestContext, type: string) =>
  (await json<Role[]>(await request.get(rolePath(type))))
    .filter((role) => role.is_required && !role.is_archived);

async function person(scratch: Scratch, request: APIRequestContext): Promise<Person> {
  const user = await scratch.user("member");
  const display_name = `E2E holder ${randomUUID().slice(0, 8)}`;
  await json(await request.patch(`/api/v1/users/${user.id}`, { data: { display_name } }));
  return { id: user.id, display_name };
}

async function pick(page: Page, input: Locator, user: Person) {
  await input.fill(user.display_name);
  await page.getByRole("option", { name: user.display_name, exact: true }).click();
  await expect(input).toHaveValue(user.display_name);
}

async function createForm(page: Page, typeLabel: string): Promise<Locator> {
  await gotoApp(page, "/inventory");
  await page.getByRole("main").getByRole("button", {
    name: labelSuffix(t("common:actions.create")),
  }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("heading", { name: t("cards:create.title") })).toBeVisible();
  await dialog.getByRole("combobox", { name: t("common:labels.type"), exact: true }).click();
  await page.getByRole("option", { name: labelSuffix(typeLabel) }).click();
  return dialog;
}

async function browserJson<T>(response: Response): Promise<T> {
  expect(response.ok(), `${response.url()}: ${response.status()}`).toBeTruthy();
  return response.json() as Promise<T>;
}

async function submit(page: Page, dialog: Locator, name: string): Promise<string> {
  await dialog.getByRole("textbox", { name: t("common:labels.name") }).fill(name);
  const created = page.waitForResponse((response) =>
    new URL(response.url()).pathname === "/api/v1/cards"
    && response.request().method() === "POST");
  await dialog.getByRole("button", { name: t("common:actions.create"), exact: true }).click();
  const card = await browserJson<{ id: string }>(await created);
  await expect(page).toHaveURL(new RegExp(`/cards/${card.id}$`));
  await expect(dialog).not.toBeVisible();
  return card.id;
}

async function openAdminRole(page: Page, typeLabel: string) {
  await gotoApp(page, "/admin/metamodel");
  // Existing metamodel tiles have no button/link semantics; this is the sole text locator.
  await page.getByText(typeLabel, { exact: true }).click();
  await page.getByRole("tab", { name: t("admin:metamodel.stakeholderPanel.title"), exact: true }).click();
  // A custom type now starts with the default Responsible and Observer roles; the role the test adds is listed last.
  return page.getByRole("checkbox", { name: t("admin:metamodel.stakeholderPanel.required"), exact: true }).last();
}

test.beforeEach(() => requireDisposableStack());

test("persists a required role, creates every holder, replaces one and explains missing holders", async ({ page, request }) => {
  const scratch = new Scratch(request);
  const type = `E2eRequired${randomUUID().replaceAll("-", "").slice(0, 8)}`;
  const label = `E2E required ${randomUUID().slice(0, 8)}`;
  let createdId: string | undefined;
  let typeCreated = false;
  try {
    await json(await request.post("/api/v1/metamodel/types", {
      data: { key: type, label, stakeholder_roles: [], fields_schema: [] },
    }));
    typeCreated = true;
    const owner = await json<Role>(await request.post(rolePath(type), {
      data: { key: "requiredOwner", label: `Owner ${type}`, is_required: false },
    }));
    const required = await openAdminRole(page, label);
    await expect(required).not.toBeChecked();
    const saved = page.waitForResponse((response) =>
      new URL(response.url()).pathname === `${rolePath(type)}/${owner.key}`
      && response.request().method() === "PATCH");
    await required.check();
    await browserJson(await saved);
    await page.reload({ waitUntil: "domcontentloaded" });
    await expect(await openAdminRole(page, label)).toBeChecked();
    expect((await requiredRoles(request, type)).map((role) => role.key)).toEqual([owner.key]);

    await json(await request.post(rolePath(type), {
      data: { key: "requiredReviewer", label: `Reviewer ${type}`, is_required: true },
    }));
    const roles = await requiredRoles(request, type);
    expect(roles).toHaveLength(2);
    const first = await person(scratch, request);
    const second = await person(scratch, request);
    const dialog = await createForm(page, label);
    const create = dialog.getByRole("button", { name: t("common:actions.create"), exact: true });
    await dialog.getByRole("textbox", { name: t("common:labels.name") }).fill(label);
    await expect(create).toBeDisabled();
    for (const [index, role] of roles.entries()) {
      const picker = dialog.getByRole("combobox", { name: role.label });
      await expect(picker).toHaveCount(1);
      await pick(page, picker, role.key === owner.key ? first : second);
      if (index < roles.length - 1) await expect(create).toBeDisabled();
    }
    createdId = await submit(page, dialog, label);
    expect((await holders(request, createdId)).map(({ role, user_id }) => ({ role, user_id })))
      .toEqual(expect.arrayContaining(roles.map((role) => ({ role: role.key, user_id: role.key === owner.key ? first.id : second.id }))));
    await page.reload({ waitUntil: "domcontentloaded" });
    await page.getByRole("tab", { name: t("cards:tabs.stakeholders"), exact: true }).click();
    const before = await holders(request, createdId);
    const old = before.find((holder) => holder.role === owner.key)!;
    // Distinct holders make the replacement action unambiguous without DOM structure selectors.
    await page.getByRole("button", { name: t("cards:stakeholders.replaceHolder", { name: first.display_name }), exact: true }).click();
    await pick(page, page.getByRole("combobox", { name: t("cards:stakeholders.user"), exact: true }), second);
    const replacement = page.waitForResponse((response) =>
      new URL(response.url()).pathname === `/api/v1/stakeholders/${old.id}/replace`
      && response.request().method() === "POST");
    await page.getByRole("button", { name: t("cards:stakeholders.replace"), exact: true }).click();
    await browserJson(await replacement);
    await page.reload({ waitUntil: "domcontentloaded" });
    await page.getByRole("tab", { name: t("cards:tabs.stakeholders"), exact: true }).click();
    await expect(page.getByRole("button", { name: t("cards:stakeholders.replaceHolder", { name: second.display_name }), exact: true })).toHaveCount(2);
    const after = await holders(request, createdId);
    expect(after).toHaveLength(before.length);
    expect(after.filter((holder) => holder.role === owner.key).map((holder) => holder.user_id)).toEqual([second.id]);
    expect(after.filter((holder) => holder.role !== owner.key)).toEqual(before.filter((holder) => holder.role !== owner.key));

    const missingId = await scratch.card(type, `${label} missing`);
    await gotoApp(page, `/cards/${missingId}`);
    const card = await json<{ data_quality: number }>(await request.get(`/api/v1/cards/${missingId}`));
    await page.getByRole("button", { name: t("cards:dataQuality.ariaLabel", { value: card.data_quality }), exact: true }).click();
    await expect(page.getByRole("button", {
      name: t("cards:dataQuality.assignRequiredStakeholders", { roles: roles.map((role) => role.label).join(", ") }), exact: true,
    })).toBeVisible();
  } finally {
    try {
      if (createdId) expect((await request.delete(`/api/v1/cards/${createdId}`)).ok()).toBeTruthy();
    } finally {
      try { await scratch.dispose(); }
      finally {
        if (typeCreated) expect((await request.delete(`/api/v1/metamodel/types/${type}?delete_cards=true`)).ok()).toBeTruthy();
      }
    }
  }
});

test("preselects the Initiative IT project manager and persists an editable replacement", async ({ page, request }) => {
  const scratch = new Scratch(request);
  let id: string | undefined;
  try {
    const roles = await requiredRoles(request, "Initiative");
    const manager = roles.find((role) => role.key === "itProjectManager");
    expect(manager, "the seeded Initiative IT project manager is required").toBeDefined();
    const me = await json<Person>(await request.get("/api/v1/auth/me"));
    const alternate = await person(scratch, request);
    const types = await json<{ key: string; label: string }[]>(await request.get("/api/v1/metamodel/types"));
    const initiative = types.find((type) => type.key === "Initiative")!;
    const dialog = await createForm(page, initiative.label);
    const managerPicker = dialog.getByRole("combobox", { name: manager!.label });
    await expect(managerPicker).toHaveValue(me.display_name);
    await pick(page, managerPicker, alternate);
    for (const role of roles.filter((role) => role.key !== manager!.key)) {
      await pick(page, dialog.getByRole("combobox", { name: role.label }), alternate);
    }
    id = await submit(page, dialog, `E2E manager ${randomUUID().slice(0, 8)}`);
    await page.reload({ waitUntil: "domcontentloaded" });
    await page.getByRole("tab", { name: t("cards:tabs.stakeholders"), exact: true }).click();
    expect((await holders(request, id)).filter((holder) => holder.role === manager!.key)
      .map((holder) => holder.user_id)).toEqual([alternate.id]);
    await expect(page.getByRole("button", { name: t("cards:stakeholders.replaceHolder", { name: alternate.display_name }), exact: true }).first()).toBeVisible();
  } finally {
    try { if (id) expect((await request.delete(`/api/v1/cards/${id}`)).ok()).toBeTruthy(); }
    finally { await scratch.dispose(); }
  }
});
