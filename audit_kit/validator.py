"""Structural preflight, never executes submitted source."""
import ast


def check_non_trivial_script(source):
    if not isinstance(source, str):
        return False
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return False
    # Mirror tools/ci.py:hollow; syntax errors fail locally rather than at rerun.
    return any((isinstance(n, ast.Name) and n.id != "print") or
               isinstance(n, (ast.Attribute, ast.BinOp, ast.Import, ast.ImportFrom))
               for n in ast.walk(tree))
