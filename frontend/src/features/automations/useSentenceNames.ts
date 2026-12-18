import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "@/api/client";
import { fetchCardsByIdsLenient } from "@/api/cardsByIds";
import { useAbortableEffect } from "@/hooks/useLatestRequest";
import type {
  AutomationConditionGroup,
  AutomationRule,
  AutomationVocabulary,
  CardType,
  TagGroup,
  TranslationMap,
} from "@/types";
import { getVocabulary } from "./api";
import { isGroup, valueKind } from "./ruleModel";

type Names = Record<string, string>;
interface RefIds {
  users: Set<string>;
  tags: Set<string>;
  cards: Set<string>;
}

const ids = (v: unknown): string[] => (Array.isArray(v) ? v : [v]).filter((x): x is string => typeof x === "string");

const ACTION_REF_KEYS: Record<string, keyof RefIds> = { card_id: "cards", user_id: "users", tag_ids: "tags" };
const CONDITION_REF_KINDS: Record<string, keyof RefIds> = { user: "users", tags: "tags", card: "cards", cards: "cards" };

function actionRefs(node: unknown, out: RefIds) {
  if (Array.isArray(node)) return node.forEach((n) => actionRefs(n, out));
  if (!node || typeof node !== "object") return;
  for (const [k, v] of Object.entries(node)) {
    const bucket = ACTION_REF_KEYS[k];
    if (bucket) ids(v).forEach((i) => out[bucket].add(i));
    else actionRefs(v, out);
  }
}

function conditionRefs(group: AutomationConditionGroup, vocabulary: AutomationVocabulary | undefined, out: RefIds) {
  for (const m of group.members) {
    if (isGroup(m)) conditionRefs(m, vocabulary, out);
    else if (vocabulary && m.value) {
      const bucket = CONDITION_REF_KINDS[valueKind(vocabulary, m.field, m.op)];
      if (bucket) ids(m.value).forEach((i) => out[bucket].add(i));
    }
  }
}

/** Every user, tag and card id a rule's conditions and actions point at. */
function collectRefs(rule: AutomationRule, vocabulary: AutomationVocabulary | undefined, out: RefIds) {
  actionRefs(rule.actions, out);
  conditionRefs(rule.conditions, vocabulary, out);
}

interface Labelled {
  key: string;
  label: string;
  translations?: TranslationMap;
}

/** Field and option names by vocabulary path, from the metamodel's own labels, never the vocabulary's. */
export function fieldNamesFor(
  type: CardType | undefined,
  vocabulary: AutomationVocabulary | undefined,
  roleNames: Names,
  label: (e: Labelled) => string,
  builtin: (path: string) => string,
) {
  const fieldNames: Names = {};
  const optionNames: Record<string, Names> = {};
  const defs = (type?.fields_schema ?? []).flatMap((s) => s.fields);
  const nameOf = (path: string): string => {
    const dot = path.indexOf(".");
    const [scope, key] = [path.slice(0, dot), path.slice(dot + 1)];
    if (scope === "attributes") {
      const def = defs.find((d) => d.key === key);
      return def ? label(def) : "";
    }
    if (scope === "stakeholders") return roleNames[key] ?? "";
    return builtin(path);
  };
  for (const { path } of vocabulary?.fields ?? []) {
    const name = nameOf(path);
    if (name) fieldNames[path] = name;
    const options = defs.find((d) => `attributes.${d.key}` === path)?.options;
    if (options) optionNames[path] = Object.fromEntries(options.map((o) => [o.key, label(o)]));
  }
  return { fieldNames, optionNames };
}

/**
 * What a rule list needs to word its sentences: the vocabulary of every card type the rules work on,
 * and the names behind the user, tag and card ids they mention. An id nobody can name reads as a neutral
 * phrase, never as the id.
 */
export function useSentenceNames(rules: AutomationRule[]) {
  const { t } = useTranslation("automations");
  const [vocabularies, setVocabularies] = useState<Record<string, AutomationVocabulary>>({});
  const [failed, setFailed] = useState(false);
  const [names, setNames] = useState<{ userNames: Names; tagNames: Names; cardNames: Names }>({
    userNames: {},
    tagNames: {},
    cardNames: {},
  });

  const subjectKey = [...new Set(rules.map((r) => r.subject_type))].sort().join("|");
  useAbortableEffect(
    async ({ isCurrent }) => {
      const subjects = subjectKey ? subjectKey.split("|") : [];
      const loaded = await Promise.all(subjects.map((s) => getVocabulary(s).then((v) => [s, v] as const, () => null)));
      if (!isCurrent()) return;
      setVocabularies(Object.fromEntries(loaded.filter((e) => e !== null)));
      setFailed(loaded.some((e) => e === null));
    },
    [subjectKey],
  );

  const refs = useMemo(() => {
    const out: RefIds = { users: new Set(), tags: new Set(), cards: new Set() };
    for (const r of rules) collectRefs(r, vocabularies[r.subject_type], out);
    return out;
  }, [rules, vocabularies]);
  const refKey = [refs.users, refs.tags, refs.cards].map((s) => [...s].sort().join(",")).join("|");

  useAbortableEffect(
    async ({ isCurrent, signal }) => {
      const [users, groups, cards] = await Promise.all([
        refs.users.size ? api.get<{ id: string; display_name: string }[]>("/users", { signal }).catch(() => []) : [],
        refs.tags.size ? api.get<TagGroup[]>("/tag-groups", { signal }).catch(() => []) : [],
        refs.cards.size ? fetchCardsByIdsLenient(refs.cards, { signal }).then((r) => r.cards) : [],
      ]);
      if (!isCurrent()) return;
      const neutral = (set: Set<string>, phrase: string): Names => Object.fromEntries([...set].map((i) => [i, phrase]));
      setNames({
        userNames: { ...neutral(refs.users, t("names.user")), ...Object.fromEntries(users.map((u) => [u.id, u.display_name])) },
        tagNames: {
          ...neutral(refs.tags, t("names.tag")),
          ...Object.fromEntries(groups.flatMap((g) => g.tags).map((tag) => [tag.id, tag.name])),
        },
        cardNames: { ...neutral(refs.cards, t("names.card")), ...Object.fromEntries(cards.map((c) => [c.id, c.name])) },
      });
    },
    [refKey, t],
  );

  return { vocabularies, vocabularyFailed: failed, ...names };
}
