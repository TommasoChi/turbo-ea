"""Reserved Exchange string properties, independent of inventory authorization."""

from collections.abc import Iterator, Mapping
from xml.etree.ElementTree import Element, SubElement

NS = "{http://www.opengroup.org/xsd/archimate/3.0/}"
XSI = "{http://www.w3.org/2001/XMLSchema-instance}type"
CARD_ID_DEFINITION = "propid-turboea-cardId"
RELATION_ID_DEFINITION = "propid-turboea-relationId"
RELATION_TYPE_DEFINITION = "propid-turboea-relationType"
SYNC_INTENT_DEFINITION = "propid-turboea-syncIntent"
VIEW_APPEARANCE_DEFINITION = "propid-turboea-viewAppearance"
SYNC_DEFINITIONS = {
    RELATION_ID_DEFINITION: "turboea:relationId",
    RELATION_TYPE_DEFINITION: "turboea:relationType",
    SYNC_INTENT_DEFINITION: "turboea:syncIntent",
}


def localized_text(subject: Element, tag: str) -> str:
    values = subject.findall(f"{NS}{tag}")
    english = next(
        (
            value
            for value in values
            if value.get("{http://www.w3.org/XML/1998/namespace}lang", "").lower().split("-")[0]
            == "en"
        ),
        None,
    )
    selected = english if english is not None else next(iter(values), None)
    return selected.text or "" if selected is not None else ""


def property_values(subject: Element, ref: str) -> list[str]:
    properties = _properties(subject)
    if properties is None:
        return []
    result = []
    for prop in properties.findall(f"{NS}property"):
        if prop.get("propertyDefinitionRef") != ref:
            continue
        values = prop.findall(f"{NS}value")
        if len(values) != 1 or len(values[0]):
            raise ValueError("Property must have one plain string value")
        result.append(values[0].text or "")
    return result


def _properties(subject: Element) -> Element | None:
    containers = subject.findall(f"{NS}properties")
    if len(containers) > 1:
        raise ValueError("Duplicate properties containers")
    return containers[0] if containers else None


def reserved_property_errors(
    root: Element, definitions: Mapping[str, str], subjects: list[Element]
) -> Iterator[str]:
    """Reject spoofed definitions, misplaced values and duplicate string values."""
    yield from _definition_errors(root, definitions)
    found = {
        item.get("identifier")
        for item in root.findall(f"{NS}propertyDefinitions/{NS}propertyDefinition")
    }
    yield from _value_errors(root, definitions, subjects, found)


def _definition_errors(root: Element, definitions: Mapping[str, str]) -> Iterator[str]:
    legal_defs = root.findall(f"{NS}propertyDefinitions/{NS}propertyDefinition")
    found: set[str] = set()
    for definition in root.iter(f"{NS}propertyDefinition"):
        ident = definition.get("identifier", "")
        name = definition.findtext(f"{NS}name")
        if ident not in definitions:
            if name in definitions.values():
                yield "Reserved property name has a foreign identifier"
            continue
        if (
            definition not in legal_defs
            or ident in found
            or definition.get("type") != "string"
            or name != definitions[ident]
        ):
            yield "Invalid or duplicate reserved property definition"
        found.add(ident)


def _value_errors(
    root: Element,
    definitions: Mapping[str, str],
    subjects: list[Element],
    found: set[str | None],
) -> Iterator[str]:
    legal_values = {
        prop for subject in subjects for prop in subject.findall(f"{NS}properties/{NS}property")
    }
    for prop in root.iter(f"{NS}property"):
        ref = prop.get("propertyDefinitionRef", "")
        if ref not in definitions:
            continue
        if prop not in legal_values or ref not in found:
            yield "Reserved property is misplaced or has no definition"
        values = prop.findall(f"{NS}value")
        if len(values) != 1 or len(values[0]):
            yield "Reserved property must have one plain string value"
    for subject in subjects:
        for ref in definitions:
            try:
                if len(property_values(subject, ref)) > 1:
                    yield "Duplicate reserved property value"
            except ValueError:
                yield "Invalid reserved property value"


def replace_properties(root: Element, subject: Element, values: Mapping[str, str | None]) -> None:
    properties = _properties(subject)
    if properties is not None:
        for prop in list(properties):
            if prop.get("propertyDefinitionRef") in values:
                properties.remove(prop)
        if not len(properties):
            subject.remove(properties)
            properties = None
    for ref, value in values.items():
        if value is not None:
            if properties is None:
                properties = SubElement(subject, f"{NS}properties")
            prop = SubElement(properties, f"{NS}property", propertyDefinitionRef=ref)
            SubElement(prop, f"{NS}value").text = value


def ensure_definition(root: Element, ref: str, name: str) -> None:
    definitions = root.find(f"{NS}propertyDefinitions")
    if definitions is None:
        definitions = SubElement(root, f"{NS}propertyDefinitions")
    if any(item.get("identifier") == ref for item in definitions):
        return
    definition = SubElement(definitions, f"{NS}propertyDefinition", identifier=ref, type="string")
    SubElement(definition, f"{NS}name").text = name
