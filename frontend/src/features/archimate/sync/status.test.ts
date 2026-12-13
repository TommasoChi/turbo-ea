import { MODEL } from "@/test/archimateModel";
import type { ArchimateSyncPreviewResponse, InventoryState } from "@/types";
import { withCardId, withSyncLink } from "../exchange/exchangeModel";
import { withViewAppearance } from "../exchange/viewAppearance";
import { syncStatus } from "./status";

const relationId = "11111111-1111-4111-8111-111111111111";
function fixture() {
  const model = structuredClone(MODEL);
  model.elements[2] = withCardId(model.elements[2], "c2");
  model.relationships[1] = withSyncLink(model.relationships[1], {
    intent: "inventory",
    relationId,
    relationType: "uses",
  });
  const inventory: InventoryState = {
    cardById: new Map([
      ["c1", { id: "c1", name: model.elements[0].name }],
      ["c2", { id: "c2", name: "Customer" }],
    ]),
    relationById: new Map([
      [relationId, { id: relationId, type: "uses", source_id: "c1", target_id: "c2" }],
    ]),
  };
  return { model, inventory };
}
it("distinguishes unknown, current, unlinked, pending, diagram-only and unavailable", () => {
  const { model, inventory } = fixture();
  expect(syncStatus(model, null).get("id-n1")).toBe("unknown");
  expect(syncStatus(model, inventory).get("id-n1")).toBe("current");
  expect(syncStatus(model, inventory).get("id-n2")).toBe("current");
  expect(syncStatus(model, inventory).get("id-rel-access")).toBe("current");
  expect(syncStatus(model, inventory).get("id-g1")).toBe("diagram-only");
  model.elements[2] = withCardId(model.elements[2], null);
  expect(syncStatus(model, inventory).get("id-n2")).toBe("unlinked");
  model.relationships[1] = withSyncLink(model.relationships[1], null);
  expect(syncStatus(model, inventory).get("id-rel-access")).toBe("diagram-only");
  model.elements[2] = withCardId(model.elements[2], "c2");
  expect(syncStatus(model, inventory).get("id-rel-access")).toBe("pending");
  model.relationships[1] = withSyncLink(model.relationships[1], { intent: "diagram-only" });
  expect(syncStatus(model, null).get("id-rel-access")).toBe("diagram-only");
  inventory.cardById.clear();
  expect(syncStatus(model, inventory).get("id-n1")).toBe("unavailable");
  expect(syncStatus(model, null).get("id-n1")).toBe("unknown");
});

it("keeps an optional detach current while remaps and unavailable references affect status", () => {
  const { model, inventory } = fixture();
  const review = { operations: [{ subject_id: "id-rel-access", action: "detach_reference", before: {} }] } as ArchimateSyncPreviewResponse;
  expect(syncStatus(model, inventory, review).get("id-rel-access")).toBe("current");
  review.operations.push({ ...review.operations[0], action: "remap_relationship" });
  expect(syncStatus(model, inventory, review).get("id-rel-access")).toBe("pending");
  review.operations = [{ ...review.operations[0], before: { status: "unavailable" } }];
  expect(syncStatus(model, inventory, review).get("id-rel-access")).toBe("unavailable");
});

it("keeps unlinked lines outside card-to-card semantics diagram-only", () => {
  const { model, inventory } = fixture();
  const line = model.relationships[1];
  model.relationships[1] = withSyncLink(line, null);
  model.elements[0].type = "AndJunction";
  expect(syncStatus(model, inventory).get(line.id)).toBe("diagram-only");
  model.elements[0].type = "ApplicationComponent";
  model.relationships[1].source = model.relationships[0].id;
  expect(syncStatus(model, inventory).get(line.id)).toBe("diagram-only");
});
it("compares local names by occurrence and applies native review differences", () => {
  const { model, inventory } = fixture();
  model.views[0].nodes.push({ ...model.views[0].nodes[0], id: "other" });
  inventory.cardById.set("c1", { id: "c1", name: "Latest" });
  const named = withViewAppearance(model, {
    v: 1,
    views: { "id-view": { nodes: { "id-n1": { localName: "Latest" } } } },
  });
  expect(syncStatus(named, inventory).get("id-n1")).toBe("current");
  expect(syncStatus(named, inventory).get("other")).toBe("pending");
  const review = {
    operations: [{ subject_id: "id-app", action: "remap_element" }],
  } as ArchimateSyncPreviewResponse;
  expect(syncStatus(named, inventory, review).get("id-n1")).toBe("pending");
});
