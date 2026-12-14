import { screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { invalidateArchimateShapeData } from "@/api/enterpriseObjects";
import { useState } from "react";
import { invalidateArchimateEnabled } from "@/hooks/useArchimateEnabled";
import { invalidateCardTypeCategories } from "@/hooks/useCardTypeCategories";
import { invalidateEnabledLocalesGlobal } from "@/hooks/useEnabledLocales";
import { mockApi } from "@/test/apiMock";
import { APPLICATION_TYPE } from "@/test/fixtures/metamodel";
import { renderWithProviders } from "@/test/render";
import { ARCHIMATE_LAYER_COLORS } from "@/theme/tokens";
import type { ArchimateLdvDefaultUpdate, ArchimateLdvScope, EnterpriseObject } from "@/types";
import CardMappingTabContent from "./CardMappingTabContent";
import TypeDetailDrawer from "./TypeDetailDrawer";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));

const tiers = [null, "Hardware", "Software"] as const;
const cardType = {
  ...APPLICATION_TYPE,
  subtypes: [{ key: "Hardware", label: "Hardware" }, { key: "Software", label: "Software" }],
};
let scopes: ArchimateLdvScope[];

function objects(): EnterpriseObject[] {
  return ["Node", "Device"].map((key, index) => ({
    key,
    name: key === "Device" ? "Server appliance" : "Compute node",
    description: null,
    icon: "computer",
    color: ARCHIMATE_LAYER_COLORS.technology.stroke,
    layer: "technology",
    aspect: "active",
    is_standard: true,
    is_locked: false,
    is_hidden: false,
    sort_order: index,
    card_mappings: scopes.flatMap((scope) => scope.candidates
      .filter((candidate) => candidate.element_type === key)
      .map((candidate) => ({
        id: candidate.mapping_id,
        enterprise_object_key: key,
        card_type_key: scope.card_type_key,
        card_subtype_key: scope.card_subtype_key,
        is_ldv_default: scope.default_mapping_id === candidate.mapping_id,
      }))),
  }));
}

function Views() {
  const [view, setView] = useState("mapping");
  return <>
    <button onClick={() => setView("mapping")}>Card Mapping</button>
    <button onClick={() => setView("types")}>Card Types</button>
    {view === "mapping" ? <CardMappingTabContent types={[cardType]} /> :
      <TypeDetailDrawer open typeKey="Application" types={[cardType]} relationTypes={[]}
        onClose={() => setView("mapping")} onRefresh={vi.fn()} />}
  </>;
}

beforeEach(() => {
  mockApi.reset();
  invalidateArchimateEnabled(true);
  invalidateArchimateShapeData();
  invalidateCardTypeCategories([]);
  invalidateEnabledLocalesGlobal(["en"]);
  scopes = tiers.map((tier) => ({
    card_type_key: "Application",
    card_subtype_key: tier,
    candidates: ["Node", "Device"].map((element) => ({
      mapping_id: `${tier ?? "all"}-${element}`,
      element_type: element,
    })),
    default_mapping_id: `${tier ?? "all"}-Node`,
  }));
  mockApi.on("get", "/metamodel/enterprise-objects?archimate_version=3.2&include_hidden=true", objects);
  mockApi.on("get", "/metamodel/archimate-ldv/scopes?archimate_version=3.2", () => structuredClone(scopes));
  mockApi.on("get", "/metamodel/types", [cardType]);
  mockApi.on("get", "/metamodel/relation-types", []);
  mockApi.on("get", "/calculations/calculated-fields", {});
  mockApi.on("get", /\/reference-usage$/, { locked: false, missing: 0 });
  mockApi.on("put", "/metamodel/archimate-ldv/default?archimate_version=3.2", (_path, body) => {
    const request = body as ArchimateLdvDefaultUpdate;
    const exact = scopes.find((scope) => scope.card_type_key === request.card_type_key &&
      scope.card_subtype_key === request.card_subtype_key)!;
    expect(request.expected_mapping_id).toBe(exact.default_mapping_id);
    scopes = scopes.map((scope) => scope === exact ? { ...scope, default_mapping_id: request.mapping_id } : scope);
    return structuredClone(scopes.find((scope) => scope.card_subtype_key === request.card_subtype_key));
  });
});

async function openMapping(tier: string | null, user: ReturnType<typeof renderWithProviders>["user"]) {
  const row = await screen.findByTestId("eo-row-Node");
  await user.click(within(row).getByRole("button", { name: "Edit card mappings" }));
  const label = await within(row.nextElementSibling as HTMLElement).findByText(`Application — ${tier ?? "All subtypes"}`);
  await user.click(within(label.parentElement!).getByRole("button", { name: "Default shape" }));
  return screen.findByLabelText("Default ArchiMate shape");
}

async function openType(tier: string | null, user: ReturnType<typeof renderWithProviders>["user"]) {
  await user.click(screen.getByRole("button", { name: "Card Types" }));
  if (tier) {
    await user.click(await screen.findByText(`${tier} (${tier})`));
    return within(await screen.findByRole("dialog", { name: new RegExp(`Subtype Template: ${tier}$`) }));
  }
  return within(await screen.findByRole("dialog"));
}

describe("Card Mapping → Card Types shared defaults", () => {
  it.each(tiers)("shows the saved %s default in Card Types and preserves sibling mapping IDs", async (tier) => {
    const { user } = renderWithProviders(<Views />);
    const before = structuredClone(scopes);
    await user.click(await openMapping(tier, user));
    await user.click(await screen.findByRole("option", { name: "Server appliance" }));
    await user.click(screen.getByRole("button", { name: "Save default" }));
    await waitFor(() => {
      expect(screen.getByLabelText("Default ArchiMate shape")).toHaveTextContent("Server appliance");
      expect(screen.getByRole("button", { name: "Save default" })).toBeDisabled();
    });
    expect(mockApi.callsOf("put")).toHaveLength(1);
    expect(mockApi.callsOf("put")[0].body).toEqual({
      card_type_key: "Application", card_subtype_key: tier,
      mapping_id: `${tier ?? "all"}-Device`, expected_mapping_id: `${tier ?? "all"}-Node`,
    });
    expect(scopes.find((scope) => scope.card_subtype_key === tier)?.candidates)
      .toEqual(before.find((scope) => scope.card_subtype_key === tier)?.candidates);
    expect(scopes.filter((scope) => scope.card_subtype_key !== tier))
      .toEqual(before.filter((scope) => scope.card_subtype_key !== tier));

    const form = await openType(tier, user);
    await waitFor(() => expect(form.getByRole("combobox", { name: "ArchiMate shape" })).toHaveValue("Server appliance"));
    expect(form.getByText(/Explicit default/)).toBeVisible();
    if (tier) {
      await user.click(form.getByRole("button", { name: "Cancel" }));
      await waitFor(() => expect(screen.queryByRole("dialog", { name: /Subtype Template:/ })).not.toBeInTheDocument());
      await waitFor(() => expect(screen.getByRole("combobox", { name: "ArchiMate shape" })).toHaveValue("Compute node"));
    }
    for (const sibling of ["Hardware", "Software"].filter((key) => key !== tier)) {
      await user.click(screen.getByText(`${sibling} (${sibling})`));
      const siblingForm = within(await screen.findByRole("dialog", { name: new RegExp(`Subtype Template: ${sibling}$`) }));
      await waitFor(() => expect(siblingForm.getByRole("combobox", { name: "ArchiMate shape" })).toHaveValue("Compute node"));
      await user.click(siblingForm.getByRole("button", { name: "Cancel" }));
      await waitFor(() => expect(screen.queryByRole("dialog", { name: /Subtype Template:/ })).not.toBeInTheDocument());
    }
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "close" }));
    expect(await openMapping(tier, user)).toHaveTextContent("Server appliance");
    expect(screen.getByRole("button", { name: "Save default" })).toBeDisabled();
    expect(mockApi.callsOf("put")).toHaveLength(1);
    expect(mockApi.callsOf("patch")).toHaveLength(0);
  });

  it.each(tiers)("discards an unsaved %s Card Mapping selection when changing views", async (tier) => {
    const { user } = renderWithProviders(<Views />);
    const before = structuredClone(scopes);
    await user.click(await openMapping(tier, user));
    await user.click(await screen.findByRole("option", { name: "Server appliance" }));
    expect(screen.getByRole("button", { name: "Save default" })).toBeEnabled();
    const form = await openType(tier, user);
    await waitFor(() => expect(form.getByRole("combobox", { name: "ArchiMate shape" })).toHaveValue("Compute node"));
    expect(scopes).toEqual(before);
    expect(mockApi.callsOf("put")).toHaveLength(0);
    expect(mockApi.callsOf("patch")).toHaveLength(0);
  });
});