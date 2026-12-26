import { useCallback, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { ApiError } from "@/api/client";
import { fetchCardsByIdsLenient } from "@/api/cardsByIds";
import { fetchUserOptions } from "@/components/UserMultiSelect";
import { useApiQuery } from "@/hooks/useApiQuery";
import { useAbortableEffect } from "@/hooks/useLatestRequest";
import { useMetamodel } from "@/hooks/useMetamodel";
import { useFieldLabel, useOptionLabel, useRelationLabel, useSubtypeLabel, useTypeLabel } from "@/hooks/useResolveLabel";
import { compareStrings } from "@/lib/compareStrings";
import type {
  AutomationConditionGroup,
  AutomationRule,
  AutomationVocabulary,
  AutomationVocabularyField,
  CardType,
  TagGroup,
  TranslationMap,
} from "@/types";
import { SURVEY_SUBJECT } from "./actionModel";
import { getVocabulary } from "./api";
import { isGroup, isHiddenCard, valueKind } from "./ruleModel";
import type { SummaryLabels } from "./summary";

/** What a sentence's names depend on: the card type and what the conditions and actions point at. */
type RuleRefs = Pick<AutomationRule, "subject_type" | "conditions" | "actions">;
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
      // A hidden card is a token, not an id: it has no name to look up.
      if (bucket) ids(m.value).filter((i) => !isHiddenCard(i)).forEach((i) => out[bucket].add(i));
    }
  }
}

/** Every user, tag and card id a rule's conditions and actions point at. */
function collectRefs(rule: RuleRefs, vocabulary: AutomationVocabulary | undefined, out: RefIds) {
  actionRefs(rule.actions, out);
  conditionRefs(rule.conditions, vocabulary, out);
}

interface Labelled {
  key: string;
  label: string;
  translations?: TranslationMap;
}

interface FieldNameInput {
  type: CardType | undefined;
  vocabulary: AutomationVocabulary | undefined;
  /** Stakeholder role and relation type names, by key. */
  roleNames: Names;
  relationNames: Names;
  /** Card type names, by key: what a survey's target type is picked from. */
  typeNames?: Names;
  /** The entity-aware label resolvers of the metamodel. */
  label: { field: (e: Labelled) => string; option: (e: Labelled) => string; subtype: (e: Labelled) => string };
  /** The `automations` namespace's `t`, and whether it holds a key. */
  t: (key: string, values?: Record<string, string | number>) => string;
  exists: (key: string) => boolean;
}

/** A built-in field is named by an i18n key made of its path; a key the table lacks gives no name. */
const pathKey = (path: string) => path.replace(/\./g, "_");

function builtinName(path: string, { t, exists }: FieldNameInput): string | undefined {
  const lifecycle = /^lifecycle\.(plan|phaseIn|active|phaseOut|endOfLife)$/.exec(path);
  if (lifecycle) return t("field.lifecycle_date", { phase: t(`common:lifecycle.${lifecycle[1]}`) });
  const key = `field.${pathKey(path)}`;
  return exists(key) ? t(key) : undefined;
}

function fieldName(f: AutomationVocabularyField, input: FieldNameInput, def: Labelled | undefined) {
  const key = f.key ?? "";
  if (f.source === "attribute") return def && input.label.field(def);
  if (f.source === "stakeholder") return input.roleNames[key];
  if (f.source === "relation") return input.relationNames[key];
  return builtinName(f.path, input);
}

/** The end-of-life statuses the card page already names, under their `cards:eol.status.*` keys. */
const EOL_STATUS_KEYS: Record<string, string> = {
  eol: "endOfLife",
  approaching: "approachingEol",
  supported: "supported",
  unknown: "unknown",
};

type AttributeDef = Labelled & { options?: Labelled[] };

function optionName(key: string, f: AutomationVocabularyField, input: FieldNameInput, def: AttributeDef | undefined) {
  if (f.source === "attribute") {
    const option = def?.options?.find((o) => o.key === key);
    return option && input.label.option(option);
  }
  if (f.path === "subtype") {
    const subtype = input.type?.subtypes?.find((s) => s.key === key);
    return subtype && input.label.subtype(subtype);
  }
  if (f.path === "target_type") return input.typeNames?.[key];
  const eol = f.path === "eol.status" ? EOL_STATUS_KEYS[key] : undefined;
  if (eol) return input.t(`cards:eol.status.${eol}`);
  const optionKey = `option.${pathKey(f.path)}.${key}`;
  return input.exists(optionKey) ? input.t(optionKey) : undefined;
}

function optionNamesOf(f: AutomationVocabularyField, input: FieldNameInput, def: AttributeDef | undefined) {
  const entries = (f.options ?? []).map((o) => [o.key, optionName(o.key, f, input, def)] as const);
  return f.options ? Object.fromEntries(entries.filter((e): e is [string, string] => !!e[1])) : undefined;
}

/**
 * Field and option names by vocabulary path, from identifiers: the metamodel's own labels for attributes,
 * relation types and stakeholder roles, i18n keys for everything built in. A name nobody can give is left
 * out, and the sentence then says "a field" (or the missing text for an option): never a key or an empty text.
 */
export function fieldNamesFor(input: FieldNameInput) {
  const fieldNames: Names = {};
  const optionNames: Record<string, Names> = {};
  const defs = (input.type?.fields_schema ?? []).flatMap((s) => s.fields);
  for (const f of input.vocabulary?.fields ?? []) {
    const def = f.source === "attribute" ? defs.find((d) => d.key === f.key) : undefined;
    const name = fieldName(f, input, def);
    if (name) fieldNames[f.path] = name;
    const options = optionNamesOf(f, input, def);
    if (options) optionNames[f.path] = options;
  }
  return { fieldNames, optionNames };
}

/**
 * Everything that words a rule's sentence and names its fields, from the metamodel: one place for the rules
 * list and the editor. Roles, subtypes and relation verbs are named for the rule's own card type: two types
 * may share a subtype key, and a relation type read from its target end takes its reverse verb. A type no
 * longer in the metamodel reads as a neutral phrase, never as its key.
 */
export function useSentenceLabels() {
  const { t, i18n } = useTranslation("automations");
  const { types, relationTypes } = useMetamodel();
  const typeLabel = useTypeLabel();
  const relationLabel = useRelationLabel();
  const subtypeLabel = useSubtypeLabel();
  const optionLabel = useOptionLabel();
  const fieldLabel = useFieldLabel();

  const typeNames = useMemo(
    () => Object.fromEntries([...types.map((ty) => [ty.key, typeLabel(ty)]), [SURVEY_SUBJECT, t("subject.surveys")]]),
    [types, typeLabel, t],
  );
  const typeName = (key: string) => typeNames[key] ?? t("list.unknownType");

  // Stable between renders, so a grid that words its cells with it is not rebuilt on every one.
  const labelsFor = useCallback(
    (
      subject: string,
      vocabulary: AutomationVocabulary | undefined,
      refs: Pick<SummaryLabels, "tagNames" | "userNames" | "cardNames">,
    ): SummaryLabels => {
      const type = types.find((k) => k.key === subject);
      const verb = (r: (typeof relationTypes)[number]) =>
        relationLabel(r, r.target_type_key === subject && r.source_type_key !== subject);
      const roleNames = Object.fromEntries((type?.stakeholder_roles ?? []).map((r) => [r.key, optionLabel(r)]));
      const relationNames = Object.fromEntries(relationTypes.map((r) => [r.key, verb(r)]));
      const bound = (key: string, values?: Record<string, string | number>) => t(key, values) as string;
      return {
        t: bound,
        vocabulary,
        typeNames,
        roleNames,
        subtypeNames: Object.fromEntries((type?.subtypes ?? []).map((s) => [s.key, subtypeLabel(s)])),
        relationNames,
        ...fieldNamesFor({
          type,
          vocabulary,
          roleNames,
          relationNames,
          typeNames,
          label: { field: fieldLabel, option: optionLabel, subtype: subtypeLabel },
          t: bound,
          exists: (key) => i18n.exists(key, { ns: "automations" }),
        }),
        ...refs,
      };
    },
    [types, relationTypes, typeNames, relationLabel, subtypeLabel, optionLabel, fieldLabel, t, i18n],
  );

  return { typeNames, typeName, labelsFor };
}

const sorted = (s: Set<string>) => [...s].sort(compareStrings).join(",");

const named = (wanted: Set<string>, fetched: Names, phrase: string): Names =>
  Object.fromEntries([...wanted].map((id) => [id, fetched[id] ?? phrase]));

/**
 * What a rule list needs to word its sentences: the vocabulary of every card type the rules work on,
 * and the names behind the user, tag and card ids they mention. Each id kind is fetched on its own and
 * only when its own ids change; an id nobody can name reads as a neutral phrase, added at render time,
 * never as the id. A page that already queries the tag groups passes its query, so they are not asked for twice.
 * A card type that no longer exists (the vocabulary answers 404) is `vocabularyMissing`, not a failure to retry.
 */
export function useSentenceNames(rules: RuleRefs[], tagGroupsQuery?: { data: TagGroup[] | undefined }) {
  const { t } = useTranslation("automations");
  const [vocabularies, setVocabularies] = useState<Record<string, AutomationVocabulary>>({});
  const [failed, setFailed] = useState(false);
  const [missing, setMissing] = useState(false);
  const [users, setUsers] = useState<Names>({});
  const [cards, setCards] = useState<Names>({});

  const subjectKey = [...new Set(rules.map((r) => r.subject_type))].sort(compareStrings).join("|");
  useAbortableEffect(
    async ({ isCurrent }) => {
      const subjects = subjectKey ? subjectKey.split("|") : [];
      const errors: unknown[] = [];
      const loaded = await Promise.all(
        subjects.map((s) => getVocabulary(s).then((v) => [s, v] as const, (e: unknown) => (errors.push(e), null))),
      );
      if (!isCurrent()) return;
      const unknownType = (e: unknown) => e instanceof ApiError && e.status === 404;
      setVocabularies(Object.fromEntries(loaded.filter((e) => e !== null)));
      setMissing(errors.some(unknownType));
      setFailed(errors.some((e) => !unknownType(e)));
    },
    [subjectKey],
  );

  const refs = useMemo(() => {
    const out: RefIds = { users: new Set(), tags: new Set(), cards: new Set() };
    for (const r of rules) collectRefs(r, vocabularies[r.subject_type], out);
    return out;
  }, [rules, vocabularies]);
  const [userKey, cardKey] = [sorted(refs.users), sorted(refs.cards)];

  useAbortableEffect(
    async ({ isCurrent }) => {
      if (!refs.users.size) return setUsers({});
      const list = await fetchUserOptions().catch(() => []);
      if (isCurrent()) setUsers(Object.fromEntries(list.map((u) => [u.id, u.display_name])));
    },
    [userKey],
  );
  const ownGroups = useApiQuery<TagGroup[]>(!tagGroupsQuery && refs.tags.size ? "/tag-groups" : null).data;
  const groups = tagGroupsQuery ? tagGroupsQuery.data : ownGroups;
  const tags = useMemo(
    () => Object.fromEntries((groups ?? []).flatMap((g) => g.tags).map((tag) => [tag.id, tag.name])),
    [groups],
  );
  useAbortableEffect(
    async ({ isCurrent, signal }) => {
      if (!refs.cards.size) return setCards({});
      const { cards: found } = await fetchCardsByIdsLenient(refs.cards, { signal });
      if (isCurrent()) setCards(Object.fromEntries(found.map((c) => [c.id, c.name])));
    },
    [cardKey],
  );

  const userNames = useMemo(() => named(refs.users, users, t("names.user")), [refs, users, t]);
  const tagNames = useMemo(() => named(refs.tags, tags, t("names.tag")), [refs, tags, t]);
  const cardNames = useMemo(() => named(refs.cards, cards, t("names.card")), [refs, cards, t]);

  return { vocabularies, vocabularyFailed: failed, vocabularyMissing: missing, userNames, tagNames, cardNames };
}
