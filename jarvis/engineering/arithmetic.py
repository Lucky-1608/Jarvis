"""Conservative single-operator repair for integer examples. Never execute supplied Python."""

from __future__ import annotations

import ast
import operator
import re
from collections.abc import Callable

_OPERATIONS: dict[type[ast.operator], tuple[str, Callable[[int, int], int]]] = {
    ast.Add: ("+", operator.add),
    ast.Sub: ("-", operator.sub),
    ast.Mult: ("*", operator.mul),
}
Example = tuple[int, int, int]


def _parse(source: str) -> ast.Module:
    if not 0 < len(source) <= 8192:
        raise ValueError("Expected 1 to 8192 characters of Python")
    try:
        return ast.parse(source)
    except (SyntaxError, RecursionError, OverflowError) as exc:
        raise ValueError("Invalid or excessively nested Python") from exc


def _integer(node: ast.expr) -> int:
    sign = 1
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        sign = -1
        node = node.operand
    if isinstance(node, ast.Constant) and type(node.value) is int and abs(node.value) < 2**32:
        return sign * node.value
    raise ValueError("Only bounded integer literal examples are accepted")


def examples(tests: str) -> tuple[str, list[Example]]:
    """Read literal equality assertions without importing the module or its tests."""
    statements: list[ast.stmt] = []
    for node in _parse(tests).body:
        if (
            isinstance(node, ast.ImportFrom)
            and not node.level
            and not any(alias.asname for alias in node.names)
        ):
            continue
        if (
            isinstance(node, ast.FunctionDef)
            and node.name.startswith("test_")
            and not (
                node.decorator_list
                or node.args.args
                or node.args.posonlyargs
                or node.args.kwonlyargs
            )
        ):
            statements.extend(node.body)
        else:
            statements.append(node)
    cases = []
    name = ""
    for stmt in statements:
        if not isinstance(stmt, ast.Assert) or not isinstance(stmt.test, ast.Compare):
            raise ValueError("Expected literal Python assertions")
        test = stmt.test
        call = test.left
        if not (
            len(test.ops) == 1
            and isinstance(test.ops[0], ast.Eq)
            and isinstance(call, ast.Call)
            and isinstance(call.func, ast.Name)
            and len(call.args) == 2
            and not call.keywords
            and call.func.id == (name or call.func.id)
        ):
            raise ValueError("Use one function and assert f(x, y) == expected")
        name = call.func.id
        cases.append(
            (_integer(call.args[0]), _integer(call.args[1]), _integer(test.comparators[0]))
        )
    if len({(a, b) for a, b, _ in cases}) < 2 or len(cases) > 64:
        raise ValueError("Supply 2 to 64 cases with distinct inputs")
    return name, cases


def _expression(source: str, function: str) -> ast.BinOp:
    body = _parse(source).body
    if not (len(body) == 1 and isinstance(body[0], ast.FunctionDef)):
        raise ValueError("Expected exactly one Python function")
    fn = body[0]
    if ast.get_docstring(fn) is not None:
        fn.body = fn.body[1:]
    args = fn.args
    if (
        fn.name != function
        or fn.decorator_list
        or len(args.args) != 2
        or args.defaults
        or args.kwonlyargs
        or args.vararg
        or args.kwarg
        or args.posonlyargs
        or any(arg.annotation for arg in args.args)
        or fn.returns
        or getattr(fn, "type_params", None)
        or len(fn.body) != 1
        or not isinstance(fn.body[0], ast.Return)
    ):
        raise ValueError("Expected an undecorated two-argument function with a single return")
    expr = fn.body[0].value
    if not (
        isinstance(expr, ast.BinOp)
        and type(expr.op) in _OPERATIONS
        and isinstance(expr.left, ast.Name)
        and isinstance(expr.right, ast.Name)
        and expr.left.id != expr.right.id
        and [expr.left.id, expr.right.id] == [arg.arg for arg in args.args]
        and expr.left.lineno == expr.right.lineno
    ):
        raise ValueError("Expected both arguments in order with one +, - or * operator")
    return expr


def propose(source: str, tests: str) -> tuple[str, int]:
    function, cases = examples(tests)
    expr = _expression(source, function)
    matches = [
        op
        for op, (_, evaluate) in _OPERATIONS.items()
        if all(evaluate(a, b) == expected for a, b, expected in cases)
    ]
    if len(matches) != 1 or type(expr.op) in matches:
        raise ValueError("No unique failing operator with a supported repair")
    # AST offsets use UTF-8 bytes. Keep comments, indentation and other text intact.
    lines = source.splitlines(keepends=True)
    index = expr.left.lineno - 1
    raw = lines[index].encode()
    start = expr.left.end_col_offset
    end = expr.right.col_offset
    symbol = _OPERATIONS[type(expr.op)][0].encode()
    if start is None or raw[start:end].strip() != symbol:
        raise ValueError("Cannot isolate the operator safely")
    lines[index] = (
        raw[:start]
        + raw[start:end].replace(symbol, _OPERATIONS[matches[0]][0].encode(), 1)
        + raw[end:]
    ).decode()
    candidate = "".join(lines)
    if type(_expression(candidate, function).op) is not matches[0]:
        raise ValueError("Candidate failed structural verification")
    return candidate, len(cases)


def verify_answer(answer: str, tests: str) -> None:
    """A natural-language reviewer cannot override contradictory examples."""
    name, cases = examples(tests)
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", answer, re.DOTALL)
    if len(blocks) > 1:
        raise ValueError("Expected a single candidate")
    expr = _expression((blocks or [answer])[0].strip(), name)
    operation = _OPERATIONS[type(expr.op)][1]
    if not all(operation(x, y) == expected for x, y, expected in cases):
        raise ValueError("The candidate contradicts the examples")
