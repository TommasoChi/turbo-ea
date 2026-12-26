import { makeCardType, makeRelationType, nextUuid } from "./metamodel";

export function makeDenseMetamodel() {
  const layers = [
    {
      key: "Product strategy",
      icon: "flag",
      nodes: ["Goal", "Portfolio", "Outcome", "Program", "Target"],
    },
    { key: "Delivery", icon: "route", nodes: ["Team", "Process", "Service"] },
    {
      key: "Service operations",
      icon: "memory",
      nodes: ["Gateway", "Queue", "Worker", "Cache", "Archive"],
    },
  ];
  const types = layers.flatMap(({ key: category, icon, nodes }) =>
    nodes.map((key, sort_order) =>
      makeCardType({
        key,
        category,
        icon,
        sort_order,
        built_in: false,
        translations:
          key === "Outcome" ? { label: { en: "Long-term customer outcome" } } : undefined,
      }),
    ),
  );
  const categories = layers.map(({ key }, sort_order) => ({
    id: nextUuid(),
    key,
    label: key,
    sort_order,
    built_in: false,
    color: types[0].color,
    translations: {},
  }));
  const edges = [
    // Four arcs above the first row, including two distinct verbs on the same pair.
    ["Goal", "Outcome", "guides"],
    ["Portfolio", "Program", "funds"],
    ["Goal", "Outcome", "measures"],
    ["Outcome", "Target", "defines"],
    ["Portfolio", "Team", "assigns"],
    ["Outcome", "Process", "drives"],
    ["Program", "Service", "launches"],
    ["Target", "Archive", "requires"],
    ["Team", "Cache", "maintains"],
    ["Process", "Gateway", "uses"],
    ["Service", "Queue", "feeds"],
    ["Service", "Worker", "invokes"],
    ["Gateway", "Worker", "calls"],
    ["Queue", "Cache", "updates"],
    ["Worker", "Worker", "retries"],
    ["Gateway", "Archive", "indexes"],
    ["Queue", "Archive", "replicates"],
    ["Cache", "Gateway", "serves"],
  ].map(([source_type_key, target_type_key, label], sort_order) =>
    makeRelationType({
      key: label,
      label,
      source_type_key,
      target_type_key,
      sort_order,
      built_in: false,
      translations: label === "drives" ? { label: { en: "sets priorities for" } } : undefined,
    }),
  );
  return { types, categories, edges };
}
