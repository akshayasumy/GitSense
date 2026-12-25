import ast

from github_fetcher import count_languages, fetch_python_files

GREEN, YELLOW, RED = "🟢", "🟡", "🔴"


def _complexity(node):
    """Rough cyclomatic complexity: 1 + number of decision points."""
    score = 1
    for n in ast.walk(node):
        if isinstance(
            n,
            (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While,
             ast.ExceptHandler, ast.comprehension),
        ):
            score += 1
        elif isinstance(n, ast.BoolOp):
            score += len(n.values) - 1
    return score


def _low_is_good(value, green_limit, red_limit):
    """Green up to green_limit, yellow up to red_limit, red above."""
    if value <= green_limit:
        return GREEN
    if value <= red_limit:
        return YELLOW
    return RED


def _high_is_good(value, green_limit, red_limit):
    """Green above green_limit, yellow down to red_limit, red below."""
    if value > green_limit:
        return GREEN
    if value >= red_limit:
        return YELLOW
    return RED


def _function_status(lines, complexity):
    if lines > 50 or complexity > 10:
        return RED
    if lines > 30 or complexity > 5:
        return YELLOW
    return GREEN


def analyze_code_quality(url):
    files = fetch_python_files(url)
    languages = count_languages(url)

    functions = []
    classes = 0
    total_lines = 0
    comment_lines = 0
    parse_errors = 0

    for path, code in files.items():
        lines = code.splitlines()
        total_lines += len(lines)
        comment_lines += sum(1 for ln in lines if ln.strip().startswith("#"))
        try:
            tree = ast.parse(code)
        except SyntaxError:
            parse_errors += 1
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                classes += 1
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.append({
                    "function": node.name,
                    "file": path,
                    "lines": node.end_lineno - node.lineno + 1,
                    "complexity": _complexity(node),
                    "has_docstring": ast.get_docstring(node) is not None,
                })

    n = len(functions)
    long_count = sum(1 for f in functions if f["lines"] > 50)
    complex_count = sum(1 for f in functions if f["complexity"] > 10)
    doc_count = sum(1 for f in functions if f["has_docstring"])
    comment_pct = comment_lines / total_lines * 100 if total_lines else 0

    if n:
        avg_length = sum(f["lines"] for f in functions) / n
        avg_complexity = sum(f["complexity"] for f in functions) / n
        doc_pct = doc_count / n * 100
    else:
        avg_length = avg_complexity = doc_pct = 0

    checks = []
    if n:
        checks = [
            {
                "status": _low_is_good(avg_length, 30, 50),
                "check": "Function length",
                "value": str(round(avg_length, 1)) + " lines (average)",
                "rule": "Green up to 30 lines, red above 50",
            },
            {
                "status": _low_is_good(avg_complexity, 5, 10),
                "check": "Complexity",
                "value": str(round(avg_complexity, 1)) + " (average)",
                "rule": "Green up to 5, red above 10",
            },
            {
                "status": _high_is_good(doc_pct, 70, 40),
                "check": "Docstring coverage",
                "value": str(round(doc_pct)) + "%",
                "rule": "Green above 70%, red below 40%",
            },
            {
                "status": _high_is_good(comment_pct, 10, 5),
                "check": "Comments",
                "value": str(round(comment_pct, 1)) + "% of lines",
                "rule": "Green above 10%, red below 5%",
            },
        ]

    reds = sum(1 for c in checks if c["status"] == RED)
    if not checks:
        verdict, icon = "No Python functions found", "⚪"
    elif reds == 0:
        verdict, icon = "Good", GREEN
    elif reds <= 2:
        verdict, icon = "Needs improvement", YELLOW
    else:
        verdict, icon = "Poor", RED

    top = sorted(functions, key=lambda f: (f["complexity"], f["lines"]), reverse=True)[:8]
    top_rows = [
        {
            "status": _function_status(f["lines"], f["complexity"]),
            "function": f["function"],
            "file": f["file"],
            "lines": f["lines"],
            "complexity": f["complexity"],
        }
        for f in top
    ]

    return {
        "verdict": verdict,
        "verdict_icon": icon,
        "checks": checks,
        "python_files": len(files),
        "total_lines": total_lines,
        "classes": classes,
        "functions": n,
        "avg_length": round(avg_length, 1),
        "avg_complexity": round(avg_complexity, 1),
        "doc_coverage": round(doc_pct),
        "comment_ratio": round(comment_pct, 1),
        "long_functions": long_count,
        "complex_functions": complex_count,
        "parse_errors": parse_errors,
        "languages": languages,
        "top_functions": top_rows,
    }