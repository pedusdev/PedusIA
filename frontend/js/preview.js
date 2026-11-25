/* =========================================================================
   PedusGPT · Vista previa en vivo del código que genera la IA
   - Botón "Vista previa" en los bloques HTML, SVG, CSS y JavaScript
   - Se ejecuta en un iframe AISLADO (sandbox sin allow-same-origin) que
     carga /preview: no puede leer la sesión, las cookies ni la web
   - Junta automáticamente el CSS y el JS de la misma respuesta
   - Consola integrada, tamaños escritorio/tablet/móvil y descarga .html
   ========================================================================= */

const Preview = {
  LANGS: {
    html: "html", htm: "html", xhtml: "html", vue: null,
    svg: "svg", xml: null,
    css: "css",
    js: "js", javascript: "js", mjs: "js",
  },
  frame: null,
  pendingHtml: "",
  currentHtml: "",
  currentTitle: "",
  device: "desktop",
  consoleCount: 0,

  init() {
    // Clic en "Vista previa" (en el chat, en PedusNotes o donde se use Markdown)
    document.addEventListener("click", (event) => {
      const button = event.target.closest("[data-action='preview-code']");
      if (!button) return;
      event.preventDefault();
      event.stopPropagation();
      this.openFromButton(button);
    }, true);

    // Mensajes del iframe aislado: "listo" y salida de consola
    window.addEventListener("message", (event) => {
      if (!this.frame || event.source !== this.frame.contentWindow) return;
      const data = event.data || {};
      if (data.type === "pedus-preview-ready" && this.pendingHtml) {
        // Origen opaco (sandbox): hay que usar "*"; solo lo recibe nuestro iframe
        this.frame.contentWindow.postMessage({ type: "pedus-preview", html: this.pendingHtml }, "*");
        this.pendingHtml = "";
      } else if (data.type === "pedus-preview-console") {
        this.log(String(data.level || "log"), String(data.text || ""));
      }
    });

    const modal = $("#preview-modal");
    if (!modal) return;
    $$("[data-device]", modal).forEach((button) => {
      button.addEventListener("click", () => this.setDevice(button.dataset.device));
    });
    $("#preview-reload").addEventListener("click", () => this.load(this.currentHtml));
    $("#preview-download").addEventListener("click", () => this.download());
    $("#preview-console-toggle").addEventListener("click", () => this.toggleConsole());
    $("#preview-console-clear").addEventListener("click", () => this.clearConsole());
    $("#preview-full").addEventListener("click", () => {
      modal.querySelector(".modal").classList.toggle("preview-fullscreen");
    });
  },

  /** Tipo de vista previa según el lenguaje del bloque (o null si no se puede) */
  kindOf(lang) {
    const key = String(lang || "").toLowerCase();
    return Object.prototype.hasOwnProperty.call(this.LANGS, key) ? this.LANGS[key] : null;
  },

  /** Añade el botón a la cabecera de un bloque de código (lo llama Markdown.enhance) */
  addButton(header, lang) {
    if (!this.kindOf(lang) || header.querySelector(".preview-code-btn")) return;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "copy-code-btn preview-code-btn";
    button.dataset.action = "preview-code";
    button.innerHTML = `${Icons.eye}<span>${Markdown.escape(t("preview_btn"))}</span>`;
    const copy = header.querySelector(".copy-code-btn");
    header.insertBefore(button, copy);
  },

  /** Construye el documento combinando el bloque pulsado con el CSS/JS de la misma respuesta */
  openFromButton(button) {
    const block = button.closest(".code-block");
    if (!block) return;
    const code = block.querySelector("code");
    const lang = ((code.className || "").match(/language-([\w+#-]+)/) || [])[1] || "";
    const kind = this.kindOf(lang);
    if (!kind) return;
    const scope = block.parentElement || block;
    const siblings = { css: [], js: [] };
    $$(".code-block", scope).forEach((other) => {
      if (other === block) return;
      const otherCode = other.querySelector("code");
      const otherKind = this.kindOf(((otherCode.className || "").match(/language-([\w+#-]+)/) || [])[1]);
      if (otherKind === "css" || otherKind === "js") siblings[otherKind].push(otherCode.textContent);
    });
    const source = code.textContent;
    let html;
    if (kind === "html") html = this.fromHtml(source, siblings);
    else if (kind === "svg") html = this.wrap(`<div class="pv-center">${source}</div>`, ".pv-center{min-height:100vh;display:grid;place-items:center}svg{max-width:92vw;max-height:92vh;height:auto}");
    else if (kind === "css") html = this.wrap(this.cssDemo(), source);
    else html = this.wrap(`<div id="app"></div><p class="pv-note">${Markdown.escape(t("preview_js_note"))}</p>`, ".pv-note{font:13px system-ui;color:#8b929d;text-align:center;margin-top:40vh}", source);
    this.open(html, t(`preview_title_${kind}`));
  },

  /** HTML completo: añade el CSS/JS sueltos de la misma respuesta si no están ya incluidos */
  fromHtml(source, siblings) {
    let html = source.trim();
    if (!/<html[\s>]/i.test(html)) {
      html = `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head><body>${html}</body></html>`;
    }
    const css = siblings.css.filter((chunk) => !html.includes(chunk.trim().slice(0, 60))).join("\n\n");
    const js = siblings.js.filter((chunk) => !html.includes(chunk.trim().slice(0, 60))).join("\n;\n");
    if (css) html = this.insertBefore(html, /<\/head>/i, `<style>\n${css}\n</style>`);
    if (js) html = this.insertBefore(html, /<\/body>/i, `<script>\n${this.safeScript(js)}\n<\/script>`);
    return this.withConsole(html);
  },

  insertBefore(html, pattern, snippet) {
    const match = html.match(pattern);
    if (!match) return `${html}\n${snippet}`;
    return html.slice(0, match.index) + snippet + html.slice(match.index);
  },

  /** Evita que un "</script>" dentro del código cierre la etiqueta antes de tiempo */
  safeScript(js) {
    return String(js).replace(/<\/script/gi, "<\\/script");
  },

  wrap(body, css = "", js = "") {
    const doc = `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">`
      + `<style>body{margin:0;font-family:system-ui,-apple-system,sans-serif}${css}</style></head><body>${body}`
      + (js ? `<script>\n${this.safeScript(js)}\n<\/script>` : "")
      + "</body></html>";
    return this.withConsole(doc);
  },

  /** Página de muestra para ver cómo queda un CSS suelto */
  cssDemo() {
    return `<main class="container wrapper"><header class="header navbar"><h1 class="title">${Markdown.escape(t("preview_css_h1"))}</h1>`
      + `<nav><a href="#">Inicio</a> · <a href="#">Blog</a> · <a href="#">Contacto</a></nav></header>`
      + `<section class="card"><h2>${Markdown.escape(t("preview_css_h2"))}</h2><p>${Markdown.escape(t("preview_css_p"))}</p>`
      + `<button class="btn button primary">${Markdown.escape(t("preview_css_btn"))}</button> <input class="input" placeholder="${Markdown.escape(t("preview_css_input"))}"></section>`
      + "<ul class=\"list\"><li>Uno</li><li>Dos</li><li>Tres</li></ul></main>";
  },

  /** Inyecta un pequeño script que envía console.* y los errores a la consola de PedusGPT */
  withConsole(html) {
    const hook = "<script>(function(){function f(x){try{return typeof x==='object'&&x!==null?JSON.stringify(x):String(x)}catch(e){return String(x)}}"
      + "function s(l,a){try{parent.postMessage({type:'pedus-preview-console',level:l,text:Array.prototype.map.call(a,f).join(' ').slice(0,2000)},'*')}catch(e){}}"
      + "['log','info','warn','error','debug'].forEach(function(l){var o=console[l];console[l]=function(){s(l,arguments);if(o)o.apply(console,arguments)}});"
      + "window.addEventListener('error',function(e){s('error',[e.message+(e.lineno?' (línea '+e.lineno+')':'')])});"
      + "window.addEventListener('unhandledrejection',function(e){s('error',['Promise: '+f(e.reason)])});})();<\/script>";
    const head = html.match(/<head[^>]*>/i);
    if (head) return html.slice(0, head.index + head[0].length) + hook + html.slice(head.index + head[0].length);
    const doctype = html.match(/<!doctype[^>]*>/i);
    if (doctype) return html.slice(0, doctype.index + doctype[0].length) + hook + html.slice(doctype.index + doctype[0].length);
    return hook + html;
  },

  open(html, title) {
    this.currentHtml = html;
    this.currentTitle = title || t("preview_title_html");
    $("#preview-title-text").textContent = this.currentTitle;
    $("#preview-modal .modal").classList.remove("preview-fullscreen");
    this.clearConsole();
    Modal.open("preview-modal", { onClose: () => this.destroy() });
    this.setDevice(this.device);
    this.load(html);
  },

  /** Crea un iframe nuevo cada vez (así se reinicia todo el estado del código) */
  load(html) {
    const wrap = $("#preview-frame-wrap");
    wrap.innerHTML = "";
    const frame = document.createElement("iframe");
    frame.className = "preview-frame";
    frame.title = this.currentTitle;
    // allow-scripts SIN allow-same-origin: el código no puede tocar PedusGPT
    frame.setAttribute("sandbox", "allow-scripts allow-modals allow-forms allow-pointer-lock");
    frame.setAttribute("referrerpolicy", "no-referrer");
    frame.setAttribute("loading", "eager");
    this.pendingHtml = html;
    this.frame = frame;
    frame.src = "/preview";
    wrap.appendChild(frame);
  },

  destroy() {
    this.pendingHtml = "";
    this.frame = null;
    const wrap = $("#preview-frame-wrap");
    if (wrap) wrap.innerHTML = "";
  },

  setDevice(device) {
    this.device = ["desktop", "tablet", "mobile"].includes(device) ? device : "desktop";
    const wrap = $("#preview-frame-wrap");
    wrap.dataset.device = this.device;
    $$("#preview-modal [data-device]").forEach((button) => {
      const active = button.dataset.device === this.device;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", active ? "true" : "false");
    });
  },

  toggleConsole(force) {
    const panel = $("#preview-console");
    panel.hidden = typeof force === "boolean" ? !force : !panel.hidden;
    $("#preview-console-toggle").classList.toggle("active", !panel.hidden);
  },

  clearConsole() {
    this.consoleCount = 0;
    $("#preview-console-list").innerHTML = "";
    this.updateConsoleBadge(false);
  },

  log(level, text) {
    const list = $("#preview-console-list");
    if (!list || this.consoleCount > 300) return;
    this.consoleCount += 1;
    const row = document.createElement("div");
    row.className = `preview-log preview-log-${["warn", "error"].includes(level) ? level : "log"}`;
    row.textContent = text;
    list.appendChild(row);
    list.scrollTop = list.scrollHeight;
    this.updateConsoleBadge(level === "error");
  },

  updateConsoleBadge(hasError) {
    const badge = $("#preview-console-count");
    badge.textContent = this.consoleCount ? String(this.consoleCount) : "";
    badge.hidden = !this.consoleCount;
    if (hasError) {
      badge.classList.add("error");
      this.toggleConsole(true);
    } else if (!this.consoleCount) {
      badge.classList.remove("error");
    }
  },

  download() {
    try {
      // Se descarga sin el script de consola interno
      const clean = this.currentHtml.replace(/<script>\(function\(\)\{function f\(x\)[\s\S]*?<\/script>/, "");
      const blob = new Blob([clean], { type: "text/html;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "pedusgpt-preview.html";
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch (_) {
      toast(t("error_generic"), "error");
    }
  },
};

document.addEventListener("DOMContentLoaded", () => {
  try { Preview.init(); } catch (_) { /* sin vista previa */ }
});
