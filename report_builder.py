import html
from datetime import datetime

import streamlit.components.v1 as components

STYLE = """
body { font-family: Arial, sans-serif; max-width: 900px; margin: 30px auto; padding: 0 16px; color: #222; line-height: 1.5; }
h1 { border-bottom: 3px solid #d6336c; padding-bottom: 8px; }
h2 { margin-top: 36px; border-bottom: 1px solid #ccc; padding-bottom: 4px; }
.meta { color: #666; font-size: 14px; }
.card { border: 1px solid #ddd; border-radius: 8px; padding: 4px 16px; margin: 12px 0; }
table { border-collapse: collapse; width: 100%; margin: 12px 0; }
th, td { border: 1px solid #ccc; padding: 6px 10px; text-align: left; font-size: 14px; }
th { background: #f3f3f3; }
.mermaid { text-align: center; overflow-x: auto; }
.mermaid svg { max-width: 100%; height: auto; }
.note { color: #888; font-style: italic; }
@media print { .card { page-break-inside: avoid; } }
"""

SCRIPT = """
<script type="module">
  import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.esm.min.mjs";
  const PALETTE = [
    ["#2563eb", "#dbeafe"], ["#16a34a", "#dcfce7"], ["#d97706", "#fef3c7"],
    ["#db2777", "#fce7f3"], ["#7c3aed", "#ede9fe"], ["#0891b2", "#cffafe"],
    ["#dc2626", "#fee2e2"], ["#4d7c0f", "#ecfccb"],
  ];
  const ER_CONFIG = {
    startOnLoad: false,
    theme: "base",
    themeVariables: {
      primaryColor: "#dbeafe",
      primaryBorderColor: "#2563eb",
      primaryTextColor: "#0f172a",
      lineColor: "#475569",
      attributeBackgroundColorOdd: "#ffffff",
      attributeBackgroundColorEven: "#eff6ff",
    },
  };
  const FLOW_CONFIG = { startOnLoad: false, theme: "default" };

  function colorEntities(root) {
    const groups = root.querySelectorAll('g[id^="entity-"]');
    groups.forEach((g, i) => {
      const [strong, light] = PALETTE[i % PALETTE.length];
      g.querySelectorAll("rect").forEach((r) => {
        const cls = String(r.getAttribute("class") || "");
        if (cls.includes("entityBox")) {
          r.style.setProperty("fill", light, "important");
          r.style.setProperty("stroke", strong, "important");
          r.style.setProperty("stroke-width", "2.5px", "important");
        } else if (cls.includes("attributeBoxEven")) {
          r.style.setProperty("fill", light, "important");
          r.style.setProperty("stroke", strong, "important");
        } else if (cls.includes("attributeBoxOdd")) {
          r.style.setProperty("fill", "#ffffff", "important");
          r.style.setProperty("stroke", strong, "important");
        }
      });
      g.querySelectorAll("text").forEach((t) => {
        const cls = String(t.getAttribute("class") || "");
        if (cls.includes("entityLabel")) {
          t.style.setProperty("fill", strong, "important");
          t.style.setProperty("font-weight", "bold", "important");
        }
      });
    });
    root.querySelectorAll("path.relationshipLine").forEach((p) => {
      p.style.setProperty("stroke", "#475569", "important");
      p.style.setProperty("stroke-width", "2px", "important");
    });
  }

  async function drawAll() {
    const blocks = document.querySelectorAll("pre.mermaid");
    let n = 0;
    for (const block of blocks) {
      const code = block.textContent;
      const isEr = code.trim().startsWith("erDiagram");
      mermaid.initialize(isEr ? ER_CONFIG : FLOW_CONFIG);
      const id = "report_diagram_" + n;
      n += 1;
      try {
        const result = await mermaid.render(id, code);
        block.innerHTML = result.svg;
        if (isEr) colorEntities(block);
      } catch (err) {
        block.textContent = "Diagram error: " + String((err && err.message) || err);
      }
    }
  }
  drawAll();
</script>
"""


def _e(text):
    return html.escape(str(text))


def _table(rows, columns):
    if not rows:
        return ""
    head = "".join("<th>" + _e(c) + "</th>" for c in columns)
    body = ""
    for row in rows:
        cells = "".join("<td>" + _e(row.get(c, "")) + "</td>" for c in columns)
        body += "<tr>" + cells + "</tr>"
    return "<table><tr>" + head + "</tr>" + body + "</table>"


def _card(*lines):
    return '<div class="card">' + "".join("<p>" + line + "</p>" for line in lines) + "</div>"


PDF_PAGE = """
<style>
body { margin: 0; font-family: Arial, sans-serif; }
button { background: linear-gradient(90deg, #6366f1, #ec4899); color: #ffffff; border: 0; border-radius: 8px; padding: 9px 18px; font-size: 14px; font-weight: 600; cursor: pointer; }
button:disabled { opacity: 0.6; cursor: wait; }
#msg { color: #9aa0b4; font-size: 12px; margin-left: 10px; }
</style>
<button id="pdf">⬇️ Download report (PDF)</button><span id="msg"></span>
<div id="src" style="display:none">__REPORT__</div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/html2pdf.js/0.10.1/html2pdf.bundle.min.js"></script>
<script type="module">
  import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.esm.min.mjs";
  const PALETTE = [
    ["#2563eb", "#dbeafe"], ["#16a34a", "#dcfce7"], ["#d97706", "#fef3c7"],
    ["#db2777", "#fce7f3"], ["#7c3aed", "#ede9fe"], ["#0891b2", "#cffafe"],
    ["#dc2626", "#fee2e2"], ["#4d7c0f", "#ecfccb"],
  ];
  const ER_CONFIG = {
    startOnLoad: false,
    theme: "base",
    themeVariables: {
      primaryColor: "#dbeafe",
      primaryBorderColor: "#2563eb",
      primaryTextColor: "#0f172a",
      lineColor: "#475569",
      attributeBackgroundColorOdd: "#ffffff",
      attributeBackgroundColorEven: "#eff6ff",
    },
  };
  const FLOW_CONFIG = {
    startOnLoad: false,
    htmlLabels: false,
    flowchart: { htmlLabels: false },
    theme: "default",
  };

  function colorEntities(root) {
    const groups = root.querySelectorAll('g[id^="entity-"]');
    groups.forEach((g, i) => {
      const [strong, light] = PALETTE[i % PALETTE.length];
      g.querySelectorAll("rect").forEach((r) => {
        const cls = String(r.getAttribute("class") || "");
        if (cls.includes("entityBox")) {
          r.style.setProperty("fill", light, "important");
          r.style.setProperty("stroke", strong, "important");
          r.style.setProperty("stroke-width", "2.5px", "important");
        } else if (cls.includes("attributeBoxEven")) {
          r.style.setProperty("fill", light, "important");
          r.style.setProperty("stroke", strong, "important");
        } else if (cls.includes("attributeBoxOdd")) {
          r.style.setProperty("fill", "#ffffff", "important");
          r.style.setProperty("stroke", strong, "important");
        }
      });
      g.querySelectorAll("text").forEach((t) => {
        const cls = String(t.getAttribute("class") || "");
        if (cls.includes("entityLabel")) {
          t.style.setProperty("fill", strong, "important");
          t.style.setProperty("font-weight", "bold", "important");
        }
      });
    });
    root.querySelectorAll("path.relationshipLine").forEach((p) => {
      p.style.setProperty("stroke", "#475569", "important");
      p.style.setProperty("stroke-width", "2px", "important");
    });
  }

  function svgToPng(svg) {
    return new Promise((resolve, reject) => {
      const vb = svg.viewBox && svg.viewBox.baseVal;
      const box = svg.getBoundingClientRect();
      const w = vb && vb.width ? vb.width : box.width;
      const h = vb && vb.height ? vb.height : box.height;
      const clone = svg.cloneNode(true);
      clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
      clone.setAttribute("width", String(w));
      clone.setAttribute("height", String(h));
      clone.style.maxWidth = "none";
      const xml = new XMLSerializer().serializeToString(clone);
      const scale = Math.min(2, 4000 / Math.max(w, h));
      const img = new Image();
      img.onload = () => {
        const canvas = document.createElement("canvas");
        canvas.width = Math.round(w * scale);
        canvas.height = Math.round(h * scale);
        const ctx = canvas.getContext("2d");
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.scale(scale, scale);
        ctx.drawImage(img, 0, 0, w, h);
        resolve(canvas.toDataURL("image/png"));
      };
      img.onerror = () => reject(new Error("diagram image failed"));
      img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(xml);
    });
  }

  const btn = document.getElementById("pdf");
  const msg = document.getElementById("msg");

  btn.addEventListener("click", async () => {
    btn.disabled = true;
    msg.textContent = "Preparing the PDF, please wait...";
    let holder = null;
    let wrapper = null;
    try {
      const raw = document.getElementById("src").textContent;
      const parsed = new DOMParser().parseFromString(raw, "text/html");
      let css = parsed.querySelector("style") ? parsed.querySelector("style").textContent : "";
      const start = css.indexOf("body {");
      if (start !== -1) {
        const end = css.indexOf("}", start);
        css = css.slice(0, start) + css.slice(end + 1);
      }
      holder = document.createElement("div");
      holder.style.cssText = "width: 720px; background: #ffffff; color: #222222; font-family: Arial, sans-serif; line-height: 1.5;";
      const style = document.createElement("style");
      style.textContent = css + " .gsr svg { max-width: 100%; height: auto; } .gsr pre.mermaid { overflow: visible !important; margin: 0; }";
      holder.appendChild(style);
      const content = document.createElement("div");
      content.className = "gsr";
      content.innerHTML = parsed.body.innerHTML;
      content.querySelectorAll("script").forEach((s) => s.remove());
      holder.appendChild(content);
      wrapper = document.createElement("div");
      wrapper.style.cssText = "height: 0; overflow: hidden;";
      wrapper.appendChild(holder);
      document.body.appendChild(wrapper);

      let n = 0;
      for (const block of content.querySelectorAll("pre.mermaid")) {
        const code = block.textContent;
        const isEr = code.trim().startsWith("erDiagram");
        mermaid.initialize(isEr ? ER_CONFIG : FLOW_CONFIG);
        const id = "pdf_diagram_" + n;
        n += 1;
        try {
          const result = await mermaid.render(id, code);
          block.innerHTML = result.svg;
          if (isEr) colorEntities(block);
        } catch (err) {
          block.textContent = "This diagram could not be drawn.";
        }
      }

      for (const block of content.querySelectorAll("pre.mermaid")) {
        const svg = block.querySelector("svg");
        if (!svg) continue;
        try {
          const dataUrl = await svgToPng(svg);
          const img = document.createElement("img");
          img.style.cssText = "display: block; margin: 0 auto; max-width: 100%; max-height: 940px; width: auto; height: auto;";
          img.src = dataUrl;
          await img.decode();
          block.innerHTML = "";
          block.appendChild(img);
        } catch (err) {
          block.textContent = "This diagram could not be drawn.";
        }
      }

      msg.textContent = "Building the PDF...";
      await html2pdf().set({
        margin: [10, 10, 10, 10],
        filename: "__FILENAME__",
        image: { type: "jpeg", quality: 0.95 },
        html2canvas: { scale: 1.5, useCORS: true, backgroundColor: "#ffffff" },
        jsPDF: { unit: "mm", format: "a4", orientation: "portrait" },
        pagebreak: { mode: ["css", "legacy"], avoid: [".card", "table", "img", "h2", "h3"] },
      }).from(holder).save();
      msg.textContent = "Done. Check your Downloads folder.";
    } catch (err) {
      msg.textContent = "Could not create the PDF: " + String((err && err.message) || err);
    }
    if (wrapper) wrapper.remove();
    btn.disabled = false;
  });
</script>
"""


def render_pdf_button(report_html, filename="gitsense_report.pdf"):
    page = PDF_PAGE.replace("__FILENAME__", filename).replace("__REPORT__", html.escape(report_html))
    components.html(page, height=60)


def build_html_report(url, language, analysis, scores=None, security=None, quality=None):
    scores = scores or {}
    parts = ["<h1>GitSense Report</h1>"]
    parts.append(
        '<p class="meta">Repository: ' + _e(url)
        + "<br>Language: " + _e(language)
        + "<br>Generated: " + datetime.now().strftime("%d %b %Y, %I:%M %p") + "</p>"
    )

    parts.append("<h2>Project summary</h2>")
    parts.append("<p>" + _e(analysis.project_summary) + "</p>")

    if getattr(analysis, "file_purposes", None):
        parts.append("<h2>Files analyzed</h2>")
        parts.append(
            _table(
                [{"file": p.path, "purpose": p.purpose} for p in analysis.file_purposes],
                ["file", "purpose"],
            )
        )

    parts.append("<h2>System flowchart</h2>")
    parts.append('<pre class="mermaid">' + _e(analysis.system_flowchart) + "</pre>")
    parts.append("<h2>ER diagram</h2>")
    parts.append('<pre class="mermaid">' + _e(analysis.er_diagram) + "</pre>")

    parts.append("<h2>Test your understanding</h2>")
    for i, q in enumerate(analysis.viva_questions):
        lines = [
            "<b>Q" + str(i + 1) + " [" + _e(q.difficulty) + "]</b> " + _e(q.question),
            "<b>Model answer:</b> " + _e(q.model_answer),
        ]
        if i in scores:
            lines.append("<b>Your score:</b> " + _e(scores[i]) + " / 10")
        parts.append(_card(*lines))
    if scores:
        avg = sum(scores.values()) / len(scores)
        parts.append(
            "<p><b>Average score:</b> " + str(round(avg, 1)) + " / 10 across "
            + str(len(scores)) + " answers</p>"
        )

    parts.append("<h2>Security scan</h2>")
    if security:
        report = security["ai"]
        parts.append(
            "<p><b>Security score:</b> " + _e(report.overall_score) + " / 10</p>"
            + "<p>" + _e(report.summary) + "</p>"
        )
        for issue in report.issues:
            parts.append(_card(
                "<b>[" + _e(issue.severity) + "] " + _e(issue.title) + "</b>",
                "<b>File:</b> " + _e(issue.file),
                "<b>Problem:</b> " + _e(issue.description),
                "<b>Fix:</b> " + _e(issue.fix),
            ))
        if not report.issues:
            parts.append("<p>No obvious security issues found in the analyzed files.</p>")
        parts.append("<h3>Bandit findings</h3>")
        if security.get("bandit_error"):
            parts.append('<p class="note">Bandit could not run: ' + _e(security["bandit_error"]) + "</p>")
        elif security.get("bandit"):
            parts.append(_table(security["bandit"], ["severity", "confidence", "file", "line", "test", "text"]))
        else:
            parts.append("<p>Bandit found no issues in the Python files.</p>")
    else:
        parts.append('<p class="note">Security scan was not run for this report.</p>')

    parts.append("<h2>Code quality</h2>")
    if quality:
        m = quality["metrics"]
        advice = quality["advice"]
        parts.append("<p><b>Overall:</b> " + _e(m["verdict_icon"]) + " " + _e(m["verdict"]) + "</p>")
        parts.append(
            "<p>Python files: " + _e(m["python_files"])
            + " | Functions: " + _e(m["functions"])
            + " | Lines of code: " + _e(m["total_lines"]) + "</p>"
        )
        parts.append(_table(m["checks"], ["status", "check", "value", "rule"]))
        parts.append("<p>" + _e(advice.summary) + "</p>")
        if m["top_functions"]:
            parts.append("<h3>Most complex functions</h3>")
            parts.append(_table(m["top_functions"], ["status", "function", "file", "lines", "complexity"]))
        if advice.suggestions:
            parts.append("<h3>Improvement suggestions</h3>")
        for s in advice.suggestions:
            parts.append(_card(
                "<b>" + _e(s.title) + "</b>",
                "<b>File:</b> " + _e(s.file),
                _e(s.advice),
            ))
    else:
        parts.append('<p class="note">Code quality analysis was not run for this report.</p>')

    return (
        '<!DOCTYPE html><html><head><meta charset="utf-8">'
        + "<title>GitSense Report</title><style>" + STYLE + "</style></head><body>"
        + "".join(parts) + SCRIPT + "</body></html>"
    )