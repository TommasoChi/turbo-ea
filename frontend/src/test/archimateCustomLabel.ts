import { withViewAppearance } from "@/features/archimate/exchange/viewAppearance";
import type { ViewAppearance } from "@/types";
import { MODEL } from "./archimateModel";

export const CUSTOM_LABEL_APPEARANCE: ViewAppearance = {
  v: 1,
  views: {
    "id-view": {
      nodes: {
        "custom-label": {
          fill: [12, 34, 56],
          border: [65, 43, 21],
          font: "Georgia",
          size: 28,
          horizontal: "right",
          vertical: "bottom",
        },
      },
    },
  },
};

export function styledCustomLabelModel() {
  const model = structuredClone(MODEL);
  model.views[0].notes.push({
    id: "custom-label",
    text: "Custom",
    x: 10,
    y: 20,
    width: 140,
    height: 90,
    parent: null,
  });
  model.views[0].notes.push({
    id: "plain-label",
    text: "Plain",
    x: 20,
    y: 30,
    width: 140,
    height: 90,
    parent: null,
  });
  return withViewAppearance(model, CUSTOM_LABEL_APPEARANCE);
}

/** Fixed Exchange input: the reader test never obtains its XML from the writer under test. */
export const CUSTOM_LABEL_XML = `<?xml version="1.0" encoding="UTF-8"?>
<model xmlns="http://www.opengroup.org/xsd/archimate/3.0/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" identifier="id-model">
  <name>Label fixture</name>
  <properties><property propertyDefinitionRef="propid-turboea-viewAppearance"><value>{"v":1,"views":{"id-view":{"nodes":{"custom-label":{"fill":[12,34,56],"border":[65,43,21],"font":"Georgia","size":28,"horizontal":"right","vertical":"bottom"}}}}}</value></property></properties>
  <propertyDefinitions><propertyDefinition identifier="propid-turboea-viewAppearance" type="string"><name>turboea:viewAppearance</name></propertyDefinition></propertyDefinitions>
  <views><diagrams><view identifier="id-view" xsi:type="Diagram"><name>Main</name>
    <node identifier="custom-label" xsi:type="Label" x="10" y="20" w="140" h="90"><label>Custom</label></node>
    <node identifier="plain-label" xsi:type="Label" x="20" y="30" w="140" h="90"><label>Plain</label></node>
  </view></diagrams></views>
</model>`;
