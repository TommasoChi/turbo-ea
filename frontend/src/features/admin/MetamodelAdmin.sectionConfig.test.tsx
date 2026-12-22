import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { invalidateArchimateEnabled } from "@/hooks/useArchimateEnabled";
import { mockApi } from "@/test/apiMock";
import { APPLICATION_TYPE } from "@/test/fixtures/metamodel";
import { renderWithProviders } from "@/test/render";
import MetamodelAdmin from "./MetamodelAdmin";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));

const typePath = "/metamodel/types/Application";
const listPath = "/metamodel/types?include_hidden=true";
const initial = { ...APPLICATION_TYPE, section_config: { __dataQuality: { lifecycle: 2 } } };
const required = { ...initial.section_config, __required: ["subtype"] };
const weighted = { ...required, __dataQuality: { lifecycle: 2, subtype: 3 } };

function deferred() {
  let release!: () => void;
  const pending = new Promise<void>((resolve) => {
    release = resolve;
  });
  return { pending, release };
}

async function openType(firstResponse?: Promise<void>) {
  mockApi.reset();
  invalidateArchimateEnabled(false);
  const refresh = deferred();
  let current = initial;
  mockApi.on("get", "/metamodel/types", () => [current]);
  mockApi.on("get", listPath, [initial]);
  mockApi.on("get", /metamodel\/relation-types/, []);
  mockApi.on("get", typePath, () => current);
  mockApi.on("get", "/calculations/calculated-fields", {});
  mockApi.on("get", typePath + "/reference-usage", { locked: false, missing: 0 });
  mockApi.on("patch", typePath, async (_path: string, body: unknown) => {
    // The change commits before the server finishes rescoring the cards.
    const committed = { ...current, section_config: (body as typeof initial).section_config };
    current = committed;
    if (mockApi.callsOf("patch", typePath).length === 1) await firstResponse;
    return committed;
  });
  const { user } = renderWithProviders(<MetamodelAdmin />, { route: "/admin/metamodel" });
  await user.click(await screen.findByText(initial.label));
  await screen.findByRole("button", { name: "Edit built-in attribute Subtype" });
  mockApi.on("get", listPath, async () => {
    await refresh.pending;
    return [{ ...current }];
  });

  async function requireSubtype() {
    await user.click(
      await screen.findByRole("button", { name: "Edit built-in attribute Subtype" }),
    );
    const dialog = within(await screen.findByRole("dialog", { name: "Edit built-in attribute" }));
    await user.click(dialog.getByRole("checkbox", { name: "Required" }));
    await user.click(dialog.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(mockApi.callsOf("get", listPath)).toHaveLength(2));
  }

  return { user, refresh, requireSubtype };
}

function changeWeight(value: number) {
  const row = within(screen.getByTitle("Subtype").parentElement!);
  fireEvent.change(row.getByRole("slider"), { target: { value } });
}

it("uses the saved requirement for an immediate Subtype weight change while the type list refresh is pending", async () => {
  const { user, refresh, requireSubtype } = await openType();
  try {
    await requireSubtype();
    await user.click(await screen.findByRole("tab", { name: "Data quality" }));
    changeWeight(3);
    await waitFor(() => expect(mockApi.callsOf("patch", typePath)).toHaveLength(2));
    expect(mockApi.callsOf("patch", typePath)[1].body).toEqual({
      section_config: weighted,
      expected_fields: { section_config: required },
    });
  } finally {
    await act(async () => {
      refresh.release();
    });
  }
});

it("keeps the newer requirement when an earlier weight PATCH responds after switching tabs", async () => {
  const weightResponse = deferred();
  const { user, refresh, requireSubtype } = await openType(weightResponse.pending);
  try {
    await user.click(screen.getByRole("tab", { name: "Data quality" }));
    changeWeight(3);
    await waitFor(() => expect(mockApi.callsOf("patch", typePath)).toHaveLength(1));
    await user.click(screen.getByRole("tab", { name: "Main" }));
    await requireSubtype();
    expect(mockApi.callsOf("patch", typePath)[1].body).toEqual({
      section_config: weighted,
      expected_fields: { section_config: { __dataQuality: weighted.__dataQuality } },
    });
    await act(async () => {
      weightResponse.release();
    });
    await user.click(screen.getByRole("tab", { name: "Data quality" }));
    changeWeight(1);
    await waitFor(() => expect(mockApi.callsOf("patch", typePath)).toHaveLength(3));
    expect(mockApi.callsOf("patch", typePath)[2].body).toEqual({
      section_config: { ...weighted, __dataQuality: { lifecycle: 2, subtype: 1 } },
      expected_fields: { section_config: weighted },
    });
  } finally {
    await act(async () => {
      weightResponse.release();
      refresh.release();
    });
  }
});

it("does not reload calculated fields or ID usage when the same type is saved and refreshed", async () => {
  const { refresh, requireSubtype } = await openType();
  try {
    await requireSubtype();
  } finally {
    await act(async () => {
      refresh.release();
    });
  }
  expect(mockApi.callsOf("get", "/calculations/calculated-fields")).toHaveLength(1);
  expect(mockApi.callsOf("get", typePath + "/reference-usage")).toHaveLength(1);
});

it("keeps the newer requirement when an earlier layout PATCH responds last on Main", async () => {
  const layoutResponse = deferred();
  const { user, refresh, requireSubtype } = await openType(layoutResponse.pending);
  try {
    const layout = within(screen.getByTestId("card-layout-body"));
    await user.click(layout.getAllByRole("checkbox", { name: "Collapsed by default" })[0]);
    await waitFor(() => expect(mockApi.callsOf("patch", typePath)).toHaveLength(1));
    const first = mockApi.callsOf("patch", typePath)[0].body as typeof initial;
    await requireSubtype();
    const latest = { ...first.section_config, __required: ["subtype"] };
    expect(mockApi.callsOf("patch", typePath)[1].body).toEqual({
      section_config: latest,
      expected_fields: { section_config: first.section_config },
    });
    await act(async () => {
      layoutResponse.release();
    });
    await user.click(screen.getByRole("tab", { name: "Data quality" }));
    changeWeight(3);
    await waitFor(() => expect(mockApi.callsOf("patch", typePath)).toHaveLength(3));
    expect(mockApi.callsOf("patch", typePath)[2].body).toEqual({
      section_config: { ...latest, __dataQuality: weighted.__dataQuality },
      expected_fields: { section_config: latest },
    });
  } finally {
    await act(async () => {
      layoutResponse.release();
      refresh.release();
    });
  }
});
