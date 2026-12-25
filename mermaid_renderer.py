import html
import streamlit.components.v1 as components

PAGE = """
<style>
body { margin: 0; font-family: Arial, sans-serif; }
.bar { display: flex; gap: 8px; align-items: center; padding: 4px 2px 8px 2px; }
.bar button { background: #eef2ff; color: #3730a3; border: 1px solid #c7d2fe; border-radius: 8px; padding: 5px 12px; font-size: 13px; font-weight: 600; cursor: pointer; }
.bar button:hover { background: #e0e7ff; }
.bar .sp { flex: 1; }
.bar .hint { color: #8b93a7; font-size: 12px; }
#wrap { height: __DIAGRAM_H__px; overflow: auto; background: #ffffff; border-radius: 10px; box-sizing: border-box; }
#out { color: #555555; }
#out svg { display: block; margin: 0 auto; }
</style>
<div class="bar">
  <button id="zout">−</button><button id="zin">+</button><button id="zfit">Fit</button>
  <span class="hint" id="zlabel">Fit to screen</span>
  <span class="sp"></span>
  <button id="png">⬇ PNG</button><button id="svg">⬇ SVG</button>
</div>
<div id="wrap"><div id="out">Loading diagram...</div></div>
<div id="src" style="display:none">__CODE__</div>
<script type="module">
  import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.esm.min.mjs";
  const NAME = "__NAME__";
  const H = __DIAGRAM_H__;
  const srcText = document.getElementById("src").textContent;
  const isEr = srcText.trim().startsWith("erDiagram");
  const PALETTE = [
    ["#2563eb", "#dbeafe"], ["#16a34a", "#dcfce7"], ["#d97706", "#fef3c7"],
    ["#db2777", "#fce7f3"], ["#7c3aed", "#ede9fe"], ["#0891b2", "#cffafe"],
    ["#dc2626", "#fee2e2"], ["#4d7c0f", "#ecfccb"],
  ];
  mermaid.initialize({
    startOnLoad: false,
    htmlLabels: false,
    flowchart: { htmlLabels: false },
    theme: isEr ? "base" : "default",
    themeVariables: isEr ? {
      primaryColor: "#dbeafe",
      primaryBorderColor: "#2563eb",
      primaryTextColor: "#0f172a",
      lineColor: "#475569",
      attributeBackgroundColorOdd: "#ffffff",
      attributeBackgroundColorEven: "#eff6ff",
    } : {},
  });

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

  const out = document.getElementById("out");
  const zlabel = document.getElementById("zlabel");
  const code = srcText;
  let done = false;
  let zoom = 1;

  function applyZoom() {
    const svg = out.querySelector("svg");
    if (!svg) return;
    svg.style.maxWidth = "none";
    svg.style.width = (zoom * 100) + "%";
    svg.style.height = (zoom * H) + "px";
    svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
    zlabel.textContent = zoom === 1 ? "Fit to screen" : Math.round(zoom * 100) + "%";
  }

  document.getElementById("zin").addEventListener("click", () => {
    zoom = Math.min(zoom + 0.25, 4);
    applyZoom();
  });
  document.getElementById("zout").addEventListener("click", () => {
    zoom = Math.max(zoom - 0.25, 0.5);
    applyZoom();
  });
  document.getElementById("zfit").addEventListener("click", () => {
    zoom = 1;
    applyZoom();
  });

  function svgInfo() {
    const svg = out.querySelector("svg");
    if (!svg) return null;
    const vb = svg.viewBox && svg.viewBox.baseVal;
    const rect = svg.getBoundingClientRect();
    const width = vb && vb.width ? vb.width : rect.width;
    const height = vb && vb.height ? vb.height : rect.height;
    const clone = svg.cloneNode(true);
    clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    clone.setAttribute("width", width);
    clone.setAttribute("height", height);
    clone.setAttribute("style", "background-color: white;");
    return { text: new XMLSerializer().serializeToString(clone), width: width, height: height };
  }

  function save(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  document.getElementById("svg").addEventListener("click", () => {
    const info = svgInfo();
    if (!info) return;
    save(new Blob([info.text], { type: "image/svg+xml" }), NAME + ".svg");
  });

  document.getElementById("png").addEventListener("click", () => {
    const info = svgInfo();
    if (!info) return;
    const scale = 2;
    const img = new Image();
    img.onload = () => {
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(info.width * scale);
      canvas.height = Math.round(info.height * scale);
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      try {
        canvas.toBlob((blob) => save(blob, NAME + ".png"), "image/png");
      } catch (err) {
        zlabel.textContent = "PNG is not supported here, please use SVG";
      }
    };
    img.onerror = () => {
      zlabel.textContent = "PNG failed, please use SVG";
    };
    img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(info.text);
  });

  async function draw() {
    // A hidden tab has zero width, so wait until the tab is visible
    if (done || document.documentElement.clientWidth === 0) return;
    done = true;
    try {
      await mermaid.parse(code);
      const result = await mermaid.render("diagram_" + Date.now(), code);
      out.innerHTML = result.svg;
      if (isEr) colorEntities(out);
      applyZoom();
    } catch (err) {
      const msg = String((err && err.message) || err);
      const pre = document.createElement("pre");
      pre.style.color = "#b00020";
      pre.style.whiteSpace = "pre-wrap";
      pre.textContent = "Diagram error: " + msg;
      out.replaceChildren(pre);
    }
  }

  draw();
  window.addEventListener("resize", draw);
  new ResizeObserver(draw).observe(document.documentElement);
</script>
"""


def render_mermaid(code, height=720, name="diagram"):
    diagram_h = height - 70
    page = (
        PAGE.replace("__DIAGRAM_H__", str(diagram_h))
        .replace("__NAME__", name)
        .replace("__CODE__", html.escape(code))
    )
    components.html(page, height=height, scrolling=False)