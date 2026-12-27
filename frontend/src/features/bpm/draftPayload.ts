const MIB = 1024 * 1024;

export function draftPayload(
  xml: string,
  svg?: string,
): { bpmn_xml: string; svg_thumbnail?: string | null } {
  if (!svg) return { bpmn_xml: xml };
  // An omitted field retains the old preview on update. Clear it explicitly if the new one cannot fit.
  const withoutPreview = { bpmn_xml: xml, svg_thumbnail: null };
  const encoder = new TextEncoder();
  if (encoder.encode(svg).length > 10 * MIB) return withoutPreview;

  const body = { bpmn_xml: xml, svg_thumbnail: svg };
  // Escaping can expand each UTF-16 code unit to six JSON bytes. Skip the extra serialization for small flows.
  if (xml.length + svg.length > 5 * MIB && encoder.encode(JSON.stringify(body)).length > 32 * MIB) {
    return withoutPreview;
  }
  return body;
}
