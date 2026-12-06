import ast

import pytest

from app.services.calculation_needs import (
    COMPREHENSION,
    KEY_ARGUMENT,
    METHOD_CALL,
    RELATIONS_WITHOUT_TYPE,
    STATEMENT,
    FormulaNeeds,
    combined_needs,
    forbidden_forms,
    formula_error,
    formula_needs,
    validate_syntax,
)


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


def test_a_line_too_deep_to_parse_adds_nothing_and_the_next_line_is_read(monkeypatch):
    real_parse = ast.parse

    def parse(source, *args, **kwargs):
        if source.startswith("deep_line_unique"):
            raise RecursionError("maximum recursion depth exceeded")
        return real_parse(source, *args, **kwargs)

    monkeypatch.setattr("app.services.calculation_needs.ast.parse", parse)
    assert formula_needs("deep_line_unique + data.x\nparent") == FormulaNeeds(parent=True)


# ast.parse raises MemoryError ("Parser stack overflowed"), not RecursionError, for these.
PARSER_OVERFLOW = ["-" * 100000 + "1", "(" * 199 + "-" * 4500 + "1" + ")" * 199]


@pytest.mark.parametrize("formula", PARSER_OVERFLOW, ids=["unbounded", "within_cap"])
def test_a_parser_stack_overflow_adds_nothing(formula):
    assert formula_needs(formula) == FormulaNeeds()


@pytest.mark.parametrize("formula", PARSER_OVERFLOW, ids=["unbounded", "within_cap"])
def test_validate_syntax_reports_a_parser_stack_overflow_as_too_deep(formula):
    assert validate_syntax(formula) == (
        "Formula has a syntax error on line 1: the expression is nested too deeply"
    )


def test_combined_needs_is_the_union():
    n = combined_needs(["relations.relA", "data.x", "len(relations)"])
    assert n.relation_types == {"relA"} and n.data and n.all_relation_types
    assert combined_needs([]) == FormulaNeeds()


def test_combined_needs_unions_every_root():
    n = combined_needs(["parent", "children", "hierarchy_level", "ppm", "relations.relB"])
    assert (n.parent, n.children, n.hierarchy_level, n.ppm) == (True,) * 4
    assert n.relation_types == {"relB"} and not n.all_relation_types and not n.data


@pytest.mark.parametrize(
    "formula",
    [
        "data.x * 2",
        'IF(data.x, "a", "b")',
        "x = data.a\nx + 1",
        "relations.app_to_itc[0].name",
    ],
)
def test_validate_syntax_accepts_a_readable_formula(formula):
    assert validate_syntax(formula) is None


@pytest.mark.parametrize(
    "formula,line",
    [("data.x +", 1), ("x = 1\n(data.y", 2), ("# note\n\ny = 1\ndata.x +", 2)],
)
def test_validate_syntax_names_the_first_bad_line(formula, line):
    message = validate_syntax(formula)
    assert message is not None
    assert message.startswith(f"Formula has a syntax error on line {line}: ")
    assert not message.endswith(": ")


def test_validate_syntax_reports_a_too_deep_expression(monkeypatch):
    def boom(*_a, **_k):
        raise RecursionError("maximum recursion depth exceeded")

    monkeypatch.setattr("app.services.calculation_needs.ast.parse", boom)
    assert validate_syntax("1") == (
        "Formula has a syntax error on line 1: the expression is nested too deeply"
    )


def test_validate_syntax_reports_a_value_error(monkeypatch):
    def boom(*_a, **_k):
        raise ValueError("source code string cannot contain null bytes")

    monkeypatch.setattr("app.services.calculation_needs.ast.parse", boom)
    assert validate_syntax("1") == (
        "Formula has a syntax error on line 1: source code string cannot contain null bytes"
    )


def test_formula_needs_reads_everything_when_the_walk_fails(monkeypatch):
    def boom(*_args):
        raise RuntimeError("walk failed")

    monkeypatch.setattr("app.services.calculation_needs._read_tree", boom)
    assert formula_needs("data.walk_boom_unique") == FormulaNeeds(
        all_relation_types=True,
        data=True,
        children=True,
        parent=True,
        hierarchy_level=True,
        ppm=True,
    )


@pytest.mark.parametrize("formula", ["", "   \n", "# only a note\n\n# another"])
def test_validate_syntax_refuses_a_formula_with_no_line(formula):
    assert validate_syntax(formula) == "Formula is empty"


def test_validate_syntax_refuses_a_line_that_is_only_a_comment_after_an_assignment():
    assert validate_syntax("y = 1\nx = # note") == (
        "Formula has a syntax error on line 2: the expression is empty"
    )


@pytest.mark.parametrize(
    "formula,message",
    [
        ("len(relations)", RELATIONS_WITHOUT_TYPE),
        ('relations.get("relA")', RELATIONS_WITHOUT_TYPE),
        ("data.name.lower()", METHOD_CALL),
        ('str.upper("a")', METHOD_CALL),
        ("[e.name for e in relations.relA]", COMPREHENSION),
        ("SUM(e.attributes.c for e in relations.relA)", COMPREHENSION),
        ("{k: 1 for k in data.tags}", COMPREHENSION),
        ("{k for k in data.tags}", COMPREHENSION),
    ],
)
def test_forbidden_forms(formula, message):
    assert message in forbidden_forms(formula)


@pytest.mark.parametrize(
    "formula",
    [
        'IF(COUNT(relations.relA) > 0, "yes", "no")',
        'relations["relA"][0].name',
        "PLUCK(FILTER(relations.relA, 'type', 'x'), 'attributes.cost')",
        "round(data.cost / 3, 2) if data.cost else None",
        "x = data.a\nmax(x, 1)",
        '"%5d" % data.n',
    ],
)
def test_allowed_forms(formula):
    assert forbidden_forms(formula) == ()


def test_each_message_once_and_in_order():
    assert forbidden_forms("len(relations) + len(relations)\n[x.a() for x in data.l]") == (
        RELATIONS_WITHOUT_TYPE,
        METHOD_CALL,
        COMPREHENSION,
    )


@pytest.mark.parametrize(
    "formula",
    [
        'max([1], key="".ljust)',
        'k = "".ljust\nmax([1], key=k)',
        "max([1], key=len)",
        "PLUCK(data.l, key=data.k)",
        "max([1], key=1)",
        'max([1], key=f"a")',
    ],
)
def test_the_key_argument_is_forbidden(formula):
    assert forbidden_forms(formula) == (KEY_ARGUMENT,)
    assert formula_error(formula) == KEY_ARGUMENT


@pytest.mark.parametrize(
    "formula",
    [
        "max([1, 2])",
        'data["key"]',
        "data.key",
        'PLUCK(relations.relA, key="name")',
        'FILTER(data.l, key="a", value=1)',
        'max([1], key="x")',
    ],
)
def test_a_name_key_that_is_not_an_argument_is_allowed(formula):
    assert forbidden_forms(formula) == ()


def test_method_call_is_reported_before_the_key_argument():
    assert forbidden_forms("max([1], key=len)\ndata.a.b()") == (
        METHOD_CALL,
        KEY_ARGUMENT,
    )


@pytest.mark.parametrize(
    "formula",
    [
        "import os",
        "x += 1",
        "if data.x: 1",
        "for i in data.x: i",
        "def f(): 1",
        "pass",
        "data.a; data.b",
        "x = 1; x",
        "x = y = 1",
        "x: int = 1",
        "a, b = 1, 2",
        "data.x = 1",
    ],
)
def test_a_line_that_is_not_one_expression_is_a_forbidden_statement(formula):
    assert forbidden_forms(formula) == (STATEMENT,)
    assert formula_error(formula) == STATEMENT


@pytest.mark.parametrize("formula", ["data.a + 1", "x = data.a\nx + 1", "x = data.a  # note"])
def test_one_expression_or_a_name_assignment_is_not_a_statement(formula):
    assert forbidden_forms(formula) == ()


def test_a_line_with_an_empty_body_is_the_syntax_check_business():
    assert forbidden_forms("x = # note") == ()
    assert formula_error("x = # note") == validate_syntax("x = # note")
    assert formula_error("x = # note") is not None


def test_a_method_call_is_reported_before_a_statement():
    assert forbidden_forms("data.a.b(); 1") == (METHOD_CALL, STATEMENT)


def test_the_built_in_formula_is_allowed():
    from app.services.default_calculations import APPLICATION_OWNER_FORMULA

    assert forbidden_forms(APPLICATION_OWNER_FORMULA) == ()


def test_formula_error_is_the_syntax_message_first_then_the_forbidden_form():
    assert formula_error("data.x * 2") is None
    assert formula_error("data.name.lower()") == METHOD_CALL
    assert formula_error("len(relations)\n[x for x in data.l]") == RELATIONS_WITHOUT_TYPE
    assert formula_error("data.x +").startswith("Formula has a syntax error on line 1")
    assert formula_error("data.name.lower()\ndata.x +").startswith(
        "Formula has a syntax error on line 2"
    )
    assert formula_error("") == "Formula is empty"


def test_forbidden_forms_adds_nothing_for_a_line_the_parser_cannot_read():
    assert forbidden_forms("-" * 100000 + "1") == ()
    assert forbidden_forms("data.x +") == ()


def test_forbidden_forms_adds_nothing_when_the_walk_fails(monkeypatch):
    def boom(*_args):
        raise RuntimeError("walk failed")

    monkeypatch.setattr("app.services.calculation_needs._forbidden_in_tree", boom)
    forbidden_forms.cache_clear()
    try:
        assert forbidden_forms("len(relations)") == ()
    finally:
        forbidden_forms.cache_clear()
