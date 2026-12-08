"""Syntax-aware parsing. Python uses the stdlib `ast`; JS/TS uses a lightweight regex+brace scanner
(tree-sitter is the planned upgrade, see DECISIONS.md)."""
from __future__ import annotations
import ast
import re
from dataclasses import dataclass, field, asdict


@dataclass
class Symbol:
    kind: str            # function | method | class
    name: str
    file: str
    start_line: int
    end_line: int
    signature: str = ""
    docstring: str = ""
    parent: str = ""     # owning class for methods

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ParsedFile:
    path: str
    language: str
    symbols: list[Symbol] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    line_count: int = 0
    parse_error: str = ""


def parse_python(path: str, source: str) -> ParsedFile:
    pf = ParsedFile(path, "python", line_count=len(source.splitlines()))
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        pf.parse_error = f"{e.msg} (line {e.lineno})"
        return pf
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            pf.imports += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            pf.imports.append(node.module or "." )

    def visit(body, parent=""):
        for n in body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                sig = f"{'async ' if isinstance(n, ast.AsyncFunctionDef) else ''}def {n.name}({ast.unparse(n.args)})"
                if n.returns:
                    sig += f" -> {ast.unparse(n.returns)}"
                pf.symbols.append(Symbol("method" if parent else "function", n.name, path, n.lineno,
                                         n.end_lineno or n.lineno, sig, ast.get_docstring(n) or "", parent))
            elif isinstance(n, ast.ClassDef):
                pf.symbols.append(Symbol("class", n.name, path, n.lineno, n.end_lineno or n.lineno,
                                         f"class {n.name}", ast.get_docstring(n) or ""))
                visit(n.body, n.name)

    visit(tree.body)
    return pf


_JS_FUNC = re.compile(
    r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)\s*\(([^)]*)\)"
    r"|^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\(([^)]*)\)\s*=>")
_JS_CLASS = re.compile(r"^\s*(?:export\s+)?(?:default\s+)?class\s+([A-Za-z_$][\w$]*)")
_JS_IMPORT = re.compile(r"""(?:import\s.*?from\s*|require\()\s*['"]([^'"]+)['"]""")


def _block_end(lines: list[str], start: int) -> int:
    """Find the line where the brace block opened at/after `start` closes (0-based idx)."""
    depth, opened = 0, False
    for i in range(start, len(lines)):
        for ch in lines[i]:
            if ch == "{":
                depth += 1
                opened = True
            elif ch == "}":
                depth -= 1
        if opened and depth <= 0:
            return i
    return min(start, len(lines) - 1)


def parse_javascript(path: str, source: str) -> ParsedFile:
    lines = source.splitlines()
    pf = ParsedFile(path, "javascript", line_count=len(lines))
    pf.imports = _JS_IMPORT.findall(source)
    for i, line in enumerate(lines):
        m = _JS_CLASS.match(line)
        if m:
            pf.symbols.append(Symbol("class", m.group(1), path, i + 1, _block_end(lines, i) + 1,
                                     f"class {m.group(1)}"))
            continue
        m = _JS_FUNC.match(line)
        if m:
            name = m.group(1) or m.group(3)
            args = m.group(2) if m.group(1) else m.group(4)
            pf.symbols.append(Symbol("function", name, path, i + 1, _block_end(lines, i) + 1,
                                     f"function {name}({args.strip()})"))
    return pf


def parse_file(path: str, source: str) -> ParsedFile:
    if path.endswith(".py"):
        return parse_python(path, source)
    if path.endswith((".js", ".jsx", ".ts", ".tsx")):
        return parse_javascript(path, source)
    return ParsedFile(path, "text", line_count=len(source.splitlines()))
