import { hasPermission } from "@/components/RequirePermission";
import { useArchimateEnabled } from "@/hooks/useArchimateEnabled";
import { ARCHIMATE_MANAGE_ANY_LAYER } from "@/lib/routePermissions";
import type { DiagramGalleryRow } from "@/types";

export function useDiagramAccess(permissions?: Record<string, boolean>) {
  const { archimateEnabled } = useArchimateEnabled();
  const canCreateDrawio = hasPermission(permissions, "diagrams.manage");
  const canManageNative = hasPermission(permissions, ARCHIMATE_MANAGE_ANY_LAYER);
  const canCreateArchimate = archimateEnabled && canManageNative;
  return {
    canCreateDrawio,
    canCreateArchimate,
    canCreate: canCreateDrawio || canCreateArchimate,
    canChoose: canCreateDrawio && canCreateArchimate,
    defaultKind: canCreateDrawio ? "drawio" as const : "archimate" as const,
    // Gallery rows omit the span. The server verifies each viewpoint on write.
    canEdit: (row: DiagramGalleryRow) => row.kind === "archimate" ? canManageNative : canCreateDrawio,
  };
}
