import MaterialSymbol from "@/components/MaterialSymbol";

/** A decorative icon: hidden from assistive technology so the glyph name never reads as text. */
export default function Glyph({ icon, size = 18 }: { icon: string; size?: number }) {
  return (
    <span aria-hidden="true" style={{ display: "inline-flex" }}>
      <MaterialSymbol icon={icon} size={size} />
    </span>
  );
}
