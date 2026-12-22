/**
 * UI SDK 1.48 — `sdk.FieldValue` / `sdk.FieldEditor` are the card page's own
 * pair behind a lazy wrapper, and the rules a form asks around the editor are
 * core's own functions.
 */
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn(), upload: vi.fn() },
}));

import {
  isEmptyAttrValue,
  isEnforcedRequiredField,
  isValidUrl,
  isWriteLockedField,
  missingRequiredFields,
  requiredFieldState,
} from "@/lib/fieldRules";
import type { FieldDef } from "@/types";

import {
  ExtensionFieldEditor,
  ExtensionFieldValue,
  initExtensionHost,
  registerExtension,
  resetExtensionHost,
} from "./extensionHost";

const criticality: FieldDef = {
  key: "criticality",
  label: "Criticality",
  type: "single_select",
  options: [
    { key: "high", label: "High" },
    { key: "low", label: "Low" },
  ],
};
const owner: FieldDef = { key: "owner", label: "Owner", type: "text" };
const budget: FieldDef = { key: "budget", label: "Budget", type: "cost" };
const rating: FieldDef = { key: "score", label: "Score", type: "ext.plus.rating" };

function sdk(): Record<string, unknown> {
  initExtensionHost();
  return window.TurboEA?.sdk as Record<string, unknown>;
}

describe("sdk field value and editor (UI SDK 1.48)", () => {
  beforeEach(() => {
    resetExtensionHost();
    delete window.TurboEA;
  });

  it("hands out the wrappers and core's own field rules", () => {
    const s = sdk();
    expect(s.FieldValue).toBe(ExtensionFieldValue);
    expect(s.FieldEditor).toBe(ExtensionFieldEditor);
    expect(s.isWriteLockedField).toBe(isWriteLockedField);
    expect(s.isEnforcedRequiredField).toBe(isEnforcedRequiredField);
    expect(s.isEmptyAttrValue).toBe(isEmptyAttrValue);
    expect(s.requiredFieldState).toBe(requiredFieldState);
    expect(s.missingRequiredFields).toBe(missingRequiredFields);
    expect(s.isValidUrl).toBe(isValidUrl);
  });

  it("FieldValue shows a select value under its option's label, not its key", async () => {
    render(<ExtensionFieldValue field={criticality} value="high" />);
    expect(await screen.findByText("High")).toBeInTheDocument();
    expect(screen.queryByText("high")).not.toBeInTheDocument();
  });

  it("FieldValue formats a cost with the formatter it is given", async () => {
    render(
      <ExtensionFieldValue
        field={budget}
        value={1200}
        canViewCosts
        currencyFmt={{ format: (v) => `EUR ${v}` }}
      />,
    );
    expect(await screen.findByText("EUR 1200")).toBeInTheDocument();
  });

  it("FieldValue keeps a cost from a reader who may not see costs", async () => {
    render(
      <ExtensionFieldValue
        field={budget}
        value={1200}
        currencyFmt={{ format: (v) => `EUR ${v}` }}
        canViewCosts={false}
      />,
    );
    expect(await screen.findByText("—")).toBeInTheDocument();
    expect(screen.queryByText("EUR 1200")).not.toBeInTheDocument();
  });

  it("FieldEditor is the field's labelled control and reports what was typed", async () => {
    const onChange = vi.fn();
    render(<ExtensionFieldEditor field={owner} value="Jane" onChange={onChange} />);
    const input = await screen.findByLabelText("Owner");
    expect(input).toHaveValue("Jane");
    fireEvent.change(input, { target: { value: "Joe" } });
    expect(onChange).toHaveBeenCalledWith("Joe");
  });

  it("FieldEditor reports an emptied control as undefined", async () => {
    const onChange = vi.fn();
    render(<ExtensionFieldEditor field={owner} value="Jane" onChange={onChange} />);
    fireEvent.change(await screen.findByLabelText("Owner"), { target: { value: "" } });
    expect(onChange).toHaveBeenCalledWith(undefined);
  });

  it("FieldEditor shows the error, and the hint only without one", async () => {
    const { rerender } = render(
      <ExtensionFieldEditor field={owner} value="" onChange={() => {}} hint="Fill me later" />,
    );
    expect(await screen.findByText("Fill me later")).toBeInTheDocument();
    rerender(
      <ExtensionFieldEditor
        field={owner}
        value=""
        onChange={() => {}}
        hint="Fill me later"
        error="Not a link"
      />,
    );
    expect(await screen.findByText("Not a link")).toBeInTheDocument();
    expect(screen.queryByText("Fill me later")).not.toBeInTheDocument();
  });

  it("FieldEditor puts the caller's currency symbol on a cost", async () => {
    render(
      <ExtensionFieldEditor field={budget} value={5} onChange={() => {}} currencySymbol="CHF" canViewCosts canEditCosts />,
    );
    expect(await screen.findByText("CHF")).toBeInTheDocument();
    expect(screen.getByLabelText("Budget")).toHaveValue(5);
  });

  it.each([
    {},
    { canViewCosts: false, canEditCosts: true },
    { canEditCosts: true },
    { canViewCosts: "false" as unknown as boolean, canEditCosts: true },
  ])("redacts costs without explicit visibility (%j)", async (rights) => {
    render(
      <>
        <ExtensionFieldValue field={budget} value={15432} {...rights} />
        <ExtensionFieldEditor field={budget} value={15432} onChange={vi.fn()} {...rights} />
      </>,
    );
    expect(await screen.findByText("—")).toBeInTheDocument();
    expect(await screen.findByLabelText("Budget")).toBeDisabled();
    expect(screen.queryByDisplayValue("15432")).not.toBeInTheDocument();
    expect(screen.queryByRole("spinbutton")).not.toBeInTheDocument();
  });

  it.each([{ readonly: true }, { ext_locked: true }])("displays locked fields without an editor (%j)", async (lock) => {
    render(<ExtensionFieldEditor field={{ ...owner, ...lock }} value="Jane" onChange={vi.fn()} />);
    expect(await screen.findByText("Jane")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it.each([undefined, "true" as unknown as boolean])("requires an explicit edit grant (%j)", async (canEditCosts) => {
    render(
      <ExtensionFieldEditor field={budget} value={72} onChange={vi.fn()} canViewCosts canEditCosts={canEditCosts} />,
    );
    const control = await screen.findByLabelText("Budget");
    expect(control).toHaveValue(72);
    expect(control).toBeDisabled();
  });

  it("does not offer an editor for a calculated field", async () => {
    render(
      <ExtensionFieldEditor field={budget} value={52} canViewCosts canEditCosts onChange={vi.fn()} calculatedFieldKeys={["budget"]} />,
    );
    expect(await screen.findByText("52")).toBeInTheDocument();
    expect(screen.queryByRole("spinbutton")).not.toBeInTheDocument();
  });

  it("omits subtype-hidden values and controls", async () => {
    const hiddenFieldKeys = new Set([owner.key]);
    render(
      <>
        <ExtensionFieldValue field={owner} value="Jane" hiddenFieldKeys={hiddenFieldKeys} />
        <ExtensionFieldEditor field={owner} value="Jane" hiddenFieldKeys={hiddenFieldKeys} onChange={vi.fn()} />
        <ExtensionFieldValue field={criticality} value="high" />
      </>,
    );
    expect(await screen.findByText("High")).toBeInTheDocument();
    expect(screen.queryByText("Jane")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Owner")).not.toBeInTheDocument();
  });

  it("both render an installed extension's own field type", async () => {
    registerExtension("plus", {
      key: "plus",
      sdkVersion: "1.47",
      fieldTypes: [
        {
          type: "ext.plus.rating",
          label: "Rating",
          display: ({ value }) => <span>rated-{String(value)}</span>,
          editor: ({ value, onChange }) => (
            <button onClick={() => onChange(5)}>editor-{String(value)}</button>
          ),
        },
      ],
    });
    const onChange = vi.fn();
    render(
      <>
        <ExtensionFieldValue field={rating} value={4} />
        <ExtensionFieldEditor field={rating} value={3} onChange={onChange} />
      </>,
    );
    expect(await screen.findByText("rated-4")).toBeInTheDocument();
    fireEvent.click(await screen.findByText("editor-3"));
    expect(onChange).toHaveBeenCalledWith(5);
  });
});
