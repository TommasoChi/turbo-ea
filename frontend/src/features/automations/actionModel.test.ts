import { describe, expect, it } from "vitest";
import { ACTION_ICONS, cardKinds, defaultAction, keeping, personKinds } from "./actionModel";

describe("defaultAction", () => {
  it("gives every kind with an icon its own kind and the parameters the server needs", () => {
    for (const kind of Object.keys(ACTION_ICONS)) expect(defaultAction(kind).kind).toBe(kind);
    expect(defaultAction("set_field")).toEqual({ kind: "set_field", field: "", value: "" });
    expect(defaultAction("archive_card")).toMatchObject({ confirm: false, cascade_children: false });
  });

  it("hands out a fresh object each time, so one action never edits another", () => {
    expect(defaultAction("set_tags")).not.toBe(defaultAction("set_tags"));
  });

  it("gives a kind it does not know as just its kind", () => {
    expect(defaultAction("future_kind")).toEqual({ kind: "future_kind" });
  });
});

describe("keeping", () => {
  it("adds a held kind that is not offered, once, and leaves the list alone otherwise", () => {
    expect(keeping(["a"], "b")).toEqual(["a", "b"]);
    expect(keeping(["a", "b"], "b")).toEqual(["a", "b"]);
    expect(keeping(["a"])).toEqual(["a"]);
  });
});

describe("personKinds", () => {
  const offered = ["role_holder", "actor", "parent_role_holder"];
  it("drops the actor of a scheduled rule and the parent of a type with no hierarchy", () => {
    expect(personKinds(offered, "schedule", false)).toEqual(["role_holder"]);
    expect(personKinds(offered, "card.updated", true)).toEqual(offered);
  });
  it("keeps one a stored action already holds", () => {
    expect(personKinds(offered, "schedule", false, "actor")).toEqual(["role_holder", "actor"]);
  });
});

describe("cardKinds", () => {
  const offered = ["card", "trigger_card", "parent", "related"];
  it("offers the other end of a relation only to a relation trigger, a parent only with a hierarchy, a related card only with a relation", () => {
    expect(cardKinds(offered, "card.updated", false, 0)).toEqual(["card"]);
    expect(cardKinds(offered, "relation.created", true, 2)).toEqual(offered);
  });
  it("keeps one a stored action already holds", () => {
    expect(cardKinds(offered, "card.updated", false, 0, "parent")).toEqual(["card", "parent"]);
  });
});

describe("notify", () => {
  it("starts with one person to fill in, under people", () => {
    expect(defaultAction("notify")).toEqual({
      kind: "notify",
      recipients: [{ kind: "role_holder", role: "" }],
      title_template: "",
      message_template: "",
      summary_title_template: "",
    });
  });
});
