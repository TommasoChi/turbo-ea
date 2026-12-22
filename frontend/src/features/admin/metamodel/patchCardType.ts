import { api } from "@/api/client";
import type { CardType, SavedType } from "@/types";

// The server can finish rescoring an earlier edit after a later PATCH returns.
let nextSequence = 0;

export async function patchCardType(
  key: string,
  body: Record<string, unknown>,
): Promise<SavedType> {
  const sequence = ++nextSequence;
  const type = await api.patch<CardType>(`/metamodel/types/${key}`, body);
  return { type, sequence };
}
