import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { getElementLineIntersection } from "diagram-js/lib/layout/LayoutUtil";
import { useId, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { DiagramCanvasToolbar, DiagramTool } from "@/components/DiagramEditorToolbar";
import { ARCHIMATE_LAYER_COLORS, ARCHIMATE_TEXT_COLOR } from "@/theme/tokens";
import type {
  FilteredArchimateConnection,
  FilteredArchimateNode,
  FilteredArchimateRgb,
  FilteredArchimateView as Projection,
} from "@/types";
import { wrapText } from "./engine/ArchimateRenderer";
import { connectionStyle, type MarkerId } from "./engine/connectionStyle";
import { GLYPHS, type GlyphOp } from "./engine/icons";
import {
  GROUPING_DASH,
  glyphOrigin,
  HEADER_HEIGHT,
  nativeElementColors,
  SHAPE_IS_THE_SYMBOL,
} from "./engine/nativeAppearance";
import { bodyDetail, bodyPath, NOTATION, translatePath } from "./engine/notation";
import { relationshipLabelPlacement } from "./engine/relationshipLabel";
import { isElementType } from "./taxonomy/elements";

const projectionColor = (color: FilteredArchimateRgb | null | undefined, fallback: string) =>
  color ? `#${color.map((channel) => channel.toString(16).padStart(2, "0")).join("")}` : fallback;

const linePath = (points: { x: number; y: number }[]) =>
  points.map((p, i) => `${i ? "L" : "M"}${p.x} ${p.y}`).join(" ");
const nodePath = (node: FilteredArchimateNode) =>
  translatePath(
    bodyPath(
      isElementType(node.element_type) ? NOTATION[node.element_type].body : "rect",
      node.width,
      node.height,
    ),
    node.x,
    node.y,
  );

function GlyphPrimitive({ op }: { op: GlyphOp }) {
  switch (op[0]) {
    case "circle":
      return <circle cx={op[1]} cy={op[2]} r={op[3]} />;
    case "line":
      return <line x1={op[1]} y1={op[2]} x2={op[3]} y2={op[4]} />;
    case "rect":
      return <rect x={op[1]} y={op[2]} width={op[3]} height={op[4]} />;
    case "polyline":
      return <polyline points={op[1].join(" ")} />;
    case "path":
      return <path d={op[1]} />;
  }
}

const markerPaths: Partial<Record<MarkerId, string>> = {
  "diamond-filled": "M0 5L5 0L10 5L5 10Z",
  "diamond-hollow": "M0 5L5 0L10 5L5 10Z",
  "arrow-open": "M0 0L10 5L0 10",
  "arrow-filled": "M0 0L10 5L0 10Z",
  "triangle-hollow": "M0 0L10 5L0 10Z",
};
function Marker({ kind, id, color }: { kind: MarkerId; id: string; color: string }) {
  const fills: Partial<Record<MarkerId, string>> = {
    "diamond-hollow": "white",
    "triangle-hollow": "white",
    "arrow-open": "none",
  };
  return (
    <marker
      id={id}
      viewBox="0 0 10 10"
      refX={kind === "dot" ? 5 : 10}
      refY={5}
      markerWidth={10}
      markerHeight={10}
      markerUnits="userSpaceOnUse"
      orient="auto-start-reverse"
      overflow="visible"
    >
      {kind === "dot" ? (
        <circle cx={5} cy={5} r={3.5} fill={color} stroke={color} />
      ) : (
        <path d={markerPaths[kind]} fill={fills[kind] ?? color} stroke={color} strokeWidth={1.2} />
      )}
    </marker>
  );
}
function textPosition(node: FilteredArchimateNode, top: number, size: number, count: number) {
  const horizontal = node.text?.horizontal ?? "center";
  const vertical = node.text?.vertical ?? "top";
  const textHeight = count * (size + 2);
  const xs = { left: 8, right: node.width - 8, center: node.width / 2 };
  const ys = {
    top: top + size + 1,
    bottom: node.height - textHeight - 4 + size,
    middle: top + (node.height - top - textHeight) / 2 + size,
  };
  const anchors = { left: "start", right: "end", center: "middle" } as const;
  return { x: xs[horizontal], y: ys[vertical], anchor: anchors[horizontal] };
}

function nodeAppearance(type: string) {
  return isElementType(type)
    ? { notation: NOTATION[type], colors: nativeElementColors(type) }
    : { notation: NOTATION.Grouping, colors: ARCHIMATE_LAYER_COLORS.other };
}
function edgeStyle(edge: FilteredArchimateConnection) {
  return connectionStyle(edge.relationship_type, {
    accessType: edge.access_type ?? "Write",
    isDirected: edge.is_directed ?? false,
  });
}
function Node({ node }: { node: FilteredArchimateNode }) {
  const { notation, colors } = nodeAppearance(node.element_type);
  const border = projectionColor(node.border, colors.stroke);
  const { body, header, glyph } = notation;
  const top = header ? HEADER_HEIGHT : body === "grouping" ? 18 : 0;
  const size = node.text?.size ?? 12;
  const lines = wrapText(
    node.label,
    Math.floor((node.width - 24) / (size / 2)),
    Math.max(1, Math.floor((node.height - top - 8) / (size + 2))),
  );
  const { x, y, anchor } = textPosition(node, top, size, lines.length);
  const origin = glyphOrigin(body, node.width);
  const detail = bodyDetail(body, node.width, node.height);
  return (
    <g transform={`translate(${node.x} ${node.y})`}>
      <title>{node.label}</title>
      <path
        d={bodyPath(body, node.width, node.height)}
        fill={projectionColor(node.fill, colors.fill)}
        stroke={border}
        strokeWidth={1.5}
        strokeDasharray={body === "grouping" ? GROUPING_DASH : undefined}
      />
      {detail && <path d={detail} fill="none" stroke={border} strokeWidth={1.5} />}
      {header && (
        <rect
          width={node.width}
          height={HEADER_HEIGHT}
          fill={border}
          fillOpacity={0.3}
          stroke={border}
          strokeWidth={1.5}
        />
      )}
      {glyph && !SHAPE_IS_THE_SYMBOL.has(body) && (
        <g
          transform={`translate(${origin.x} ${origin.y})`}
          fill="none"
          stroke={ARCHIMATE_TEXT_COLOR}
          strokeWidth={1.2}
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          {GLYPHS[glyph]?.map((op, index) => (
            <GlyphPrimitive key={`${glyph}-${index}`} op={op} />
          ))}
        </g>
      )}
      <text
        x={x}
        y={y}
        textAnchor={anchor}
        fontSize={size}
        fontFamily={`${node.text?.font ?? "Arial"}, sans-serif`}
        fill={projectionColor(node.text?.color, ARCHIMATE_TEXT_COLOR)}
      >
        {lines.map((line, i) => (
          <tspan key={`${i}-${line}`} x={x} y={y + i * (size + 2)}>
            {line}
          </tspan>
        ))}
      </text>
    </g>
  );
}

function Connection({
  edge,
  source,
  target,
  prefix,
}: {
  edge: FilteredArchimateConnection;
  source: FilteredArchimateNode;
  target: FilteredArchimateNode;
  prefix: string;
}) {
  const points = [
    { x: source.x + source.width / 2, y: source.y + source.height / 2 },
    ...edge.bendpoints,
    { x: target.x + target.width / 2, y: target.y + target.height / 2 },
  ];
  const route = linePath(points);
  points[0] = getElementLineIntersection(nodePath(source), route, true) ?? points[0];
  points[points.length - 1] =
    getElementLineIntersection(nodePath(target), route, false) ?? points[points.length - 1];
  const style = edgeStyle(edge);
  const color = projectionColor(edge.line_color, ARCHIMATE_TEXT_COLOR);
  const label = relationshipLabelPlacement(
    points,
    edge.label_dx ?? 0,
    edge.label_dy ?? 0,
    edge.label_orientation ?? "horizontal",
  );
  const marker = (end: string) => `${prefix}-${edge.id}-${end}`;
  return (
    <g>
      <defs>
        {style.sourceMarker && (
          <Marker kind={style.sourceMarker} id={marker("source")} color={color} />
        )}
        {style.targetMarker && (
          <Marker kind={style.targetMarker} id={marker("target")} color={color} />
        )}
      </defs>
      <path
        data-connection={edge.id}
        d={linePath(points)}
        fill="none"
        stroke={color}
        strokeWidth={1.5}
        strokeDasharray={style.dashArray ?? undefined}
        markerStart={style.sourceMarker ? `url(#${marker("source")})` : undefined}
        markerEnd={style.targetMarker ? `url(#${marker("target")})` : undefined}
      />
      <text
        x={label.x}
        y={label.y}
        dy={-4}
        textAnchor="middle"
        fontSize={12}
        fontFamily="Arial, sans-serif"
        fill={ARCHIMATE_TEXT_COLOR}
        transform={`rotate(${label.rotation} ${label.x} ${label.y})`}
      >
        {edge.label}
      </text>
    </g>
  );
}

/** A presentation-only surface: it never accepts an Exchange model or creates an editor. */
export default function FilteredArchimateView({ view }: { view: Projection }) {
  const { t } = useTranslation("archimate");
  const prefix = useId().replace(/:/g, "");
  const bounds = useMemo(() => {
    const xs = view.nodes.flatMap((n) => [n.x, n.x + n.width]);
    const ys = view.nodes.flatMap((n) => [n.y, n.y + n.height]);
    const minX = Math.min(...xs, view.nodes[0]?.x ?? 0) - 48;
    const minY = Math.min(...ys, view.nodes[0]?.y ?? 0) - 48;
    return {
      x: minX,
      y: minY,
      width: Math.max(400, Math.max(...xs) - minX + 48),
      height: Math.max(240, Math.max(...ys) - minY + 48),
    };
  }, [view]);
  const [camera, setCamera] = useState(bounds);
  const drag = useRef<{ x: number; y: number } | null>(null);
  const nodes = new Map(view.nodes.map((n) => [n.id, n]));
  const zoom = (factor: number) =>
    setCamera((c) => ({
      x: c.x + (c.width * (1 - factor)) / 2,
      y: c.y + (c.height * (1 - factor)) / 2,
      width: c.width * factor,
      height: c.height * factor,
    }));
  return (
    <Box sx={{ display: "flex", flexDirection: "column", minHeight: 360, height: "100%" }}>
      <Alert severity="info" sx={{ borderRadius: 0 }}>
        {t("restricted.notice")}
      </Alert>
      {view.nodes.length === 0 ? (
        <Typography sx={{ p: 4 }} color="text.secondary">
          {t("restricted.empty")}
        </Typography>
      ) : (
        <>
          <DiagramCanvasToolbar>
            <DiagramTool label={t("toolbar.zoomIn")} icon="zoom_in" onClick={() => zoom(0.8)} />
            <DiagramTool label={t("toolbar.zoomOut")} icon="zoom_out" onClick={() => zoom(1.25)} />
            <DiagramTool
              label={t("toolbar.fit")}
              icon="fit_screen"
              onClick={() => setCamera(bounds)}
            />
          </DiagramCanvasToolbar>
          <Box
            component="svg"
            role="img"
            aria-label={t("restricted.title")}
            viewBox={`${camera.x} ${camera.y} ${camera.width} ${camera.height}`}
            sx={{
              flex: 1,
              width: "100%",
              minHeight: 300,
              bgcolor: "background.default",
              touchAction: "none",
              cursor: "grab",
            }}
            onPointerDown={(e) => {
              drag.current = { x: e.clientX, y: e.clientY };
              e.currentTarget.setPointerCapture(e.pointerId);
            }}
            onPointerUp={() => {
              drag.current = null;
            }}
            onPointerCancel={() => {
              drag.current = null;
            }}
            onPointerMove={(e) => {
              if (!drag.current) return;
              const box = e.currentTarget.getBoundingClientRect();
              const scale = Math.max(camera.width / box.width, camera.height / box.height);
              const dx = (e.clientX - drag.current.x) * scale;
              const dy = (e.clientY - drag.current.y) * scale;
              drag.current = { x: e.clientX, y: e.clientY };
              setCamera((c) => ({ ...c, x: c.x - dx, y: c.y - dy }));
            }}
          >
            <title>{t("restricted.title")}</title>
            {view.nodes.map((node) => (
              <Node key={node.id} node={node} />
            ))}
            {view.connections.map((edge) => {
              const source = nodes.get(edge.source_id);
              const target = nodes.get(edge.target_id);
              return source && target ? (
                <Connection
                  key={edge.id}
                  edge={edge}
                  source={source}
                  target={target}
                  prefix={prefix}
                />
              ) : null;
            })}
          </Box>
        </>
      )}
    </Box>
  );
}
