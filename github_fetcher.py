import os
import re
import ast
import json
import subprocess
import sys
import tempfile
import requests
from dotenv import load_dotenv

load_dotenv()

IGNORE_PARTS = {
    "node_modules", ".git", "dist", "build", "venv", ".venv",
    "__pycache__", ".next", "vendor", "assets", "images", "static",
}
IGNORE_EXT = {
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".lock", ".pdf",
    ".zip", ".mp4", ".woff", ".woff2", ".ttf", ".map", ".min.js",
}
GOOD_EXT = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".sql", ".md", ".java", ".json", ".yml", ".yaml",
    ".txt", ".toml", ".xml", ".gradle", ".mod", ".html", ".css", ".go", ".rs", ".c", ".cpp",
    ".h", ".cs", ".php", ".rb", ".kt", ".swift", ".sh",
}

PRIORITY_NAMES = {
    "readme.md": 100,
    "schema.sql": 95,
    "models.py": 90,
    "requirements.txt": 85,
    "package.json": 85,
    "app.py": 80,
    "main.py": 80,
    "server.js": 80,
    "index.js": 75,
    "manage.py": 70,
    "dockerfile": 60,
    "docker-compose.yml": 60,
    "pom.xml": 85,
    "go.mod": 80,
    "cargo.toml": 80,
    "build.gradle": 80,
}


def parse_repo_url(url):
    match = re.match(r"https?://github\.com/([^/]+)/([^/#?]+)", url.strip())
    if not match:
        raise ValueError("Invalid GitHub URL. Use https://github.com/owner/repo")
    owner, repo = match.group(1), match.group(2)
    if repo.endswith(".git"):
        repo = repo[:-4]
    return owner, repo


def _headers():
    token = (os.getenv("GH_TOKEN") or "").strip()
    if token.startswith(("ghp_", "github_pat_")):
        return {"Authorization": f"Bearer {token}"}
    return {}


def _get_default_branch(owner, repo):
    r = requests.get(
        f"https://api.github.com/repos/{owner}/{repo}",
        headers=_headers(), timeout=30,
    )
    r.raise_for_status()
    return r.json()["default_branch"]


def _get_tree(owner, repo, branch):
    r = requests.get(
        f"https://api.github.com/repos/{owner}/{repo}/git/trees/{branch}?recursive=1",
        headers=_headers(), timeout=30,
    )
    r.raise_for_status()
    return [item for item in r.json()["tree"] if item["type"] == "blob"]


def _score_file(path):
    lower = path.lower()
    parts = set(lower.split("/"))
    if parts & IGNORE_PARTS:
        return -1
    ext = os.path.splitext(lower)[1]
    if ext in IGNORE_EXT or (ext not in GOOD_EXT and os.path.basename(lower) not in PRIORITY_NAMES):
        return -1
    if lower.endswith("package-lock.json"):
        return -1
    name = os.path.basename(lower)
    score = PRIORITY_NAMES.get(name, 0)
    if ext == ".sql":
        score += 60
    elif ext == ".py":
        score += 40
    elif ext in {".js", ".ts", ".jsx", ".tsx", ".java", ".go", ".rs", ".cpp", ".c", ".h", ".cs", ".php", ".rb", ".kt", ".swift"}:
        score += 30
    elif ext == ".md":
        score += 10
    # shallow files are usually more important
    score -= lower.count("/") * 3
    return score


def _summarize_python(code):
    """Use AST to keep only imports, classes and function signatures."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code[:3000]
    lines = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            lines.append("import " + ", ".join(a.name for a in node.names))
        elif isinstance(node, ast.ImportFrom):
            names = ", ".join(a.name for a in node.names)
            lines.append(f"from {node.module} import {names}")
        elif isinstance(node, ast.ClassDef):
            lines.append(f"class {node.name}:")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = ", ".join(a.arg for a in node.args.args)
            doc = ast.get_docstring(node) or ""
            doc = doc.split("\n")[0][:100]
            lines.append(f"def {node.name}({args})  # {doc}")
    return "\n".join(lines)


def _fetch_raw(owner, repo, branch, path):
    url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}"
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    return r.text


KNOWN_FILES = {
    "readme.md": "Project documentation and usage guide",
    "requirements.txt": "Python dependencies list",
    "package.json": "Node.js dependencies and scripts",
    "pom.xml": "Maven build and dependencies (Java)",
    "build.gradle": "Gradle build configuration",
    "go.mod": "Go module and dependencies",
    "cargo.toml": "Rust package configuration",
    "dockerfile": "Docker image build instructions",
    "docker-compose.yml": "Runs several Docker services together",
    "makefile": "Build and automation commands",
    "setup.py": "Python package installation script",
    "pyproject.toml": "Python project configuration",
    "manage.py": "Django command-line entry point",
    "app.py": "Main application entry point",
    "main.py": "Main program entry point",
    "index.js": "Main JavaScript entry point",
    "server.js": "Web server entry point",
    "schema.sql": "Database table definitions",
    "models.py": "Database models and data classes",
    "views.py": "Request handlers (views)",
    "urls.py": "URL routing",
    "settings.py": "Project settings",
    "config.py": "Application settings",
    "__init__.py": "Marks a folder as a Python package",
    ".gitignore": "Files that Git should ignore",
    ".env": "Environment variables and secrets",
    "license": "Open-source license",
    "procfile": "Process definition for hosting (Heroku)",
    "runtime.txt": "Python version for hosting",
    "packages.txt": "System packages for Streamlit Cloud",
    ".gitattributes": "Git settings for file handling",
    ".env.example": "Example environment variables (no real secrets)",
}

EXT_HINTS = {
    ".py": "Python source code",
    ".js": "JavaScript source code",
    ".ts": "TypeScript source code",
    ".jsx": "React component",
    ".tsx": "React component (TypeScript)",
    ".java": "Java source code",
    ".go": "Go source code",
    ".rs": "Rust source code",
    ".c": "C source code",
    ".cpp": "C++ source code",
    ".h": "C/C++ header file",
    ".cs": "C# source code",
    ".php": "PHP source code",
    ".rb": "Ruby source code",
    ".kt": "Kotlin source code",
    ".swift": "Swift source code",
    ".sh": "Shell script",
    ".sql": "SQL database script",
    ".md": "Documentation",
    ".txt": "Text file",
    ".json": "JSON data or configuration",
    ".yml": "YAML configuration",
    ".yaml": "YAML configuration",
    ".toml": "Configuration file",
    ".xml": "XML configuration or data",
    ".html": "Web page template",
    ".css": "Styles for web pages",
    ".png": "Image",
    ".jpg": "Image",
    ".jpeg": "Image",
    ".gif": "Image or animation",
    ".svg": "Vector image or icon",
    ".ico": "Icon",
    ".webp": "Image",
    ".pdf": "PDF document",
    ".zip": "Compressed archive",
    ".csv": "Data table (CSV)",
    ".ipynb": "Jupyter notebook",
    ".lock": "Dependency lock file",
    ".pkl": "Saved Python object or model",
    ".h5": "Saved model or data file",
    ".pt": "Saved model weights",
    ".joblib": "Saved model",
    ".mp4": "Video",
    ".mp3": "Audio",
    ".woff": "Font",
    ".woff2": "Font",
    ".ttf": "Font",
}

FOLDER_HINTS = {
    "tests": "Test code",
    "test": "Test code",
    "docs": "Documentation",
    "doc": "Documentation",
    "templates": "HTML templates",
    "components": "UI components",
    "routes": "URL routes",
    "controllers": "Request controllers",
    "models": "Data models",
    "views": "Views",
    "services": "Business logic",
    "utils": "Helper functions",
    "helpers": "Helper functions",
    "config": "Configuration",
    "scripts": "Utility scripts",
    "migrations": "Database migrations",
    "api": "API code",
    "data": "Data files",
}


def describe_file(path):
    """Rule-based one-line purpose of a file, from its name, folder and extension."""
    lower = path.lower()
    name = os.path.basename(lower)
    if name in KNOWN_FILES:
        return KNOWN_FILES[name]
    if name.startswith("test_") or name.endswith(
        ("_test.py", ".test.js", ".spec.js", ".test.ts", ".spec.ts")
    ):
        return "Automated tests"
    kind = EXT_HINTS.get(os.path.splitext(name)[1], "Project file")
    for folder in lower.split("/")[:-1]:
        if folder in FOLDER_HINTS:
            return FOLDER_HINTS[folder] + " (" + kind + ")"
    return kind


HIDE_PARTS = {"node_modules", ".git", "venv", ".venv", "__pycache__", "dist", "build", ".next", "vendor"}


def _is_listable(path):
    """Show every file except junk folders such as node_modules or venv."""
    return not (set(path.lower().split("/")) & HIDE_PARTS)


def _is_text_file(path):
    lower = path.lower()
    if lower.endswith((".min.js", ".min.css")):
        return False
    if lower.endswith("package-lock.json"):
        return False
    ext = os.path.splitext(lower)[1]
    if ext in IGNORE_EXT:
        return False
    return ext in GOOD_EXT or os.path.basename(lower) in PRIORITY_NAMES


def fetch_repo_context(url, max_files=30, selected=None):
    """Returns (context_text, file_list)."""
    owner, repo = parse_repo_url(url)
    branch = _get_default_branch(owner, repo)
    blobs = _get_tree(owner, repo, branch)

    scored = []
    for b in blobs:
        s = _score_file(b["path"])
        if s >= 0:
            scored.append((s, b["path"]))
    scored.sort(reverse=True)
    chosen = [p for _, p in scored[:max_files]]
    if selected:
        valid = {b["path"] for b in blobs}
        chosen = [p for p in selected if p in valid][:60]

    all_paths = "\n".join(b["path"] for b in blobs[:300])
    context = f"REPO: {owner}/{repo}\n\nFILE TREE:\n{all_paths}\n\n"

    for path in chosen:
        try:
            code = _fetch_raw(owner, repo, branch, path)
        except Exception:
            continue
        if path.endswith(".py") and len(code) > 15000:
            code = _summarize_python(code)
        else:
            code = code[:15000]
        context += f"\n===== FILE: {path} =====\n{code}\n"

    listing = sorted(
        (
            {"path": b["path"], "size": b.get("size", 0), "text": _is_text_file(b["path"])}
            for b in blobs if _is_listable(b["path"])
        ),
        key=lambda f: f["path"],
    )[:1000]
    return context, chosen, listing


def fetch_python_files(url, max_files=40):
    """Returns {path: full source code} for the Python files of the repo."""
    owner, repo = parse_repo_url(url)
    branch = _get_default_branch(owner, repo)
    blobs = _get_tree(owner, repo, branch)
    paths = [
        b["path"] for b in blobs
        if b["path"].endswith(".py")
        and not (set(b["path"].lower().split("/")) & IGNORE_PARTS)
    ]
    paths.sort(key=_score_file, reverse=True)
    files = {}
    for path in paths[:max_files]:
        try:
            files[path] = _fetch_raw(owner, repo, branch, path)
        except Exception:
            continue
    return files


def run_bandit(url):
    """Download the Python files, scan them with Bandit and return the findings."""
    files = fetch_python_files(url)
    if not files:
        return []
    with tempfile.TemporaryDirectory() as tmp:
        for path, code in files.items():
            parts = [p for p in path.split("/") if p not in ("", "..")]
            full = os.path.join(tmp, *parts)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as f:
                f.write(code)
        proc = subprocess.run(
            [sys.executable, "-m", "bandit", "-r", tmp, "-f", "json", "-q"],
            capture_output=True, text=True, timeout=180,
        )
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise RuntimeError("Bandit failed: " + (proc.stderr or proc.stdout)[:300])
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    findings = []
    for r in data.get("results", []):
        if r["test_id"] == "B101":
            continue
        found = os.path.normpath(r["filename"])
        rel = next((p for p in files if found.endswith(os.path.normpath(p))), r["filename"])
        findings.append({
            "severity": r["issue_severity"],
            "confidence": r["issue_confidence"],
            "file": rel,
            "line": r["line_number"],
            "test": r["test_id"] + " " + r["test_name"],
            "text": r["issue_text"],
        })
    findings.sort(key=lambda x: order.get(x["severity"], 3))
    return findings[:25]


def count_languages(url, top=8):
    """Counts files per extension, ignoring junk folders. Returns {extension: count}."""
    owner, repo = parse_repo_url(url)
    branch = _get_default_branch(owner, repo)
    blobs = _get_tree(owner, repo, branch)
    counts = {}
    for b in blobs:
        path = b["path"].lower()
        if set(path.split("/")) & IGNORE_PARTS:
            continue
        ext = os.path.splitext(path)[1]
        if not ext or ext in IGNORE_EXT:
            continue
        counts[ext] = counts.get(ext, 0) + 1
    ordered = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:top]
    return dict(ordered)


def fetch_file_text(url, path, limit=20000):
    """Downloads one file of the repo (used by the Explain this file button)."""
    owner, repo = parse_repo_url(url)
    branch = _get_default_branch(owner, repo)
    return _fetch_raw(owner, repo, branch, path)[:limit]