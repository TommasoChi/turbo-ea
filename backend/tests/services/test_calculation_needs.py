import pytest

from app.services.calculation_needs import FormulaNeeds, combined_needs, formula_needs


@pytest.mark.parametrize(
    "formula,types",
    [
        ("COUNT(relations.relA)", {"relA"}),
        ('relations["relA"]', {"relA"}),
        ("relation_count.relA + relation_count['relB']", {"relA", "relB"}),
        ("x = relations.relA\nPLUCK(x, 'name')", {"relA"}),
        ("relations.relA; 1", {"relA"}),
        ("a = b = relations.relA", {"relA"}),
    ],
)
def test_explicit_relation_types(formula, types):
    n = formula_needs(formula)
    assert n.relation_types == frozenset(types) and not n.all_relation_types


@pytest.mark.parametrize(
    "formula",
    [
        "len(relations)",
        "relations.values()",
        'relations.get("relA")',
        "sum(relation_count.values())",
        "k = 'relA'\nrelations[k]",
        "x = relations\nx.relA",
        "relations[0]",
    ],
)
def test_relations_without_a_literal_type_needs_every_type(formula):
    assert formula_needs(formula).all_relation_types


def test_other_roots():
    n = formula_needs("IF(parent, parent.attributes.x, children_count + hierarchy_level)")
    assert (n.parent, n.children, n.hierarchy_level, n.data) == (True, True, True, False)
    assert formula_needs("data.cost * 2") == FormulaNeeds(data=True)
    assert formula_needs("len(children)").children


def test_ppm_root():
    assert formula_needs("ppm.x").ppm
    assert not formula_needs("data.x").ppm


def test_a_root_inside_a_string_reads_nothing():
    assert formula_needs('PLUCK(relations.relA, "parent.name")').parent is False


def test_reads_nothing():
    assert formula_needs('"low"').reads_nothing and formula_needs("TODAY()").reads_nothing
    assert not formula_needs("data.x").reads_nothing
    assert not formula_needs("relations.relA").reads_nothing
    assert not formula_needs("len(relations)").reads_nothing
    assert not formula_needs("ppm.x").reads_nothing
    for root in ("parent", "children", "hierarchy_level"):
        assert not formula_needs(root).reads_nothing


def test_a_variable_named_like_a_root_only_adds_a_need():
    assert formula_needs("parent = 1\nparent + 1").parent


def test_unparsable_line_contributes_nothing():
    assert formula_needs("relations.relA +") == FormulaNeeds()


def test_unparsable_line_does_not_hide_a_parsable_one():
    assert formula_needs("relations.relA +\ndata.x").data


def test_a_null_byte_line_adds_nothing_and_the_next_line_is_read():
    assert formula_needs("data.x\x00\nparent") == FormulaNeeds(parent=True)


def test_a_line_too_deep_to_parse_adds_nothing_and_the_next_line_is_read():
    assert formula_needs("-" * 4900 + "1\nparent") == FormulaNeeds(parent=True)


def test_combined_needs_is_the_union():
    n = combined_needs(["relations.relA", "data.x", "len(relations)"])
    assert n.relation_types == {"relA"} and n.data and n.all_relation_types
    assert combined_needs([]) == FormulaNeeds()


def test_combined_needs_unions_every_root():
    n = combined_needs(["parent", "children", "hierarchy_level", "ppm", "relations.relB"])
    assert (n.parent, n.children, n.hierarchy_level, n.ppm) == (True,) * 4
    assert n.relation_types == {"relB"} and not n.all_relation_types and not n.data
