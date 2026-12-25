import pandas as pd
import streamlit as st
from github_fetcher import fetch_repo_context, run_bandit, describe_file, fetch_file_text
from llm_analyzer import (
    analyze_repo, grade_answer, scan_security, suggest_improvements, chat_with_repo,
    explain_files_by_name, explain_file,
)
from quality_analyzer import analyze_code_quality
from report_builder import build_html_report, render_pdf_button
from mermaid_renderer import render_mermaid

st.set_page_config(page_title="GitSense", page_icon="🧠", layout="wide")
st.markdown(
    """<style>
#MainMenu, footer {visibility: hidden;}
[data-testid="stDeployButton"] {display: none;}
.block-container {padding-top: 1.5rem; max-width: 1200px;}
.gs-hero {background: linear-gradient(120deg, #4f46e5 0%, #7c3aed 45%, #ec4899 100%); border-radius: 18px; padding: 28px 32px; margin-bottom: 18px; box-shadow: 0 10px 30px rgba(79, 70, 229, 0.35);}
.gs-logo {font-size: 34px; font-weight: 800; color: #ffffff; letter-spacing: 0.5px;}
.gs-tag {font-size: 18px; color: #f3e8ff; margin-top: 4px;}
.gs-sub {font-size: 14px; color: #e9d5ff; margin-top: 10px;}
.gs-card {background: #171a23; border: 1px solid #2a2f3d; border-radius: 14px; padding: 16px 18px; margin-bottom: 12px; min-height: 175px;}
.gs-card h4 {margin: 0 0 6px 0;}
.gs-card p {margin: 0; color: #aab0c0; font-size: 14px;}
[data-testid="stMetric"] {background: #171a23; border: 1px solid #2a2f3d; border-radius: 14px; padding: 14px 16px;}
.stTabs [data-baseweb="tab-list"] {gap: 8px;}
.stTabs [data-baseweb="tab"] {background: #171a23; border: 1px solid #2a2f3d; border-radius: 999px; padding: 8px 18px;}
.stTabs [aria-selected="true"] {background: linear-gradient(90deg, #6366f1, #ec4899); border-color: transparent;}
.stTabs [aria-selected="true"] p {color: #ffffff;}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] {display: none;}
[data-testid="stBaseButton-primary"] {background: linear-gradient(90deg, #6366f1, #ec4899); border: 0; font-weight: 600;}
[data-testid="stExpander"] {border-radius: 12px; border: 1px solid #2a2f3d;}
[data-testid="stHeaderActionElements"] {display: none;}
</style>""",
    unsafe_allow_html=True,
)

DIFF_ICON = {"Easy": "🟢", "Medium": "🟡", "Hard": "🔴"}
st.markdown(
    '<div class="gs-hero"><div class="gs-logo">🧠 GitSense</div>'
    '<div class="gs-tag">Understand any GitHub repository in minutes</div>'
    '<div class="gs-sub">Architecture · Data model · File explorer · Security scan · Code quality · Chat with the repo</div></div>',
    unsafe_allow_html=True,
)

if "cache" not in st.session_state:
    st.session_state.cache = {}
if "scores" not in st.session_state:
    st.session_state.scores = {}

st.sidebar.markdown("## 🧠 GitSense")
st.sidebar.caption("AI-powered GitHub repository explorer")
language = st.sidebar.selectbox(
    "Output language",
    ["English", "Tamil", "Tanglish (Tamil in English letters)", "Hindi", "Telugu",
     "Malayalam", "Kannada", "Spanish", "French"],
)
def _use_sample(link):
    st.session_state.repo_url = link


url = st.text_input(
    "GitHub repository URL", placeholder="https://github.com/owner/repo", key="repo_url"
)

if st.button("Analyze Repository", type="primary"):
    if not url:
        st.warning("Please enter a GitHub URL first.")
    elif url in st.session_state.cache and st.session_state.cache[url].get("language") == language:
        st.session_state.current = url
    else:
        try:
            with st.spinner("Fetching files from GitHub..."):
                context, files, all_files = fetch_repo_context(url)
            with st.spinner("Gemini is analyzing the code..."):
                analysis = analyze_repo(context, language)
                st.session_state.security = {}
                st.session_state.quality = {}
            st.session_state.cache[url] = {
                "context": context,
                "files": files,
                "all_files": all_files,
                "analysis": analysis,
                "language": language,
            }
            st.session_state.current = url
            st.session_state.scores = {}
        except Exception as e:
            st.error(f"Something went wrong: {e}")

current = st.session_state.get("current")
if current and current in st.session_state.cache:
    data = st.session_state.cache[current]
    analysis = data["analysis"]
    context = data["context"]
    if data.get("language") != language:
        st.info("Output language changed. Click Analyze Repository again to translate the summary and questions.")

    st.subheader("Project Summary")
    st.write(analysis.project_summary)
    t1, t2, t3, t4 = st.columns(4)
    t1.metric("Files analyzed", len(data["files"]))
    t2.metric("Files in repo", len(data.get("all_files", [])))
    t3.metric("Components", analysis.system_flowchart.count(":::"))
    t4.metric(
        "Data tables",
        sum(1 for ln in analysis.er_diagram.splitlines() if ln.strip().endswith("{") and "--" not in ln),
    )
    with st.expander("📁 Repository files and file selection"):
        if data.get("all_files"):
            purposes = {p.path: p.purpose for p in analysis.file_purposes}
            analyzed = set(data["files"])
            if "name_purposes" not in st.session_state:
                st.session_state.name_purposes = {}
            if "file_explanations" not in st.session_state:
                st.session_state.file_explanations = {}
            ai_names = st.session_state.name_purposes.get(current, {})
            every_path = [f["path"] for f in data["all_files"]]
            all_paths = [f["path"] for f in data["all_files"] if f.get("text", True)]
            n_text = len(all_paths)
            other_paths = [p for p in every_path if p not in analyzed][:200]

            st.markdown("**🤖 AI helpers**")
            if st.button("Explain the other files with AI (guess from file names)", key="name_guess"):
                with st.spinner("Asking Gemini..."):
                    try:
                        guesses = explain_files_by_name(other_paths, analysis.project_summary, language)
                        st.session_state.name_purposes[current] = {g.path: g.purpose for g in guesses}
                    except Exception as e:
                        st.error(f"Could not explain the files: {e}")
                ai_names = st.session_state.name_purposes.get(current, {})
            pick = st.selectbox("Explain one file in detail (reads the real code)", all_paths, key="explain_pick")
            if st.button("Explain this file", key="explain_btn"):
                with st.spinner("Reading the file..."):
                    try:
                        text = fetch_file_text(current, pick)
                        st.session_state.file_explanations[(current, pick, language)] = explain_file(
                            pick, text, analysis.project_summary, language
                        )
                    except Exception as e:
                        st.error(f"Could not explain the file: {e}")
            shown = st.session_state.file_explanations.get((current, pick, language))
            if shown:
                st.markdown(shown)
            st.divider()

            rows = [
                {
                    "Analyze": f["path"] in analyzed,
                    "File": f["path"],
                    "Purpose": purposes.get(f["path"]) or ai_names.get(f["path"]) or describe_file(f["path"]),
                    "Source": (
                        "AI (read the code)" if purposes.get(f["path"])
                        else "AI (from file name)" if ai_names.get(f["path"])
                        else "Rule-based"
                    ),
                    "Size (KB)": round(f["size"] / 1024, 1),
                    "Can analyze": "Yes" if f.get("text", True) else "No (image or binary)",
                }
                for f in data["all_files"]
            ]
            rows.sort(key=lambda r: (not r["Analyze"], r["File"]))
            st.write(f"Analyzed **{len(analyzed)}** of **{len(rows)}** files in this repository ({n_text} are text files that can be analyzed).")
            st.caption(
                "Default = the main files. Tick or untick files in the Analyze column "
                "(up to 40), then click Re-analyze."
            )
            edited = st.data_editor(
                pd.DataFrame(rows),
                hide_index=True,
                disabled=["File", "Purpose", "Source", "Size (KB)", "Can analyze"],
                key="picker_" + str(hash((current, tuple(sorted(analyzed))))),
                height=350,
            )
            picked = edited.loc[edited["Analyze"], "File"].tolist()
            text_paths = {f["path"] for f in data["all_files"] if f.get("text", True)}
            skipped = [p for p in picked if p not in text_paths]
            picked = [p for p in picked if p in text_paths]
            if skipped:
                st.warning(f"{len(skipped)} selected file(s) are images or binaries and will be skipped.")
            st.write(f"Selected: **{len(picked)}** files")
            if st.button("Re-analyze with selected files", key="reanalyze"):
                if not picked:
                    st.warning("Select at least one file.")
                elif len(picked) > 40:
                    st.warning("Please select 40 files or fewer.")
                else:
                    try:
                        with st.spinner("Fetching the selected files..."):
                            new_context, new_files, new_all = fetch_repo_context(current, selected=picked)
                        with st.spinner("Gemini is analyzing the code..."):
                            new_analysis = analyze_repo(new_context, language)
                        st.session_state.cache[current] = {
                            "context": new_context,
                            "files": new_files,
                            "all_files": new_all,
                            "analysis": new_analysis,
                            "language": language,
                        }
                        st.session_state.scores = {}
                        st.session_state.security = {}
                        st.session_state.quality = {}
                    except Exception as e:
                        st.error(f"Something went wrong: {e}")
                    else:
                        st.rerun()
        else:
            st.write(data["files"])

    report_html = build_html_report(
        current,
        data.get("language", language),
        analysis,
        scores=st.session_state.scores,
        security=st.session_state.get("security", {}).get(current),
        quality=st.session_state.get("quality", {}).get(current),
    )
    render_pdf_button(report_html)

    

    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(["🗺️ Architecture", "🧬 Data Model", "🧠 Test Your Understanding", "🛡️ Security", "📊 Code Quality", "💬 Chat with Repo"])

    with tab1:
        render_mermaid(analysis.system_flowchart, name="gitsense_architecture")
        with st.expander("Mermaid code"):
            st.code(analysis.system_flowchart)

    with tab2:
        render_mermaid(analysis.er_diagram, name="gitsense_data_model")
        with st.expander("Mermaid code"):
            st.code(analysis.er_diagram)

    with tab3:
        for i, q in enumerate(analysis.viva_questions):
            with st.expander(f"Q{i + 1} {DIFF_ICON.get(q.difficulty, '⚪')} {q.difficulty} · {q.question}"):
                answer = st.text_area("Your answer", key=f"ans_{i}", height=120)
                col1, col2 = st.columns(2)
                if col1.button("Submit answer", key=f"sub_{i}"):
                    if not answer.strip():
                        st.warning("Type an answer first.")
                    else:
                        with st.spinner("Grading..."):
                            result = grade_answer(q.question, q.model_answer, answer, context, language)
                        st.session_state.scores[i] = result.score
                        st.metric("Score", f"{result.score} / 10")
                        st.write(result.feedback)
                        for tip in result.tips:
                            st.write("- " + tip)
                if col2.button("Show model answer", key=f"model_{i}"):
                    st.info(q.model_answer)

        if st.session_state.scores:
            scores = st.session_state.scores.values()
            avg = sum(scores) / len(scores)
            st.success(f"Session average: {avg:.1f} / 10 across {len(scores)} answers")

    with tab4:
        st.write("Scan the analyzed files for common security problems.")
        if "security" not in st.session_state:
            st.session_state.security = {}
        if st.button("Run Security Scan", key="run_scan"):
            with st.spinner("Running Bandit and AI review..."):
                try:
                    bandit_list = []
                    bandit_error = ""
                    try:
                        bandit_list = run_bandit(current)
                    except Exception as e:
                        bandit_error = str(e)
                    st.session_state.security[current] = {
                        "bandit": bandit_list,
                        "bandit_error": bandit_error,
                        "ai": scan_security(context, bandit_list, language),
                    }
                except Exception as e:
                    st.error(f"Scan failed: {e}")
        saved = st.session_state.security.get(current)
        report = saved["ai"] if saved else None
        if report:
            st.metric("Security score", f"{report.overall_score} / 10")
            st.write(report.summary)
            if not report.issues:
                st.success("No obvious security issues found in the analyzed files.")
            for issue in report.issues:
                icon = {"High": "🔴", "Medium": "🟠", "Low": "🟡"}.get(issue.severity, "⚪")
                with st.expander(f"{icon} [{issue.severity}] {issue.title}"):
                    st.write("**File:** " + issue.file)
                    st.write("**Problem:** " + issue.description)
                    st.write("**Fix:** " + issue.fix)
        if saved:
            st.subheader("Bandit findings (rule-based scanner)")
            if saved["bandit_error"]:
                st.warning("Bandit could not run: " + saved["bandit_error"])
            elif not saved["bandit"]:
                st.success("Bandit found no issues in the Python files.")
            else:
                st.dataframe(saved["bandit"])

    with tab5:
        st.write("Measure the code quality of the Python files and get improvement tips.")
        if "quality" not in st.session_state:
            st.session_state.quality = {}
        if st.button("Run Code Quality Analysis", key="run_quality"):
            with st.spinner("Measuring code quality..."):
                try:
                    metrics = analyze_code_quality(current)
                    advice = suggest_improvements(metrics, context, language)
                    st.session_state.quality[current] = {"metrics": metrics, "advice": advice}
                except Exception as e:
                    st.error(f"Quality analysis failed: {e}")
        saved_q = st.session_state.quality.get(current)
        if saved_q:
            m = saved_q["metrics"]
            advice = saved_q["advice"]
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Overall", m["verdict_icon"] + " " + m["verdict"])
            c2.metric("Python files", m["python_files"])
            c3.metric("Functions", m["functions"])
            c4.metric("Lines of code", m["total_lines"])
            c5, c6, c7, c8 = st.columns(4)
            c5.metric("Avg function length", f"{m['avg_length']} lines")
            c6.metric("Avg complexity", m["avg_complexity"])
            c7.metric("Docstring coverage", f"{m['doc_coverage']}%")
            c8.metric("Comment ratio", f"{m['comment_ratio']}%")
            st.caption(
                "Green = good, yellow = okay, red = needs work. Limits (green / red): "
                "function length 30 / 50 lines, complexity 5 / 10, docstrings 70% / 40%, comments 10% / 5%."
            )
            if m["checks"]:
                st.subheader("Quality checks")
                st.table(m["checks"])
            st.write(advice.summary)
            if m["languages"]:
                st.subheader("Files by type")
                st.bar_chart(
                    pd.DataFrame(
                        {"files": list(m["languages"].values())},
                        index=list(m["languages"].keys()),
                    )
                )
            if m["top_functions"]:
                st.subheader("Most complex functions")
                st.dataframe(m["top_functions"])
            if m["parse_errors"]:
                st.warning(f"{m['parse_errors']} Python file(s) could not be parsed and were skipped.")
            st.subheader("Improvement suggestions")
            if not advice.suggestions:
                st.success("No major improvements needed.")
            for s in advice.suggestions:
                with st.expander(s.title):
                    st.write("**File:** " + s.file)
                    st.write(s.advice)

    with tab6:
        st.write("Ask anything about this repository.")
        if "chats" not in st.session_state:
            st.session_state.chats = {}
        history = st.session_state.chats.setdefault(current, [])
        if history and st.button("Clear chat", key="clear_chat"):
            history.clear()
            st.rerun()
        for msg in history:
            with st.chat_message(msg["role"]):
                st.write(msg["content"])
        question = st.chat_input("Ask about the code, e.g. How does the login work?", key="repo_chat")
        if question:
            with st.chat_message("user"):
                st.write(question)
            with st.chat_message("assistant"):
                with st.spinner("Thinking..."):
                    try:
                        answer_text = chat_with_repo(context, history, question, language)
                    except Exception as e:
                        answer_text = f"Sorry, something went wrong: {e}"
                st.write(answer_text)
            history.append({"role": "user", "content": question})
            history.append({"role": "assistant", "content": answer_text})
else:
    st.markdown("### ✨ What GitSense does")
    cards = [
        ("🗺️ Architecture", "Colorful flowchart of how the project is built, layer by layer."),
        ("🧬 Data model", "ER diagram with tables, keys and relationships."),
        ("📁 File explorer", "See every file, what it does, and choose what to analyze."),
        ("🛡️ Security scan", "Bandit plus AI review to find risky code."),
        ("📊 Code quality", "Green, yellow and red checks with improvement tips."),
        ("💬 Chat with repo", "Ask any question about the code and get simple answers."),
    ]
    for row in (cards[:3], cards[3:]):
        cols = st.columns(3)
        for col, (title, text) in zip(cols, row):
            col.markdown(
                '<div class="gs-card"><h4>' + title + "</h4><p>" + text + "</p></div>",
                unsafe_allow_html=True,
            )
    st.markdown("### 🚀 Try a sample repository")
    s1, s2, s3 = st.columns(3)
    s1.button("Flask (web framework)", key="sample1", on_click=_use_sample, args=("https://github.com/pallets/flask",))
    s2.button("Requests (HTTP library)", key="sample2", on_click=_use_sample, args=("https://github.com/psf/requests",))
    s3.button(
        "AI Resume Analyzer",
        key="sample3",
        on_click=_use_sample,
        args=("https://github.com/deepakpadhi986/AI-Resume-Analyzer",),
    )
    st.caption("Click a sample, then press Analyze Repository.")