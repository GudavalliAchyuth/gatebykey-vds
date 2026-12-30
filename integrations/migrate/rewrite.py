"""Deterministic, fail-closed source adapter. No project imports, environment scanning or execution."""

import ast
import re


def check(ok):
    if not ok:
        raise ValueError("Unsupported source pattern")


def _reference(expr):
    if isinstance(expr, ast.Attribute):
        return isinstance(expr.value, ast.Name) and expr.value.id in {"settings", "config"}
    if isinstance(expr, ast.Subscript):
        return (
            ast.unparse(expr.value) == "os.environ"
            and isinstance(expr.slice, ast.Constant)
            and isinstance(expr.slice.value, str)
        )
    return (
        isinstance(expr, ast.Call)
        and ast.unparse(expr.func) in {"os.getenv", "os.environ.get"}
        and len(expr.args) == 1
        and not expr.keywords
        and isinstance(expr.args[0], ast.Constant)
        and isinstance(expr.args[0].value, str)
    )


def _reference_name(expr):
    if isinstance(expr, ast.Attribute):
        return expr.attr.upper()
    if isinstance(expr, ast.Subscript):
        return expr.slice.value
    return expr.args[0].value


def candidate(raw, key_name):
    """Treat other uses of the named field as blockers during whole-component discovery."""
    for n in ast.walk(ast.parse(raw.decode("utf-8"))):
        if isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "openai":
            return True
        if isinstance(n, ast.Import) and any(a.name.split(".")[0] == "openai" for a in n.names):
            return True
        if _mentions_key(n, key_name):
            return True
    return False


def _mentions_key(n, key_name):
    return (
        isinstance(n, ast.Name)
        and n.id.upper() == key_name
        or isinstance(n, ast.Attribute)
        and n.attr.upper() == key_name
        or isinstance(n, ast.Constant)
        and isinstance(n.value, str)
        and n.value.upper() == key_name
    )


def adapt(raw, key_name, policy=None):
    # Work in UTF-8 bytes because Python AST offsets are byte offsets.
    check(re.fullmatch(r"[A-Z][A-Z0-9_]{1,79}", key_name))
    check(len(raw) <= 1_000_000 and not raw.startswith(b"\xef\xbb\xbf"))
    tree = ast.parse(raw.decode("utf-8"))
    offsets = [0]
    for line in raw.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    edits = []

    def replace(node, value):
        edits.append(
            (
                offsets[node.lineno - 1] + node.col_offset,
                offsets[node.end_lineno - 1] + node.end_col_offset,
                value.encode("ascii"),
            )
        )

    nodes = list(ast.walk(tree))
    imports = [n for n in nodes if isinstance(n, ast.ImportFrom) and n.module == "openai"]
    check(len(imports) == 1 and len(imports[0].names) == 1 and imports[0].level == 0)
    alias = imports[0].names[0]
    check(alias.name in ("OpenAI", "AsyncOpenAI") and alias.asname is None)
    replace(imports[0], "from gatebykey_runtime import " + alias.name)
    constructors = [
        n
        for n in nodes
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == alias.name
    ]
    check(len(constructors) == 1)
    init = constructors[0]
    options = {k.arg: k.value for k in init.keywords}
    check(not init.args and len(options) == len(init.keywords) and set(options) <= {"api_key", "base_url"})
    if "api_key" in options:
        check(_reference(options["api_key"]) and _reference_name(options["api_key"]) == key_name)
    else:
        check(key_name == "OPENAI_API_KEY")
    if "base_url" in options:
        # Only a configuration reference is replaceable. The provider origin is pinned independently.
        url = options["base_url"]
        if isinstance(url, ast.Call) and isinstance(url.func, ast.Attribute) and url.func.attr == "rstrip":
            check(len(url.args) == 1 and ast.literal_eval(url.args[0]) == "/" and not url.keywords)
            url = url.func.value
        check(_reference(url))
    replace(init, alias.name + "()")
    owners = [
        n
        for n in nodes
        if isinstance(n, ast.Assign)
        and (n.value is init or (isinstance(n.value, ast.IfExp) and n.value.orelse is init))
    ]
    check(len(owners) == 1 and len(owners[0].targets) == 1 and isinstance(owners[0].targets[0], ast.Name))
    var = owners[0].targets[0].id
    if isinstance(owners[0].value, ast.IfExp):
        check(
            ast.unparse(owners[0].value.test) == "_DEMO_KEY"
            and isinstance(owners[0].value.body, ast.Constant)
            and owners[0].value.body.value is None
        )
        guards = [
            n
            for n in nodes
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and ast.unparse(n.targets[0]) == "_DEMO_KEY"
        ]
        check(len(guards) == 1)
        guard = guards[0].value
        check(
            isinstance(guard, ast.Compare)
            and len(guard.ops) == 1
            and isinstance(guard.ops[0], ast.In)
            and "api_key" in options
            and ast.dump(guard.left) == ast.dump(options["api_key"])
            and isinstance(guard.comparators[0], (ast.Tuple, ast.List))
            and all(isinstance(item, ast.Constant) for item in guard.comparators[0].elts)
        )
        replace(guard, "False")
    calls = [
        n
        for n in nodes
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and ast.unparse(n.func) == var + ".chat.completions.create"
    ]
    uses = [n for n in nodes if isinstance(n, ast.Name) and n.id == var and isinstance(n.ctx, ast.Load)]
    empty_checks = [
        n
        for n in nodes
        if isinstance(n, ast.Compare)
        and isinstance(n.left, ast.Name)
        and n.left.id == var
        and len(n.ops) == 1
        and isinstance(n.ops[0], ast.Is)
        and isinstance(n.comparators[0], ast.Constant)
        and n.comparators[0].value is None
    ]
    check(calls and len(uses) == len(calls) + len(empty_checks))
    for call in calls:
        check(
            not call.args
            and len(call.keywords) in (2, 3)
            and {k.arg for k in call.keywords} in ({"model", "messages"}, {"model", "messages", "max_tokens"})
        )
        values = {k.arg: k.value for k in call.keywords}
        if policy:
            if isinstance(values["model"], ast.Constant):
                check(values["model"].value == policy["model"])
            if isinstance(values.get("max_tokens"), ast.Constant):
                cap = values["max_tokens"].value
                check(type(cap) is int and 0 < cap <= policy["max_tokens"])
    data = raw
    for start, end, value in sorted(edits, reverse=True):
        data = data[:start] + value + data[end:]
    changed = ast.parse(data.decode("utf-8"))
    for n in ast.walk(changed):
        check(not _mentions_key(n, key_name))
        if isinstance(n, ast.ImportFrom):
            check((n.module or "").split(".")[0] != "openai")
        if isinstance(n, ast.Import):
            check(all(item.name.split(".")[0] != "openai" for item in n.names))
    compile(changed, "<migrated>", "exec")
    return data, len(calls)
