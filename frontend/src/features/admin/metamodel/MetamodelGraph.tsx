import Box from "@mui/material/Box";
import { useTheme } from "@mui/material/styles";
import Typography from "@mui/material/Typography";
import { memo, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { useCardTypeCategories } from "@/hooks/useCardTypeCategories";
import { useRelationLabel, useTypeLabel } from "@/hooks/useResolveLabel";
import { groupCardTypesByCategory } from "@/lib/cardTypeOrder";
import { inkOn, labelInk } from "@/lib/color";
import { onActivateKey } from "@/lib/keyboardActivate";
import { successorRelationKeys } from "@/lib/successorRelation";
import { RAG_COLORS } from "@/theme/tokens";
import type { CardType as FSType, RelationType as RType } from "@/types";
import { LABEL_H, LABEL_W, LAYER_LABEL_W, NODE_H, NODE_RX, NODE_W, PAD_X } from "./constants";
import { routeMetamodelGraph } from "./graphRouting";
import { truncate } from "./helpers";

const EDGE_HOVER = RAG_COLORS.amber;
const FONT = "Inter, Roboto, system-ui, sans-serif";

// Fit the fixed SVG boxes at the heavier hover weight, keeping the full accessible name.
function fitLabel(
  context: CanvasRenderingContext2D | null,
  label: string,
  size: number,
  width: number,
) {
  if (!context) return truncate(label, Math.floor(width / (size * 0.6)));
  context.font = `600 ${size}px ${FONT}`;
  if (context.measureText(label).width <= width) return label;
  let prefix = "";
  for (const char of label) {
    if (context.measureText(prefix + char + "…").width > width) break;
    prefix += char;
  }
  return prefix + "…";
}

export interface GraphProps {
  types: FSType[];
  relationTypes: RType[];
  onNodeClick: (key: string) => void;
}

const MetamodelGraph = memo(function MetamodelGraph({
  types,
  relationTypes,
  onNodeClick,
}: GraphProps) {
  const { t, i18n } = useTranslation(["admin"]);
  const theme = useTheme();
  const textDirection = i18n.dir();
  // In RTL, end anchors the physical left edge at the same fixed SVG coordinate.
  const textAnchor = textDirection === "rtl" ? "end" : "start";
  const { categories } = useCardTypeCategories();
  const typeLabel = useTypeLabel();
  const relationLabel = useRelationLabel();
  const dark = theme.palette.mode === "dark";
  const stroke = theme.palette.grey[dark ? 400 : 700];
  const hoverStroke = labelInk(EDGE_HOVER, dark, theme.palette.background.paper);
  const [hoveredNode, setHoveredNode] = useState<string | null>(null);

  /* ================================================================ */
  /*  Build layers                                                     */
  /* ================================================================ */
  // One layer per category, in registry order — a custom category is a layer
  // of its own, never folded into a catch-all. Only types with no category
  // share the last, "Uncategorized" layer.
  const layers = useMemo(
    () =>
      groupCardTypesByCategory(types, { locale: i18n.language, categories }).map((g) => ({
        key: g.key,
        label: g.label ?? t("metamodel.uncategorized"),
        nodes: g.types,
      })),
    [types, i18n.language, categories, t],
  );

  const { visibleTypes, layout, verbs, layerCaptions } = useMemo(() => {
    const context = document.createElement("canvas").getContext("2d");
    const layerCaptions = layers.map((layer) =>
      fitLabel(context, layer.label, 12, LAYER_LABEL_W - 40),
    );
    const visibleTypes = layers
      .flatMap((layer) => layer.nodes)
      .map((type) => {
        const label = typeLabel(type);
        return { ...type, label, caption: fitLabel(context, label, 12, NODE_W - 52) };
      });
    const drawn = new Set(visibleTypes.map((type) => type.key));
    // Only the canonical lineage relation is implicit. Other self-links get loops.
    const successorKeys = successorRelationKeys(relationTypes);
    const verbs = new Map<string, string>();
    const visibleRelations = relationTypes
      .filter(
        (r) =>
          !r.is_hidden &&
          !successorKeys.has(r.key) &&
          drawn.has(r.source_type_key) &&
          drawn.has(r.target_type_key),
      )
      .map((r) => {
        const verb = relationLabel(r);
        verbs.set(r.key, verb);
        return { ...r, label: fitLabel(context, verb, 10, LABEL_W - 10) };
      });
    const layout = routeMetamodelGraph(
      layers.map((l) => l.nodes.map((n) => n.key)),
      visibleRelations,
    );
    return { visibleTypes, layout, verbs, layerCaptions };
  }, [layers, relationTypes, relationLabel, typeLabel]);

  if (visibleTypes.length === 0) {
    return (
      <Box sx={{ p: 4, textAlign: "center" }}>
        <Typography color="text.secondary">{t("metamodel.graph.noTypes")}</Typography>
      </Box>
    );
  }

  return (
    <Box
      sx={{
        overflow: "auto",
        border: "1px solid",
        borderColor: "divider",
        borderRadius: 2,
        bgcolor: "action.hover",
      }}
    >
      <svg
        direction="ltr"
        width={layout.width}
        height={layout.height}
        style={{ display: "block", minWidth: layout.width }}
      >
        <title>{t("metamodel.graph.title")}</title>
        <style>{`
          .mm-edge:hover > path[marker-end], .mm-edge-hl > path[marker-end] { stroke: ${hoverStroke}; stroke-width: 2; marker-end: url(#mm-arrow-hover); }
          .mm-edge:hover .mm-edge-label rect, .mm-edge-hl .mm-edge-label rect { fill: ${EDGE_HOVER}; fill-opacity: 1; stroke: ${hoverStroke}; }
          .mm-edge:hover .mm-edge-label text, .mm-edge-hl .mm-edge-label text { fill: ${inkOn(EDGE_HOVER)}; font-weight: 600; }
        `}</style>
        <defs>
          <marker id="mm-arrow" markerWidth="9" markerHeight="6" refX="9" refY="3" orient="auto">
            <path d="M0,0.5 L9,3 L0,5.5 Z" fill={stroke} />
          </marker>
          <marker
            id="mm-arrow-hover"
            markerWidth="9"
            markerHeight="6"
            refX="9"
            refY="3"
            orient="auto"
          >
            <path d="M0,0.5 L9,3 L0,5.5 Z" fill={hoverStroke} />
          </marker>
          <filter id="mm-shadow" x="-8%" y="-8%" width="120%" height="140%">
            <feDropShadow
              dx="0"
              dy="2"
              stdDeviation="4"
              floodColor={theme.palette.common.black}
              floodOpacity="0.12"
            />
          </filter>
        </defs>

        {/* ---- Layer backgrounds + labels ---- */}
        {layers.map((ll, li) => (
          <g key={ll.key}>
            <rect
              x={LAYER_LABEL_W - 4}
              y={layout.tops[li] - 16}
              width={layout.width - LAYER_LABEL_W + 4 - PAD_X + 20}
              height={NODE_H + 32}
              rx={10}
              fill={theme.palette.action.hover}
              stroke={theme.palette.divider}
              strokeWidth={1}
              strokeDasharray="6 3"
            />
            <text
              direction={textDirection}
              textAnchor={textAnchor}
              x={16}
              y={layout.tops[li] + NODE_H / 2 + 5}
              fontSize={12}
              fontWeight={600}
              fill={theme.palette.text.secondary}
              fontFamily={FONT}
            >
              {layerCaptions[li] !== ll.label && <title>{ll.label}</title>}
              {layerCaptions[li]}
            </text>
          </g>
        ))}

        {/* ---- Edges ---- */}
        {layout.edges.map((e) => (
          <g
            key={e.key}
            className={`mm-edge${hoveredNode && (e.srcType === hoveredNode || e.tgtType === hoveredNode) ? " mm-edge-hl" : ""}`}
          >
            <path
              d={e.d}
              fill="none"
              stroke={stroke}
              strokeWidth={1.2}
              markerEnd="url(#mm-arrow)"
            />
            {/* Invisible wider hit area for hover */}
            <path d={e.d} fill="none" stroke="transparent" strokeWidth={12} />
            <g className="mm-edge-label">
              {verbs.get(e.key) !== e.label && <title>{verbs.get(e.key)}</title>}
              <rect
                x={e.labelX - LABEL_W / 2}
                y={e.labelY - LABEL_H / 2}
                width={LABEL_W}
                height={LABEL_H}
                rx={5}
                fill={theme.palette.background.paper}
                fillOpacity={0.92}
                stroke={theme.palette.divider}
                strokeWidth={0.5}
              />
              <text
                direction={textDirection}
                aria-label={verbs.get(e.key)}
                x={e.labelX}
                y={e.labelY + 4}
                textAnchor="middle"
                fontSize={10}
                fill={theme.palette.text.secondary}
                fontFamily={FONT}
              >
                {e.label}
              </text>
            </g>
          </g>
        ))}

        {/* ---- Nodes ---- */}
        {visibleTypes.map((t) => {
          const pos = layout.nodes[t.key];
          if (!pos) return null;
          return (
            // biome-ignore lint/a11y/useSemanticElements: an SVG group cannot be a native button, so role="button" with a key handler is the only form
            <g
              key={t.key}
              data-testid={`metamodel-type-${t.key}`}
              style={{ cursor: "pointer" }}
              role="button"
              tabIndex={0}
              aria-label={t.label}
              onClick={() => onNodeClick(t.key)}
              onKeyDown={onActivateKey(() => onNodeClick(t.key))}
              onMouseEnter={() => setHoveredNode(t.key)}
              onMouseLeave={() => setHoveredNode(null)}
            >
              {t.caption !== t.label && <title>{t.label}</title>}
              <rect
                x={pos.x}
                y={pos.y}
                width={NODE_W}
                height={NODE_H}
                rx={NODE_RX}
                fill={t.color}
                filter="url(#mm-shadow)"
              />
              {/* Icon via Material Symbols font */}
              <text
                direction="ltr"
                textAnchor="start"
                x={pos.x + 14}
                y={pos.y + NODE_H / 2 + 7}
                fontFamily="Material Symbols Outlined"
                fontSize={22}
                fill={inkOn(t.color)}
                opacity={0.92}
              >
                {t.icon}
              </text>
              {/* Label */}
              <text
                direction={textDirection}
                textAnchor={textAnchor}
                x={pos.x + 42}
                y={pos.y + NODE_H / 2 + 5}
                fontSize={12}
                fontWeight={600}
                fill={inkOn(t.color)}
                fontFamily={FONT}
              >
                {t.caption}
              </text>
            </g>
          );
        })}
      </svg>
    </Box>
  );
});

export default MetamodelGraph;
