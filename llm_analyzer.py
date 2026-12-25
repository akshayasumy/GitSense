import os
from dotenv import load_dotenv
from pydantic import BaseModel
from google import genai
from google.genai import types

load_dotenv(override=True)

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
MODEL = "gemini-3.5-flash-lite"


def _with_retry(func, tries=5):
    """Retry when Gemini says it is busy (503 or 429), waiting a bit longer each time."""
    import time

    def wrapper(*args, **kwargs):
        for attempt in range(tries):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                text = str(e)
                busy = any(w in text for w in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED"))
                if not busy or attempt == tries - 1:
                    raise
                time.sleep(3 * (attempt + 1))

    return wrapper


client.models.generate_content = _with_retry(client.models.generate_content)


class VivaQuestion(BaseModel):
    question: str
    model_answer: str
    difficulty: str


class FilePurpose(BaseModel):
    path: str
    purpose: str


class FlowNode(BaseModel):
    node_id: str
    group: str
    kind: str
    label: str


class FlowEdge(BaseModel):
    source: str
    target: str
    label: str


class ErAttribute(BaseModel):
    data_type: str
    name: str
    key_type: str
    comment: str


class ErEntity(BaseModel):
    name: str
    attributes: list[ErAttribute]


class ErRelation(BaseModel):
    source: str
    target: str
    cardinality: str
    label: str


# What Gemini returns: plain data only, no Mermaid text
class RawAnalysis(BaseModel):
    project_summary: str
    flow_nodes: list[FlowNode]
    flow_edges: list[FlowEdge]
    er_entities: list[ErEntity]
    er_relations: list[ErRelation]
    file_purposes: list[FilePurpose]
    viva_questions: list[VivaQuestion]


# What the app uses: Mermaid text built by our own code
class RepoAnalysis(BaseModel):
    project_summary: str
    system_flowchart: str
    er_diagram: str
    file_purposes: list[FilePurpose]
    viva_questions: list[VivaQuestion]


class SecurityIssue(BaseModel):
    severity: str
    title: str
    file: str
    description: str
    fix: str


class SecurityReport(BaseModel):
    overall_score: int
    summary: str
    issues: list[SecurityIssue]


class QualitySuggestion(BaseModel):
    title: str
    file: str
    advice: str


class QualityReport(BaseModel):
    summary: str
    suggestions: list[QualitySuggestion]


class GradeResult(BaseModel):
    score: int
    feedback: str
    tips: list[str]


def _ascii_word(text):
    return "".join(
        c if (c.isascii() and c.isalnum()) or c == "_" else "_"
        for c in (text or "").strip()
    )


def _flow_label(text):
    keep = [c if (c.isalnum() or c in " _-.,/:") else " " for c in (text or "")]
    label = " ".join("".join(keep).split())
    return label[:40] or "item"


GROUP_COLORS = [
    ("#eff6ff", "#60a5fa"),
    ("#f0fdf4", "#4ade80"),
    ("#fffbeb", "#fbbf24"),
    ("#fdf2f8", "#f472b6"),
    ("#f5f3ff", "#a78bfa"),
]

FLOW_STYLES = [
    "    classDef ui fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a",
    "    classDef logic fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d",
    "    classDef data fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#78350f",
    "    classDef external fill:#fce7f3,stroke:#db2777,stroke-width:2px,color:#831843",
    "    classDef file fill:#ede9fe,stroke:#7c3aed,stroke-width:2px,color:#4c1d95",
]


def _node_line(key, node):
    label = _flow_label(node.label)
    kind = (node.kind or "").strip().lower()
    if kind not in ("ui", "logic", "data", "external", "file"):
        kind = "logic"
    if kind == "ui":
        shape = '(["' + label + '"])'
    elif kind == "data":
        shape = '[("' + label + '")]'
    elif kind == "external":
        shape = '{{"' + label + '"}}'
    elif kind == "file":
        shape = '[["' + label + '"]]'
    else:
        shape = '["' + label + '"]'
    return "n_" + key + shape + ":::" + kind


def build_flowchart(nodes, edges):
    lines = ["flowchart TD"]
    ids = {}
    grouped = {}
    for n in nodes:
        key = _ascii_word(n.node_id)
        if not key or key in ids:
            continue
        ids[key] = f"n_{key}"
        group_name = _flow_label(n.group) if (n.group or "").strip() else ""
        grouped.setdefault(group_name, []).append(_node_line(key, n))
    for gi, (group_name, node_lines) in enumerate(grouped.items()):
        if group_name:
            fill, stroke = GROUP_COLORS[gi % len(GROUP_COLORS)]
            lines.append("    subgraph g_" + str(gi) + '["' + group_name + '"]')
            lines.extend("        " + nl for nl in node_lines)
            lines.append("    end")
            lines.append(
                "    style g_" + str(gi) + " fill:" + fill + ",stroke:" + stroke + ",stroke-width:2px"
            )
        else:
            lines.extend("    " + nl for nl in node_lines)
    if ids:
        lines.extend(FLOW_STYLES)
    for e in edges:
        a = ids.get(_ascii_word(e.source))
        b = ids.get(_ascii_word(e.target))
        if not a or not b:
            continue
        text = _flow_label(e.label) if (e.label or "").strip() else ""
        if text:
            lines.append(f"    {a} -->|{text}| {b}")
        else:
            lines.append(f"    {a} --> {b}")
    if len(lines) == 1:
        lines.append('    n_empty["No diagram data"]')
    return "\n".join(lines)


ER_SYMBOLS = {
    "one_to_one": "||--||",
    "one_to_many": "||--o{",
    "many_to_many": "}o--o{",
    "one_to_at_least_one": "||--|{",
    "optional_one_to_many": "|o--o{",
}


def _er_name(text):
    name = _ascii_word(text).strip("_").upper()
    if not name:
        name = "ENTITY"
    if name[0].isdigit():
        name = "E_" + name
    return name


def _er_word(text, default):
    word = "".join(
        c for c in (text or "").strip() if (c.isascii() and c.isalnum()) or c == "_"
    )
    if not word:
        return default
    if not (word[0].isalpha() or word[0] == "_"):
        word = "x" + word
    return word


def build_er(entities, relations):
    lines = ["erDiagram"]
    names = set()
    for ent in entities:
        name = _er_name(ent.name)
        if name in names:
            continue
        names.add(name)
        attrs = []
        seen = set()
        for a in ent.attributes:
            attr_name = _er_word(a.name, "field")
            if attr_name in seen:
                continue
            seen.add(attr_name)
            attr_type = _er_word(a.data_type, "string")
            key = (a.key_type or "").strip().upper()
            key = f" {key}" if key in ("PK", "FK", "UK") else ""
            note = _flow_label(a.comment) if (a.comment or "").strip() else ""
            note = ' "' + note + '"' if note else ""
            attrs.append(f"        {attr_type} {attr_name}{key}{note}")
        if attrs:
            lines.append(f"    {name} {{")
            lines.extend(attrs)
            lines.append("    }")
        else:
            lines.append(f"    {name}")
    for r in relations:
        a = _er_name(r.source)
        b = _er_name(r.target)
        if a not in names or b not in names:
            continue
        symbol = ER_SYMBOLS.get((r.cardinality or "").strip().lower(), "||--o{")
        label = _er_word(r.label, "has")
        lines.append(f'    {a} {symbol} {b} : "{label}"')
    if len(lines) == 1:
        lines.append("    NO_DATA")
    return "\n".join(lines)


def analyze_repo(context, language="English"):
    prompt = f"""You are a senior software engineer helping a student understand a GitHub repository.
Study the repository context below and fill every JSON field.
Write project_summary, the quiz questions and the model answers in {language}.
Keep node labels, group names, entity names, attribute names, relation labels, file names and
technical terms in English. difficulty must stay Easy, Medium or Hard.

1. project_summary: 5 to 6 simple sentences explaining what the project does,
   its main technologies, and how it works.
2. flow_nodes and flow_edges: the system flowchart.
   - 10 to 18 nodes. Use real file, class and function names from the repo where possible.
     Each node has node_id (n1, n2, n3 ...), a label of 1 to 4 plain words,
     a group and a kind.
   - group is the layer of the system, for example User Interface, Application Logic,
     External Services, Data Storage. Use 3 to 5 groups.
   - kind is exactly one of: ui, logic, data, external, file.
   - Every node must have at least one edge. Give 12 to 25 edges. Each edge has source and
     target (node_id values) and a label of 1 to 3 words describing the data or action
     (for example uploads file, sends prompt, saves record),
     or an empty string.
3. er_entities and er_relations: the data model.
   - 6 to 12 entities (include every table, model or main data object in the code).
     Entity name is one word, or words joined with underscores.
   - Each attribute has data_type (string, int, float, boolean or date), name,
     key_type (PK, FK or an empty string) and comment (2 to 5 words saying what the
     field stores, or an empty string). Give 4 to 10 attributes per entity and always
     include the primary key and the foreign keys.
   - Each relation has source and target (entity names), cardinality (exactly one of
     one_to_one, one_to_many, one_to_at_least_one, optional_one_to_many, many_to_many)
     and a one word label. Connect every entity to at least one other entity.
   - If the repo has no database, infer the main data entities from the code.
4. viva_questions: 10 questions that test a student's understanding of THIS repo. Each has
   question, model_answer (3 to 4 sentences, based on the real code) and
   difficulty (Easy, Medium or Hard).
5. file_purposes: one entry for every file in the context that starts with
   "===== FILE:". Each entry has path (exactly as shown) and purpose (one short
   sentence in {language} saying what the file does).

REPOSITORY CONTEXT:
{context}
"""
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=RawAnalysis,
            temperature=0.3,
        ),
    )
    raw = response.parsed
    return RepoAnalysis(
        project_summary=raw.project_summary,
        system_flowchart=build_flowchart(raw.flow_nodes, raw.flow_edges),
        er_diagram=build_er(raw.er_entities, raw.er_relations),
        file_purposes=raw.file_purposes,
        viva_questions=raw.viva_questions,
    )


def scan_security(context, bandit_findings=None, language="English"):
    bandit_text = "none"
    if bandit_findings:
        bandit_text = "\n".join(
            f"- [{b['severity']}] {b['file']}:{b['line']} {b['test']} - {b['text']}"
            for b in bandit_findings
        )
    prompt = f"""You are a security reviewer doing a code audit for a student project.
Study the repository context below and find real security problems such as:
hardcoded passwords or API keys, SQL injection, missing input validation,
unsafe file upload, unsafe use of eval or exec, weak authentication,
debug mode left on, and error messages that leak internal information.

BANDIT FINDINGS (from a rule-based scanner):
{bandit_text}

Rules:
- Only report problems that you can actually see in the code. Do not invent issues.
- If you are not sure that something is a real problem, leave it out.
- Empty strings, placeholders and example values are NOT secrets. Do not report them.
- Use High only for problems that can be exploited directly.
- Bandit already checked the Python files. Keep its findings that are real problems
  and ignore the false alarms.
- Also look for problems Bandit cannot see, such as missing input validation,
  weak authentication and error messages that leak internal information.
- Give at most 8 issues, most serious first.
- severity must be exactly High, Medium or Low.
- Write title, description, fix and summary in {language}. Keep severity and file paths in English.
- file is the file path where the problem is found.
- description is 1 to 2 simple sentences.
- fix is a short practical suggestion in 1 to 2 sentences.
- overall_score is an integer from 1 to 10, where 10 means very secure.
- summary is 2 to 3 simple sentences.
- If there are no problems, return an empty issues list.

REPOSITORY CONTEXT:
{context}
"""
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=SecurityReport,
            temperature=0.2,
        ),
    )
    return response.parsed


def suggest_improvements(metrics, context, language="English"):
    top_text = "\n".join(
        f"- {f['function']} in {f['file']}: {f['lines']} lines, complexity {f['complexity']}"
        for f in metrics["top_functions"]
    ) or "none"
    prompt = f"""You are a senior engineer reviewing the code quality of a student project.
These numbers were measured automatically from the Python code:
- Python files: {metrics['python_files']}
- Functions: {metrics['functions']}
- Average function length: {metrics['avg_length']} lines
- Average complexity: {metrics['avg_complexity']}
- Functions with a docstring: {metrics['doc_coverage']} percent
- Comment lines: {metrics['comment_ratio']} percent of all lines
- Functions longer than 50 lines: {metrics['long_functions']}
- Functions with complexity above 10: {metrics['complex_functions']}

Most complex functions:
{top_text}

Using these numbers and the repository code, fill the JSON:
- summary: 2 to 3 simple sentences about the overall code quality.
- suggestions: at most 6 practical improvements, most useful first. Each has a short
  title, the file it applies to, and advice in 1 to 2 sentences.
- Refer only to real files and functions. Do not invent problems.
- Do NOT talk about security, API keys or secrets. A separate scan covers that.
- Talk only about code quality: function length, complexity, documentation,
  comments, naming and repeated code. Empty strings and placeholders are not problems.
- If the code is already good, say so and give fewer suggestions.
- Write the summary and the suggestions in {language}. Keep file and function names in English.

REPOSITORY CONTEXT:
{context}
"""
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=QualityReport,
            temperature=0.2,
        ),
    )
    return response.parsed


class FilePurposeList(BaseModel):
    files: list[FilePurpose]


def explain_files_by_name(paths, summary, language="English"):
    listing = "\n".join(paths)
    prompt = f"""You are helping a student understand a GitHub repository.
Project summary: {summary}

Below is a list of file paths from the repository. For each path, guess what the
file is for, using its name, its folder and the project summary.
Write one short sentence per file in {language}.
Return every path exactly as given. Do not skip any path.

FILE PATHS:
{listing}
"""
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=FilePurposeList,
            temperature=0.2,
        ),
    )
    return response.parsed.files


def explain_file(path, code, summary, language="English"):
    prompt = f"""You are a teacher helping a student understand one file of a GitHub project.
Project summary: {summary}

File: {path}

Explain the file using only the code below. Use these four short sections:
**What it does**: 2 to 3 simple sentences.
**Main parts**: a short list of the important functions, classes or settings and what each one does.
**How it connects**: which other parts of the project it works with, if the code shows that.
**Test yourself**: one question to check your understanding of this file, with a one line answer.

Write in {language}. Keep code, file names and technical terms in English.
If the file is empty or only a data file, say so briefly.

CODE:
{code}
"""
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(temperature=0.3),
    )
    return response.text or "Sorry, I could not explain this file."


def chat_with_repo(context, history, question, language="English"):
    past = "\n".join(
        ("Student: " if m["role"] == "user" else "Assistant: ") + m["content"]
        for m in history[-6:]
    ) or "none"
    prompt = f"""You are a helpful teacher who knows this GitHub repository very well.
Answer the student's question using only the repository code below.

Rules:
- Explain in simple words, like you are helping a student who wants to understand the project.
- Mention file names and function names when they help.
- If the answer is not in the code, say that clearly. Do not guess.
- Keep the answer short: 3 to 8 sentences, or a short list when needed.
- Write the answer in {language}. Keep code, file names and technical terms in English.

CONVERSATION SO FAR:
{past}

STUDENT QUESTION: {question}

REPOSITORY CONTEXT:
{context}
"""
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(temperature=0.3),
    )
    return response.text or "Sorry, I could not answer that. Please try again."


def grade_answer(question, model_answer, user_answer, context, language="English"):
    prompt = f"""You are a strict but fair reviewer checking a student's understanding.
Grade the student's answer from 1 to 10 using the real repository code as the truth.

QUESTION: {question}
MODEL ANSWER: {model_answer}
STUDENT ANSWER: {user_answer}

REPOSITORY CONTEXT (shortened):
{context[:30000]}

Return JSON with score (integer 1 to 10), feedback (2 to 3 sentences) and
tips (2 to 3 short improvement tips).
Write the feedback and the tips in {language}.
"""
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=GradeResult,
            temperature=0.2,
        ),
    )
    return response.parsed