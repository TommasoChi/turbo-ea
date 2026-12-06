"""Which context roots a calculation formula reads.

Parsed the way the evaluator runs it (``split_formula_lines``, then statement-mode
``ast.parse`` as simpleeval does) so the loader fetches only what a formula reads.
Over-reporting is safe (an extra read); under-reporting is not.
"""

import ast
from collections.abc import Iterable
from contextlib import suppress
from dataclasses import dataclass
from functools import lru_cache

from app.services.calculation_lint import split_formula_lines

_RELATION_ROOTS = frozenset({"relations", "relation_count"})


@dataclass(frozen=True)
class FormulaNeeds:
    relation_types: frozenset[str] = frozenset()
    all_relation_types: bool = False
    data: bool = False
    children: bool = False
    parent: bool = False
    hierarchy_level: bool = False
    ppm: bool = False

    @property
    def reads_nothing(self) -> bool:
        return not (
            self.relation_types
            or self.all_relation_types
            or self.data
            or self.children
            or self.parent
            or self.hierarchy_level
            or self.ppm
        )


def _is_relation_root(node: ast.AST) -> bool:
    return isinstance(node, ast.Name) and node.id in _RELATION_ROOTS


def _read_tree(tree: ast.AST, types: set[str], names: set[str]) -> bool:
    """Add what one parsed line reads; True when it reads relations without naming a type."""
    nodes = list(ast.walk(tree))
    typed: set[int] = set()
    for node in nodes:
        if (
            isinstance(node, ast.Attribute)
            and _is_relation_root(node.value)
            and not hasattr(dict, node.attr)
        ):
            types.add(node.attr)
            typed.add(id(node.value))
        elif (
            isinstance(node, ast.Subscript)
            and _is_relation_root(node.value)
            and isinstance(node.slice, ast.Constant)
            and isinstance(node.slice.value, str)
        ):
            types.add(node.slice.value)
            typed.add(id(node.value))
    untyped = False
    for node in nodes:
        if isinstance(node, ast.Name):
            if node.id in _RELATION_ROOTS:
                untyped = untyped or id(node) not in typed
            else:
                names.add(node.id)
    return untyped


_READS_EVERYTHING = FormulaNeeds(
    all_relation_types=True,
    data=True,
    children=True,
    parent=True,
    hierarchy_level=True,
    ppm=True,
)


@lru_cache(maxsize=256)
def formula_needs(formula: str) -> FormulaNeeds:
    types: set[str] = set()
    names: set[str] = set()
    all_types = False
    for _target, expression in split_formula_lines(formula):
        try:
            tree = ast.parse(expression.strip())
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            continue
        try:
            all_types = _read_tree(tree, types, names) or all_types
        except Exception:
            return _READS_EVERYTHING
    return FormulaNeeds(
        relation_types=frozenset(types),
        all_relation_types=all_types,
        data="data" in names,
        children=bool(names & {"children", "children_count"}),
        parent="parent" in names,
        hierarchy_level="hierarchy_level" in names,
        ppm="ppm" in names,
    )


def validate_syntax(formula: str) -> str | None:
    """The message for the first line that does not parse, or ``None``.

    Syntax only: unlike ``validate_formula`` it never evaluates, so a formula that is
    right on a real card (``relations.x[0].name``) is not refused for dummy data.
    """
    lines = split_formula_lines(formula)
    if not lines:
        return "Formula is empty"
    for number, (_target, expression) in enumerate(lines, start=1):
        try:
            body = ast.parse(expression.strip()).body
        except (RecursionError, MemoryError):
            reason = "the expression is nested too deeply"
        except SyntaxError as exc:
            reason = exc.msg
        except ValueError as exc:
            reason = str(exc)
        else:
            if body:
                continue
            reason = "the expression is empty"
        return f"Formula has a syntax error on line {number}: {reason}"
    return None


RELATIONS_WITHOUT_TYPE = (
    "Name the relation type: write relations.<type> or relation_count.<type>, for example "
    "relations.relAppToITC. 'relations' without a relation type is not allowed."
)
METHOD_CALL = (
    "Only formula functions can be called, by name, for example LOWER(data.name). "
    "Method calls such as data.name.lower() are not allowed."
)
COMPREHENSION = (
    "Comprehensions and generator expressions are not allowed. "
    "Use PLUCK, FILTER, SUM and the other list functions."
)
KEY_ARGUMENT = (
    'A key argument must be text in quotes, for example PLUCK(list, key="name"). '
    "A function or a variable as key is not allowed."
)
STATEMENT = (
    "Each line must be one expression, or a name = expression assignment. "
    "Statements such as import, if, for and += are not allowed."
)
_FORBIDDEN_ORDER = (RELATIONS_WITHOUT_TYPE, METHOD_CALL, COMPREHENSION, KEY_ARGUMENT, STATEMENT)
_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def _forbidden_in_tree(tree: ast.Module) -> set[str]:
    found: set[str] = set()
    # The splitter already took a `name = expr` line apart; simpleeval would only warn about
    # and ignore any other assignment, and run just the first of several statements.
    # An empty body (`x = # note`) is `validate_syntax`'s business.
    if len(tree.body) > 1 or (len(tree.body) == 1 and not isinstance(tree.body[0], ast.Expr)):
        found.add(STATEMENT)
    if _read_tree(tree, set(), set()):
        found.add(RELATIONS_WITHOUT_TYPE)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and not isinstance(node.func, ast.Name):
            found.add(METHOD_CALL)
        elif isinstance(node, _COMPREHENSIONS):
            found.add(COMPREHENSION)
        elif (
            isinstance(node, ast.keyword)
            and node.arg == "key"
            and not (isinstance(node.value, ast.Constant) and isinstance(node.value.value, str))
        ):
            found.add(KEY_ARGUMENT)
    return found


def _forbidden_forms(formula: str) -> tuple[str, ...]:
    """The refusal messages for the forbidden forms a formula uses, each once, in fixed order.

    A line that does not parse adds nothing (``validate_syntax`` reports it) and neither does
    a walk that fails (the evaluator decides).
    """
    found: set[str] = set()
    for _target, expression in split_formula_lines(formula):
        with suppress(Exception):
            found |= _forbidden_in_tree(ast.parse(expression.strip()))
    return tuple(m for m in _FORBIDDEN_ORDER if m in found)


# Wrapped, not decorated: the mutation gate skips a decorated function's body.
forbidden_forms = lru_cache(maxsize=256)(_forbidden_forms)


def formula_error(formula: str) -> str | None:
    """The one message every refusal point uses: the syntax error first, then a forbidden form."""
    return validate_syntax(formula) or next(iter(forbidden_forms(formula)), None)


def combined_needs(formulas: Iterable[str]) -> FormulaNeeds:
    needs = [formula_needs(f) for f in formulas]
    return FormulaNeeds(
        relation_types=frozenset().union(*(n.relation_types for n in needs)),
        all_relation_types=any(n.all_relation_types for n in needs),
        data=any(n.data for n in needs),
        children=any(n.children for n in needs),
        parent=any(n.parent for n in needs),
        hierarchy_level=any(n.hierarchy_level for n in needs),
        ppm=any(n.ppm for n in needs),
    )
