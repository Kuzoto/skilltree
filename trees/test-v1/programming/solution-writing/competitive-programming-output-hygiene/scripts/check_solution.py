#!/usr/bin/env python3
"""check_solution.py - Verify a competitive-programming solution is self-contained and runnable.

A test harness for LeetCode/LiveCodeBench-style problems extracts the final code
string and execs it directly. This script catches the common failure modes that
break a logically-correct solution at import time:

  * markdown code fences wrapping the solution,
  * syntax errors,
  * names used but never imported or defined (e.g. `List` in a signature with
    no `from typing import List`),
  * a load-time NameError/ImportError via an exec simulation equivalent to
    `python -c "import solution"`.

Two modes:

  File mode — validate a .py file (or stdin):
      python check_solution.py path/to/solution.py
      python check_solution.py -

  Envelope mode — validate the full agent response text. Detects ```json fence
  wrapping around the JSON object, extracts the `final_answer` string value via
  json.loads (reporting the exact parse error on failure, including unescaped
  quotes), and runs ALL checks (fences, syntax, name resolution, standalone
  exec) on that extracted string — closing the false-PASS gap where a clean
  file was separately re-fenced when copied into the `final_answer` JSON field.
      python check_solution.py --envelope path/to/response.txt
      python check_solution.py --envelope -

Exit code 0 if all checks pass, 1 otherwise.
"""

import ast
import builtins
import json
import sys


BUILTIN_NAMES = set(dir(builtins)) | {"__name__", "__file__", "__package__"}


def read_source(src):
    """Read text from a path or '-' (stdin)."""
    if src == "-":
        return sys.stdin.read()
    with open(src, "r", encoding="utf-8") as f:
        return f.read()


def check_fences(code):
    """Detect a markdown code fence wrapping the whole solution."""
    lines = code.splitlines()
    nonempty = [i for i, line in enumerate(lines) if line.strip()]
    if not nonempty:
        return []
    first = lines[nonempty[0]].strip()
    last = lines[nonempty[-1]].strip()
    if first.startswith("```") and last.startswith("```"):
        return [
            "Code is wrapped in markdown code fences "
            f"(starts with {first!r}, ends with {last!r}). "
            "Emit raw Python source only — harnesses exec the string directly."
        ]
    return []


def check_syntax(code):
    """Parse the code; return (issues, tree)."""
    try:
        tree = ast.parse(code)
        return [], tree
    except SyntaxError as e:
        msg = f"SyntaxError: {e.msg} (line {e.lineno})"
        if e.text:
            msg += f": {e.text.strip()}"
        return [msg], None


def defined_module_names(tree):
    """Names imported or bound at module level."""
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                bound = alias.asname or alias.name.split(".")[0]
                names.add(bound)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    names.add(target.id)
    return names


def assigned_and_param_names(tree):
    """All names bound anywhere (locals, params, loop/comprehension targets, walrus)."""
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
    return names


def has_future_annotations(tree):
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            for alias in node.names:
                if alias.name == "annotations":
                    return True
    return False


def check_name_resolution(tree):
    """Flag names referenced but not imported, defined, bound, or builtin."""
    defined = defined_module_names(tree)
    bound = assigned_and_param_names(tree)
    future = has_future_annotations(tree)

    loaded = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            loaded.add(node.id)

    missing = sorted(loaded - defined - bound - BUILTIN_NAMES)
    issues = []
    for name in missing:
        hint = "from typing import " + name
        if name in {
            "math",
            "heapq",
            "bisect",
            "collections",
            "itertools",
            "functools",
            "string",
            "re",
            "sys",
            "os",
            "random",
        }:
            hint = "import " + name
        guard = ""
        if future:
            guard = (
                " `from __future__ import annotations` protects annotation-only "
                "uses, but a name used in a body still crashes when called."
            )
        issues.append(
            f"Name '{name}' is used but not imported or defined. Add it "
            f"(e.g., `{hint}`).{guard}"
        )
    return issues


def check_standalone_exec(code):
    """Simulate `python -c 'import solution'` by exec'ing in a fresh namespace."""
    namespace = {"__name__": "solution", "__file__": None}
    try:
        exec(compile(code, "<solution>", "exec"), namespace)
        return []
    except NameError as e:
        return [
            f"Standalone exec NameError: {e}. A referenced name is not defined or imported."
        ]
    except ImportError as e:
        return [f"Standalone exec ImportError: {e}."]
    except SyntaxError as e:
        return [f"Standalone exec SyntaxError: {e.msg} (line {e.lineno})."]
    except Exception as e:  # noqa: BLE001 - report any load-time failure
        return [f"Standalone exec raised {type(e).__name__}: {e}."]


def _json_fence_issue(first_line):
    """Build the issue message for a ```json (or ```) fence around the envelope."""
    lang = first_line[3:].strip()
    fence = f"```{lang}" if lang else "```"
    return (
        f"Response envelope is wrapped in a {fence} markdown code fence. "
        "A harness that does json.loads(response_text) or scans for a JSON "
        "object fails with 'No JSON object found' / JSONDecodeError. Emit a "
        "bare JSON object starting with '{'."
    )


def check_envelope(text):
    """Validate a full agent response envelope.

    Detects ```json fence wrapping around the JSON object (reports as failure),
    extracts the `final_answer` string value via json.loads (reporting the exact
    parse error on failure, including unescaped quotes), and returns the
    extracted code string so the caller can run all code-layer checks on it.

    Returns (issues, final_answer_or_None).
    """
    issues = []
    stripped = text.strip()
    if not stripped:
        return (["Envelope response text is empty."], None)

    lines = stripped.splitlines()
    nonempty = [i for i, line in enumerate(lines) if line.strip()]
    first_line = lines[nonempty[0]].strip() if nonempty else ""
    last_line = lines[nonempty[-1]].strip() if nonempty else ""

    fenced = first_line.startswith("```") and last_line.startswith("```")
    if fenced:
        issues.append(_json_fence_issue(first_line))

    # Try to parse the JSON. If fenced, try the inner content first (the fence
    # is the reported issue, but the inner JSON may still be parseable so we can
    # run code-layer checks on the extracted final_answer). Fall back to the
    # whole text for the non-fenced case.
    candidates = []
    if fenced:
        inner_lines = [lines[i] for i in nonempty[1:-1]]
        candidates.append("\n".join(inner_lines))
    candidates.append(stripped)

    envelope = None
    parse_error = None
    for candidate in candidates:
        try:
            envelope = json.loads(candidate)
            parse_error = None
            break
        except json.JSONDecodeError as e:
            if parse_error is None:
                parse_error = e

    if envelope is None:
        if parse_error is not None:
            doc = parse_error.doc or ""
            pos = parse_error.pos
            snippet_start = max(0, pos - 40)
            snippet_end = min(len(doc), pos + 40)
            raw = doc[snippet_start:snippet_end].rstrip()
            issues.append(
                f"JSON parse error in envelope: {parse_error.msg} "
                f"(line {parse_error.lineno} col {parse_error.colno}). "
                f"Text near error: {raw!r}. Ensure the response contains a "
                "parseable bare JSON object and that all code string values are "
                'properly JSON-escaped (\\" \\\\ \\n).'
            )
        else:
            issues.append(
                "Could not parse a JSON object from the envelope response text."
            )
        return issues, None

    if not isinstance(envelope, dict):
        issues.append(
            f"Envelope parsed as JSON but is not an object "
            f"(got {type(envelope).__name__}). The response must be a bare "
            "JSON object."
        )
        return issues, None

    if "final_answer" not in envelope:
        issues.append("Envelope JSON does not contain a 'final_answer' field.")
        return issues, None

    final_answer = envelope["final_answer"]
    if not isinstance(final_answer, str):
        issues.append(
            f"'final_answer' field is not a string (got {type(final_answer).__name__})."
        )
        return issues, None

    return issues, final_answer


def run_code_checks(code):
    """Run all code-layer checks on a code string; return list of issues."""
    issues = []
    issues += check_fences(code)

    syn_issues, tree = check_syntax(code)
    issues += syn_issues
    if tree is None:
        return issues

    issues += check_name_resolution(tree)
    issues += check_standalone_exec(code)
    return issues


def _report(issues, label="solution"):
    if issues:
        print(f"FAIL: {label} is not self-contained / runnable / correctly delivered.")
        for item in issues:
            print(f"  - {item}")
        return 1
    msg = (
        f"PASS: {label} is self-contained, import-complete, fence-free, "
        "and correctly delivered."
    )
    print(msg)
    return 0


def main(argv):
    args = argv[1:]

    # Envelope mode: --envelope <file|->
    if args and args[0] == "--envelope":
        args = args[1:]
        if not args:
            print(
                "Usage: check_solution.py --envelope <response.txt|->",
                file=sys.stderr,
            )
            sys.exit(2)
        text = read_source(args[0])
        env_issues, final_answer = check_envelope(text)
        if final_answer is None:
            return _report(env_issues, label="envelope")
        code_issues = run_code_checks(final_answer)
        return _report(env_issues + code_issues, label="envelope + final_answer")

    # File mode: <file|->
    if not args:
        print(
            "Usage: check_solution.py <solution.py|-> [--envelope <response.txt|->]",
            file=sys.stderr,
        )
        sys.exit(2)
    code = read_source(args[0])
    issues = run_code_checks(code)
    return _report(issues, label="solution")


if __name__ == "__main__":
    sys.exit(main(sys.argv))
