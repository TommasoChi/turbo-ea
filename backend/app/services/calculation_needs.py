"""Which context roots a calculation formula reads.

Parsed the way the evaluator runs it (``split_formula_lines``, then statement-mode
``ast.parse`` as simpleeval does) so the loader fetches only what a formula reads.
Over-reporting is safe (an extra read); under-reporting is not.
"""

import ast
from collections.abc import Iterable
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


@lru_cache(maxsize=256)
def formula_needs(formula: str) -> FormulaNeeds:
    types: set[str] = set()
    names: set[str] = set()
    all_types = False
    for _target, expression in split_formula_lines(formula):
        try:
            tree = ast.parse(expression.strip())
            nodes = list(ast.walk(tree))
        except Exception:  # noqa: S112 - an unreadable line reads nothing, never fails a save
            continue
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
        for node in nodes:
            if isinstance(node, ast.Name):
                if node.id in _RELATION_ROOTS:
                    all_types = all_types or id(node) not in typed
                else:
                    names.add(node.id)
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
    for number, (_target, expression) in enumerate(split_formula_lines(formula), start=1):
        try:
            ast.parse(expression.strip())
        except RecursionError:
            reason = "the expression is nested too deeply"
        except SyntaxError as exc:
            reason = exc.msg
        except ValueError as exc:
            reason = str(exc)
        else:
            continue
        return f"Formula has a syntax error on line {number}: {reason}"
    return None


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
