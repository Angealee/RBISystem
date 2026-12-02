"""Architecture rules, checked by reading the source code.

Detailed:
    1. Application SQL lives only in app/repositories (core/database.py sets
       the audit session variables).
    2. Every statement a repository runs is built only from string literals
       and constants, so user input can never become part of the SQL
       (injection protection). The one builder, _ordered_query, takes a sort
       key that is looked up in a constant whitelist.
    3. Views know nothing about services, repositories or the database.
"""

import ast
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "app"
SQL_START = re.compile(
    r"^\s*(SELECT\s|INSERT\s+INTO\s|UPDATE\s+\w+\s+SET\s|DELETE\s+FROM\s|CALL\s+sp_)"
)
DATABASE_METHODS = {"query_one", "query_all", "execute", "execute_outside_transaction"}
MODEL_METHODS = {"_one", "_many"}


def _files(folder: str = ""):
    return sorted((APP / folder).rglob("*.py"))


def _tree(path: Path):
    return ast.parse(path.read_text(encoding="utf-8"))


def test_sql_only_in_repositories():
    offenders = []
    for path in _files():
        if "repositories" in path.parts or path == APP / "core" / "database.py":
            continue
        offenders += [
            f"{path.name}:{node.lineno}" for node in ast.walk(_tree(path))
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
            and SQL_START.match(node.value)
        ]
    assert offenders == []


def _constants() -> dict[str, list[ast.expr]]:
    """Every UPPER_CASE assignment in the repositories, by name."""
    found: dict[str, list[ast.expr]] = {}
    for path in _files("repositories"):
        for node in ast.walk(_tree(path)):
            if (isinstance(node, ast.Assign) and len(node.targets) == 1
                    and isinstance(node.targets[0], ast.Name)
                    and node.targets[0].id.isupper()):
                found.setdefault(node.targets[0].id, []).append(node.value)
    return found


def _constant_name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name) and node.id.isupper():
        return node.id
    if (isinstance(node, ast.Attribute) and node.attr.isupper()
            and isinstance(node.value, ast.Name) and node.value.id == "self"):
        return node.attr
    return None


def _is_fixed_text(node: ast.expr, constants) -> bool:
    """A string literal, literals and constants joined with +, or a lookup in a constant table."""
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str)
    if isinstance(node, ast.Subscript):
        # TABLE_SQL[name]: every value of the constant dictionary must itself be fixed text.
        definitions = constants.get(_constant_name(node.value) or "", [])
        return bool(definitions) and all(
            isinstance(d, ast.Dict) and all(_is_fixed_text(v, constants) for v in d.values)
            for d in definitions)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _is_fixed_text(node.left, constants) and _is_fixed_text(node.right, constants)
    definitions = constants.get(_constant_name(node) or "", [])
    return bool(definitions) and all(_is_fixed_text(d, constants) for d in definitions)


def _is_sort_whitelist(node: ast.expr, constants) -> bool:
    definitions = constants.get(_constant_name(node) or "", [])
    return bool(definitions) and all(
        isinstance(d, ast.Dict) and all(
            isinstance(value, ast.Tuple)
            and all(_is_fixed_text(item, constants) for item in value.elts)
            for value in d.values)
        for d in definitions
    )


def _is_safe_statement(node: ast.expr, constants) -> bool:
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "_ordered_query"):
        return (_is_fixed_text(node.args[0], constants)
                and _is_sort_whitelist(node.args[1], constants))
    return _is_fixed_text(node, constants)


def test_repository_statements_are_fixed_text():
    constants = _constants()
    checked, offenders = 0, []
    for path in _files("repositories"):
        if path.name == "base_repository.py":  # only passes the text through
            continue
        for node in ast.walk(_tree(path)):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
                continue
            if node.func.attr in DATABASE_METHODS:
                statement = node.args[0]
            elif node.func.attr in MODEL_METHODS:
                statement = node.args[1]
            else:
                continue
            checked += 1
            if not _is_safe_statement(statement, constants):
                offenders.append(f"{path.name}:{node.lineno}")
    assert checked >= 50
    assert offenders == []


def test_the_statement_check_would_catch_built_sql():
    constants = _constants()
    for source in (
        'f"SELECT * FROM users WHERE name = {name}"',
        '"SELECT * FROM users WHERE name = " + name',
        '"SELECT {}".format(name)',
        'self._ordered_query(SEARCH_SQL, columns, sort, False)',
        'LOOKUP[name]',
        'OTHER_SQL[name]',
    ):
        node = ast.parse(source, mode="eval").body
        assert not _is_safe_statement(node, constants), source


def _imports(path: Path):
    for node in ast.walk(_tree(path)):
        if isinstance(node, ast.ImportFrom) and node.module:
            yield node.module
        elif isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)


def _forbidden(folder: str, prefixes: tuple[str, ...]):
    return [
        f"{path.name} imports {module}"
        for path in _files(folder) for module in _imports(path)
        if module.startswith(prefixes)
    ]


def test_views_do_not_reach_the_data_layer():
    assert _forbidden(
        "views", ("app.services", "app.repositories", "app.core.database", "pymysql")
    ) == []


def test_controllers_do_not_run_sql():
    assert _forbidden("controllers", ("app.repositories", "pymysql")) == []


def test_no_signal_is_connected_to_a_lambda():
    """A lambda that holds its own window crashed Qt (access violation) on destruction.

    Connect signals to methods instead; PySide does not keep those objects alive.
    """
    offenders = [
        f"{path.name}:{node.lineno}"
        for path in _files() for node in ast.walk(_tree(path))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and node.func.attr == "connect"
        and any(isinstance(argument, ast.Lambda) for argument in node.args)
    ]
    assert offenders == []
