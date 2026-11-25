/* =========================================================================
   PedusGPT · PedusNotes
   Cuadernos de estudio: el alumno sube apuntes (PDF, TXT, MD, CSV), pega
   texto o añade páginas web, y la IA hace de profesor particular:
   resúmenes, tests interactivos, tarjetas de memoria, preguntas abiertas
   con corrección y un tutor que responde SOLO con sus fuentes.
   Disponible en el plan gratis con un límite diario moderado.
   ========================================================================= */

const PedusNotes = (() => {
  const EMOJIS = ["📒", "📘", "📗", "📕", "📙", "🧪", "🧬", "📐", "🌍", "🏛️", "🎨", "🎵", "💻", "⚽", "🧠", "✍️"];
  const TABS = [
    { id: "tutor", icon: "💬" },
    { id: "summary", icon: "📝" },
    { id: "quiz", icon: "✅" },
    { id: "flashcards", icon: "🃏" },
    { id: "questions", icon: "❓" },
  ];

  const state = {
    notebooks: [],
    usage: null,
    limits: null,
    current: null,        // { notebook, sources, outputs, tutor }
    selected: new Set(),  // fuentes marcadas para la IA
    tab: "tutor",
    busy: false,
    controller: null,
    quiz: null,           // { answers: [] }
    cards: null,          // { index, flipped, known:Set }
    loadToken: 0,
  };

  /* ------------------------------------------------------------------ */
  /* Utilidades                                                          */
  /* ------------------------------------------------------------------ */
  const body = () => $("#notes-body");
  const enabled = () => !(App.config && App.config.notes_enabled === false);

  /** Mensaje de error traducido (los del servidor vienen en español) */
  function notesError(error) {
    if (!error) return t("error_generic");
    const map = {
      notes_notebooks_limit: "notes_err_notebooks_limit", notes_sources_limit: "notes_err_sources_limit",
      notes_no_sources: "notes_err_no_sources", notes_disabled: "notes_err_disabled", pdf_no_text: "notes_err_pdf_no_text",
      invalid_url: "notes_err_invalid_url", blocked_url: "notes_err_blocked_url", url_unreachable: "notes_err_url_unreachable",
      url_timeout: "notes_err_url_timeout", unsupported_page: "notes_err_unsupported_page", source_empty: "notes_err_source_empty",
      ai_bad_output: "notes_err_ai", ai_error: "notes_err_ai", schema_outdated: "notes_err_schema", empty_file: "notes_err_source_empty",
      invalid_file_type: "notes_err_file_type", file_too_large: "file_too_big", not_found: "notes_err_not_found",
      too_many_requests: "rate_limit_general",
    };
    if (error.code === "rate_limit") {
      const limit = (state.usage && state.usage.limit) || (error.data && error.data.limit) || "";
      return t("notes_err_daily", { limit });
    }
    if (map[error.code]) return t(map[error.code], { limit: (error.data && error.data.limit) || "" });
    return errorMessage(error);
  }

  function setUsage(usage) {
    if (!usage) return;
    state.usage = usage;
    if (App.profile) App.profile.notes = { ...(App.profile.notes || {}), ...usage };
    renderUsage();
  }

  function renderUsage() {
    const pill = $("#notes-usage");
    if (!pill) return;
    const usage = state.usage || (App.profile && App.profile.notes);
    if (!usage) { pill.hidden = true; return; }
    pill.hidden = false;
    if (usage.unlimited) {
      pill.textContent = t("notes_usage_unlimited");
      pill.classList.remove("empty");
      return;
    }
    pill.textContent = t("notes_usage", { left: usage.remaining ?? 0, limit: usage.limit ?? 0 });
    pill.classList.toggle("empty", (usage.remaining ?? 0) <= 0);
    pill.title = t("notes_usage_hint");
  }

  function relDate(iso) {
    try { return formatDate(iso, { day: "numeric", month: "short" }); } catch (_) { return ""; }
  }

  function kindIcon(kind) {
    return { file: "📄", text: "✍️", url: "🌐" }[kind] || "📄";
  }

  function setHash(id) {
    const target = id ? `#/notes/${id}` : "#/notes";
    if (location.hash !== target) history.replaceState(null, "", target);
  }

  function spinnerBlock(text) {
    return h("div", { class: "notes-loading" }, h("span", { class: "notes-spinner", "aria-hidden": "true" }), h("span", { text }));
  }

  /* ------------------------------------------------------------------ */
  /* Navegación                                                          */
  /* ------------------------------------------------------------------ */
  function renderAccess() {
    const button = $("#pedusnotes-btn");
    if (button) button.hidden = !enabled();
    renderUsage();
  }

  async function open(notebookId) {
    if (!enabled()) { toast(t("notes_err_disabled"), "warning"); return; }
    App.showSection("notes");
    if (typeof Sidebar !== "undefined") Sidebar.closeMobile();
    renderAccess();
    const fromHash = (location.hash.match(/^#\/notes\/([0-9a-f-]{36})$/) || [])[1];
    const id = notebookId || fromHash;
    if (id) await openNotebook(id);
    else await showHome();
  }

  function reset() {
    if (state.controller) state.controller.abort();
    state.notebooks = [];
    state.current = null;
    state.selected = new Set();
    state.usage = null;
    state.busy = false;
    state.quiz = null;
    state.cards = null;
    if (body()) body().innerHTML = "";
  }

  /* ------------------------------------------------------------------ */
  /* Portada: lista de cuadernos                                          */
  /* ------------------------------------------------------------------ */
  async function showHome() {
    if (state.controller) state.controller.abort();
    state.current = null;
    setHash(null);
    $("#notes-back-btn").hidden = true;
    $("#notes-title").textContent = "PedusNotes";
    const token = ++state.loadToken;
    body().innerHTML = "";
    body().appendChild(spinnerBlock(t("loading")));
    try {
      const data = await api("/notes");
      if (token !== state.loadToken) return;
      state.notebooks = data.notebooks || [];
      state.limits = data.limits || state.limits;
      setUsage(data.usage);
      renderHome();
    } catch (error) {
      if (token !== state.loadToken) return;
      body().innerHTML = "";
      body().appendChild(h("div", { class: "notes-empty" },
        h("div", { class: "notes-empty-icon", text: "⚠️" }),
        h("p", { text: notesError(error) }),
        h("button", { class: "btn btn-secondary", type: "button", onclick: () => showHome(), text: t("retry") })));
    }
  }

  function renderHome() {
    const root = body();
    root.innerHTML = "";
    const limit = (state.limits && state.limits.notebooks) || 10;
    const hero = h("div", { class: "notes-hero" },
      h("div", { class: "notes-hero-icon", "aria-hidden": "true", text: "📚" }),
      h("div", { class: "notes-hero-text" },
        h("h1", { text: t("notes_hero_title") }),
        h("p", { text: t("notes_hero_text") })),
      h("button", {
        class: "btn btn-primary notes-new-btn", type: "button",
        onclick: () => createNotebook(),
        disabled: state.notebooks.length >= limit,
      }, "＋ ", t("notes_new")));
    root.appendChild(hero);

    const features = h("div", { class: "notes-features" },
      ...[["📝", "notes_feat_summary"], ["✅", "notes_feat_quiz"], ["🃏", "notes_feat_cards"], ["💬", "notes_feat_tutor"]]
        .map(([icon, key]) => h("div", { class: "notes-feature" }, h("span", { text: icon }), h("span", { text: t(key) }))));
    root.appendChild(features);

    const head = h("div", { class: "notes-section-head" },
      h("h3", { text: t("notes_my_notebooks") }),
      h("span", { class: "muted small", text: t("notes_count", { n: state.notebooks.length, max: limit }) }));
    root.appendChild(head);

    if (!state.notebooks.length) {
      root.appendChild(h("div", { class: "notes-empty" },
        h("div", { class: "notes-empty-icon", text: "🗂️" }),
        h("p", { text: t("notes_empty") })));
      return;
    }
    const grid = h("div", { class: "notes-grid" });
    state.notebooks.forEach((nb) => {
      const card = h("div", { class: "notes-card", role: "button", tabindex: "0" },
        h("div", { class: "notes-card-emoji", text: nb.emoji || "📒" }),
        h("div", { class: "notes-card-title", text: nb.title || t("notes_untitled") }),
        h("div", { class: "notes-card-meta", text: `${t("notes_sources_n", { n: nb.source_count ?? 0 })} · ${relDate(nb.updated_at || nb.created_at)}` }));
      const menu = h("button", { class: "icon-btn notes-card-menu", type: "button", html: Icons.more, title: t("more") });
      menu.addEventListener("click", (event) => { event.stopPropagation(); notebookMenu(menu, nb); });
      card.appendChild(menu);
      card.addEventListener("click", () => openNotebook(nb.id));
      card.addEventListener("keydown", (event) => { if (event.key === "Enter") openNotebook(nb.id); });
      grid.appendChild(card);
    });
    root.appendChild(grid);
  }

  function notebookMenu(anchor, nb) {
    const list = h("div", { class: "notes-menu" },
      h("button", { class: "menu-item", type: "button", onclick: () => { Popover.close(); renameNotebook(nb); } }, h("span", { html: Icons.edit }), t("rename")),
      h("button", { class: "menu-item danger", type: "button", onclick: () => { Popover.close(); deleteNotebook(nb); } }, h("span", { html: Icons.trash }), t("delete")));
    Popover.open(anchor, list);
  }

  async function createNotebook() {
    const title = await dialog({ title: t("notes_new"), input: true, placeholder: t("notes_title_placeholder"), maxLength: 80, confirmText: t("notes_create"), icon: "📒" });
    if (!title) return;
    try {
      const emoji = EMOJIS[Math.floor(Math.random() * EMOJIS.length)];
      const nb = await api("/notes", { method: "POST", body: { title, emoji } });
      await openNotebook(nb.id);
    } catch (error) {
      toast(notesError(error), "error", 6000);
    }
  }

  async function renameNotebook(nb) {
    const title = await dialog({ title: t("rename"), input: true, value: nb.title || "", maxLength: 80, icon: nb.emoji || "📒" });
    if (!title || title === nb.title) return;
    try {
      const updated = await api(`/notes/${nb.id}`, { method: "PATCH", body: { title } });
      nb.title = updated.title;
      if (state.current && state.current.notebook.id === nb.id) {
        state.current.notebook.title = updated.title;
        $("#notes-title").textContent = updated.title;
      } else {
        renderHome();
      }
    } catch (error) {
      toast(notesError(error), "error");
    }
  }

  async function deleteNotebook(nb) {
    const ok = await dialog({ title: t("notes_delete_title"), text: t("notes_delete_text", { title: nb.title }), confirmText: t("delete"), danger: true, icon: "🗑️" });
    if (!ok) return;
    try {
      await api(`/notes/${nb.id}`, { method: "DELETE" });
      toast(t("notes_deleted"), "success");
      await showHome();
    } catch (error) {
      toast(notesError(error), "error");
    }
  }

  /* ------------------------------------------------------------------ */
  /* Cuaderno abierto                                                    */
  /* ------------------------------------------------------------------ */
  async function openNotebook(id) {
    if (state.controller) state.controller.abort();
    const token = ++state.loadToken;
    setHash(id);
    $("#notes-back-btn").hidden = false;
    body().innerHTML = "";
    body().appendChild(spinnerBlock(t("loading")));
    try {
      const data = await api(`/notes/${id}`);
      if (token !== state.loadToken) return;
      state.current = { notebook: data.notebook, sources: data.sources || [], outputs: data.outputs || {}, tutor: data.tutor || [] };
      state.limits = data.limits || state.limits;
      state.selected = new Set(state.current.sources.map((s) => s.id));
      state.quiz = null;
      state.cards = null;
      if (!state.current.sources.length) state.tab = "tutor";
      setUsage(data.usage);
      renderNotebook();
    } catch (error) {
      if (token !== state.loadToken) return;
      toast(notesError(error), "error");
      await showHome();
    }
  }

  function renderNotebook() {
    const { notebook } = state.current;
    $("#notes-title").textContent = `${notebook.emoji || "📒"} ${notebook.title || t("notes_untitled")}`;
    const root = body();
    root.innerHTML = "";
    const layout = h("div", { class: "notes-layout" });
    layout.append(renderSourcesPanel(), renderStudio());
    root.appendChild(layout);
  }

  /* ---------------- Panel de fuentes ---------------- */
  function renderSourcesPanel() {
    const { sources } = state.current;
    const max = (state.limits && state.limits.sources) || 8;
    const panel = h("aside", { class: "notes-sources", id: "notes-sources" });
    panel.appendChild(h("div", { class: "notes-panel-head" },
      h("h3", { text: t("notes_sources") }),
      h("span", { class: "muted small", text: `${sources.length}/${max}` })));
    panel.appendChild(h("button", {
      class: "btn btn-secondary notes-add-btn", type: "button", disabled: sources.length >= max,
      onclick: () => openAddSource(),
    }, "＋ ", t("notes_add_source")));

    if (!sources.length) {
      panel.appendChild(h("div", { class: "notes-sources-empty" },
        h("p", { text: t("notes_sources_empty") }),
        h("ul", {}, h("li", { text: t("notes_src_hint_file") }), h("li", { text: t("notes_src_hint_text") }), h("li", { text: t("notes_src_hint_url") }))));
      return panel;
    }
    if (sources.length > 1) {
      const allOn = state.selected.size === sources.length;
      panel.appendChild(h("label", { class: "notes-select-all" },
        h("input", { type: "checkbox", checked: allOn, onchange: (event) => {
          state.selected = event.target.checked ? new Set(sources.map((s) => s.id)) : new Set();
          renderNotebook();
        } }),
        h("span", { text: t("notes_select_all") })));
    }
    const list = h("div", { class: "notes-source-list" });
    sources.forEach((source) => {
      const row = h("div", { class: `notes-source${state.selected.has(source.id) ? " on" : ""}` });
      const check = h("input", { type: "checkbox", checked: state.selected.has(source.id), "aria-label": t("notes_use_source") });
      check.addEventListener("change", () => {
        if (check.checked) state.selected.add(source.id);
        else state.selected.delete(source.id);
        row.classList.toggle("on", check.checked);
      });
      const info = h("button", { class: "notes-source-info", type: "button", onclick: () => viewSource(source) },
        h("span", { class: "notes-source-icon", text: kindIcon(source.kind) }),
        h("span", { class: "notes-source-text" },
          h("span", { class: "notes-source-title", text: source.title || t("notes_untitled") }),
          h("span", { class: "notes-source-meta", text: `${t(`notes_kind_${source.kind}`)} · ${t("notes_chars", { n: Number(source.chars || 0).toLocaleString(I18n.locale()) })}` })));
      const del = h("button", { class: "icon-btn notes-source-del", type: "button", html: Icons.trash, title: t("delete"), onclick: () => deleteSource(source) });
      row.append(check, info, del);
      list.appendChild(row);
    });
    panel.appendChild(list);
    panel.appendChild(h("p", { class: "notes-private", text: t("notes_private") }));
    return panel;
  }

  function selectedIds() {
    return state.current.sources.filter((s) => state.selected.has(s.id)).map((s) => s.id);
  }

  async function viewSource(source) {
    const modal = ensureModal();
    $("#notes-modal-title").textContent = `${kindIcon(source.kind)} ${source.title || ""}`;
    const content = $("#notes-modal-body");
    content.innerHTML = "";
    content.appendChild(spinnerBlock(t("loading")));
    Modal.open(modal.id);
    try {
      const data = await api(`/notes/${state.current.notebook.id}/sources/${source.id}`);
      content.innerHTML = "";
      if (data.url) content.appendChild(h("a", { class: "notes-source-link", href: data.url, target: "_blank", rel: "noopener noreferrer", text: data.url }));
      content.appendChild(h("pre", { class: "notes-source-content", text: data.content || "" }));
    } catch (error) {
      content.innerHTML = "";
      content.appendChild(h("p", { class: "muted", text: notesError(error) }));
    }
  }

  async function deleteSource(source) {
    const ok = await dialog({ title: t("notes_delete_source"), text: source.title, confirmText: t("delete"), danger: true, icon: "🗑️" });
    if (!ok) return;
    try {
      await api(`/notes/${state.current.notebook.id}/sources/${source.id}`, { method: "DELETE" });
      state.current.sources = state.current.sources.filter((s) => s.id !== source.id);
      state.selected.delete(source.id);
      renderNotebook();
    } catch (error) {
      toast(notesError(error), "error");
    }
  }

  /* ---------------- Modal reutilizable (añadir fuente / ver fuente) ---------------- */
  function ensureModal() {
    let overlay = document.getElementById("notes-modal");
    if (overlay) return overlay;
    overlay = h("div", { id: "notes-modal", class: "modal-overlay", role: "dialog", "aria-modal": "true", "aria-labelledby": "notes-modal-title", hidden: true },
      h("div", { class: "modal modal-lg notes-modal" },
        h("header", { class: "modal-header" },
          h("h2", { id: "notes-modal-title" }),
          h("button", { class: "icon-btn", type: "button", "data-close": "", html: Icons.x, title: t("close") })),
        h("div", { class: "modal-body", id: "notes-modal-body" })));
    document.body.appendChild(overlay);
    return overlay;
  }

  function openAddSource(initial = "file") {
    const modal = ensureModal();
    $("#notes-modal-title").textContent = t("notes_add_source");
    const content = $("#notes-modal-body");
    content.innerHTML = "";
    const tabs = h("div", { class: "notes-src-tabs", role: "tablist" });
    const pane = h("div", { class: "notes-src-pane" });
    const maxMb = (state.limits && state.limits.max_upload_mb) || 10;
    const show = (kind) => {
      $$("button", tabs).forEach((b) => b.classList.toggle("active", b.dataset.kind === kind));
      pane.innerHTML = "";
      if (kind === "file") {
        const input = h("input", { type: "file", accept: ".pdf,.txt,.md,.csv,application/pdf,text/plain,text/markdown,text/csv", hidden: true });
        const drop = h("label", { class: "notes-drop", tabindex: "0" },
          h("span", { class: "notes-drop-icon", text: "📄" }),
          h("strong", { text: t("notes_drop_title") }),
          h("span", { class: "muted small", text: t("notes_drop_hint", { mb: maxMb }) }),
          input);
        input.addEventListener("change", () => { if (input.files[0]) uploadFile(input.files[0]); });
        drop.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); input.click(); } });
        ["dragenter", "dragover"].forEach((name) => drop.addEventListener(name, (event) => { event.preventDefault(); drop.classList.add("over"); }));
        ["dragleave", "drop"].forEach((name) => drop.addEventListener(name, () => drop.classList.remove("over")));
        drop.addEventListener("drop", (event) => {
          event.preventDefault();
          const file = event.dataTransfer && event.dataTransfer.files[0];
          if (file) uploadFile(file);
        });
        pane.appendChild(drop);
      } else if (kind === "text") {
        const title = h("input", { class: "input", type: "text", maxlength: "200", placeholder: t("notes_text_title") });
        const area = h("textarea", { class: "input notes-textarea", rows: "10", maxlength: "200000", placeholder: t("notes_text_placeholder") });
        const counter = h("span", { class: "muted small", text: "0" });
        area.addEventListener("input", () => { counter.textContent = area.value.length.toLocaleString(I18n.locale()); });
        const save = h("button", { class: "btn btn-primary", type: "button", text: t("notes_add") });
        save.addEventListener("click", () => {
          if (area.value.trim().length < 20) { toast(t("notes_text_short"), "warning"); return; }
          addSource("text", { title: title.value.trim(), content: area.value }, save);
        });
        pane.append(title, area, h("div", { class: "notes-row-end" }, counter, save));
        setTimeout(() => area.focus(), 60);
      } else {
        const url = h("input", { class: "input", type: "url", maxlength: "2000", placeholder: "https://es.wikipedia.org/wiki/Fotosíntesis" });
        const save = h("button", { class: "btn btn-primary", type: "button", text: t("notes_add") });
        const submit = () => {
          const value = url.value.trim();
          if (!/^https?:\/\/\S+\.\S+/i.test(value) && !/^[\w-]+(\.[\w-]+)+/.test(value)) { toast(t("notes_err_invalid_url"), "warning"); return; }
          addSource("url", { url: /^https?:\/\//i.test(value) ? value : `https://${value}` }, save);
        };
        save.addEventListener("click", submit);
        url.addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); submit(); } });
        pane.append(h("p", { class: "muted small", text: t("notes_url_hint") }), url, h("div", { class: "notes-row-end" }, save));
        setTimeout(() => url.focus(), 60);
      }
    };
    [["file", "📄", "notes_tab_file"], ["text", "✍️", "notes_tab_text"], ["url", "🌐", "notes_tab_url"]].forEach(([kind, icon, key]) => {
      tabs.appendChild(h("button", { type: "button", role: "tab", "data-kind": kind, onclick: () => show(kind) }, `${icon} `, t(key)));
    });
    content.append(tabs, pane);
    show(initial);
    Modal.open(modal.id);
  }

  function sourceAdded(source) {
    state.current.sources.push(source);
    state.selected.add(source.id);
    Modal.close("notes-modal");
    toast(t("notes_source_added"), "success");
    renderNotebook();
  }

  async function addSource(kind, payload, button) {
    if (button) { button.disabled = true; button.textContent = t("notes_adding"); }
    try {
      const source = await api(`/notes/${state.current.notebook.id}/sources/${kind}`, { method: "POST", body: payload });
      sourceAdded(source);
    } catch (error) {
      toast(notesError(error), "error", 6000);
      if (button) { button.disabled = false; button.textContent = t("notes_add"); }
    }
  }

  async function uploadFile(file) {
    const maxMb = (state.limits && state.limits.max_upload_mb) || 10;
    if (file.size > maxMb * 1024 * 1024) { toast(t("file_too_big"), "error"); return; }
    const pane = $("#notes-modal-body .notes-src-pane");
    if (pane) { pane.innerHTML = ""; pane.appendChild(spinnerBlock(t("notes_reading_file", { name: file.name }))); }
    const form = new FormData();
    form.append("file", file);
    try {
      const source = await api(`/notes/${state.current.notebook.id}/sources/file`, { method: "POST", formData: form });
      sourceAdded(source);
    } catch (error) {
      toast(notesError(error), "error", 6000);
      openAddSource("file");
    }
  }

  /* ---------------- Estudio: pestañas ---------------- */
  function renderStudio() {
    const studio = h("section", { class: "notes-studio" });
    const tabs = h("div", { class: "notes-tabs", role: "tablist" });
    TABS.forEach((tab) => {
      tabs.appendChild(h("button", {
        type: "button", role: "tab", class: `notes-tab${state.tab === tab.id ? " active" : ""}`,
        "aria-selected": state.tab === tab.id ? "true" : "false",
        onclick: () => { if (state.busy) return; state.tab = tab.id; renderNotebook(); },
      }, h("span", { "aria-hidden": "true", text: tab.icon }), h("span", { text: t(`notes_tab_${tab.id}`) })));
    });
    studio.appendChild(tabs);
    const panel = h("div", { class: "notes-panel", id: "notes-panel" });
    studio.appendChild(panel);
    if (!state.current.sources.length) {
      panel.appendChild(h("div", { class: "notes-empty" },
        h("div", { class: "notes-empty-icon", text: "👈" }),
        h("p", { text: t("notes_need_sources") }),
        h("button", { class: "btn btn-primary", type: "button", onclick: () => openAddSource(), text: t("notes_add_source") })));
      return studio;
    }
    if (state.tab === "tutor") renderTutor(panel);
    else renderGenerator(panel, state.tab);
    return studio;
  }

  /* ---------------- Generadores (resumen, test, tarjetas, preguntas) ---------------- */
  function optionSelect(id, options, value) {
    const select = h("select", { class: "input notes-select", id });
    options.forEach(([val, key]) => select.appendChild(h("option", { value: String(val), selected: String(val) === String(value), text: t(key) })));
    return select;
  }

  function renderGenerator(panel, kind) {
    const output = state.current.outputs[kind];
    const controls = h("div", { class: "notes-controls" });
    if (kind === "summary") {
      controls.appendChild(h("label", {}, h("span", { text: t("notes_length") }),
        optionSelect("notes-length", [["short", "notes_len_short"], ["medium", "notes_len_medium"], ["long", "notes_len_long"]], "medium")));
    } else {
      const counts = kind === "flashcards" ? [8, 12, 16, 24] : kind === "quiz" ? [5, 8, 10, 15] : [4, 6, 8, 10];
      controls.appendChild(h("label", {}, h("span", { text: t("notes_count_label") }),
        optionSelect("notes-count", counts.map((n) => [n, `notes_n_${n}`]), counts[1])));
      controls.appendChild(h("label", {}, h("span", { text: t("notes_difficulty") }),
        optionSelect("notes-difficulty", [["easy", "notes_diff_easy"], ["medium", "notes_diff_medium"], ["hard", "notes_diff_hard"]], "medium")));
    }
    const generate = h("button", { class: "btn btn-primary notes-generate", type: "button" },
      h("span", { html: Icons.sparkles }), output ? t("notes_regenerate") : t(`notes_generate_${kind}`));
    generate.addEventListener("click", () => runGenerate(kind, generate));
    controls.appendChild(generate);
    panel.appendChild(controls);

    const result = h("div", { class: "notes-result", id: "notes-result" });
    panel.appendChild(result);
    if (!output) {
      result.appendChild(h("div", { class: "notes-empty small" },
        h("div", { class: "notes-empty-icon", text: TABS.find((tab) => tab.id === kind).icon }),
        h("p", { text: t(`notes_intro_${kind}`) })));
      return;
    }
    renderOutput(result, kind, output);
  }

  async function runGenerate(kind, button) {
    if (state.busy) return;
    const ids = selectedIds();
    if (!ids.length) { toast(t("notes_select_some"), "warning"); return; }
    const count = Number(($("#notes-count") || {}).value || 8);
    const payload = {
      kind,
      source_ids: ids,
      length: ($("#notes-length") || {}).value || "medium",
      difficulty: ($("#notes-difficulty") || {}).value || "medium",
      count: Math.min(24, Math.max(3, count)),
    };
    state.busy = true;
    button.disabled = true;
    const result = $("#notes-result");
    result.innerHTML = "";
    result.appendChild(spinnerBlock(t(`notes_working_${kind}`)));
    try {
      const data = await api(`/notes/${state.current.notebook.id}/generate`, { method: "POST", body: payload });
      state.current.outputs[kind] = data.output;
      setUsage(data.usage);
      if (kind === "quiz") state.quiz = null;
      if (kind === "flashcards") state.cards = null;
      state.busy = false;
      renderNotebook();
    } catch (error) {
      state.busy = false;
      button.disabled = false;
      result.innerHTML = "";
      result.appendChild(h("div", { class: "notes-empty small" }, h("div", { class: "notes-empty-icon", text: "⚠️" }), h("p", { text: notesError(error) })));
    }
  }

  function sourcesLine(data) {
    const names = (data.sources || []).map((s) => s.title).filter(Boolean);
    if (!names.length) return null;
    return h("p", { class: "notes-based-on", text: `${t("notes_based_on")}: ${names.join(" · ")}` });
  }

  function renderOutput(container, kind, output) {
    const data = output.data || {};
    const meta = h("div", { class: "notes-output-meta" },
      h("span", { class: "muted small", text: `${t("notes_generated")} ${relDate(output.created_at)}` }));
    if (kind === "summary") {
      const copy = h("button", { class: "btn btn-ghost btn-sm", type: "button" }, h("span", { html: Icons.copy }), t("copy"));
      copy.addEventListener("click", async () => { if (await copyToClipboard(data.markdown || "")) toast(t("copied"), "success", 2000); });
      meta.appendChild(copy);
    }
    container.appendChild(meta);
    const line = sourcesLine(data);
    if (line) container.appendChild(line);
    if (kind === "summary") renderSummary(container, data);
    else if (kind === "quiz") renderQuiz(container, data);
    else if (kind === "flashcards") renderCards(container, data);
    else renderQuestions(container, data);
  }

  function renderSummary(container, data) {
    const box = h("div", { class: "notes-summary markdown-body" });
    Markdown.render(box, data.markdown || "");
    container.appendChild(box);
  }

  /* Test interactivo con corrección inmediata y nota final */
  function renderQuiz(container, data) {
    const questions = data.questions || [];
    if (!state.quiz || state.quiz.total !== questions.length) state.quiz = { answers: new Array(questions.length).fill(null), total: questions.length };
    const quiz = state.quiz;
    const score = h("div", { class: "notes-quiz-score" });
    const updateScore = () => {
      const answered = quiz.answers.filter((a) => a !== null).length;
      const right = quiz.answers.filter((a, i) => a !== null && a === questions[i].answer).length;
      score.innerHTML = "";
      score.append(h("strong", { text: t("notes_quiz_score", { right, total: questions.length }) }),
        h("span", { class: "muted small", text: t("notes_quiz_answered", { n: answered, total: questions.length }) }));
      if (answered === questions.length && questions.length) {
        const grade = Math.round((right / questions.length) * 100) / 10;
        const emoji = grade >= 9 ? "🏆" : grade >= 7 ? "🎉" : grade >= 5 ? "👍" : "📚";
        score.appendChild(h("span", { class: "notes-grade", text: `${emoji} ${grade.toLocaleString(I18n.locale())}/10` }));
        const again = h("button", { class: "btn btn-secondary btn-sm", type: "button", text: t("notes_quiz_retry") });
        again.addEventListener("click", () => { state.quiz = null; renderNotebook(); });
        score.appendChild(again);
      }
    };
    const list = h("ol", { class: "notes-quiz" });
    questions.forEach((question, index) => {
      const item = h("li", { class: "notes-q" });
      item.appendChild(h("div", { class: "notes-q-text", text: question.q }));
      const options = h("div", { class: "notes-q-options" });
      const feedback = h("div", { class: "notes-q-feedback", hidden: true });
      const paint = () => {
        const chosen = quiz.answers[index];
        $$("button", options).forEach((button, optIndex) => {
          button.disabled = chosen !== null;
          button.classList.toggle("correct", chosen !== null && optIndex === question.answer);
          button.classList.toggle("wrong", chosen !== null && optIndex === chosen && chosen !== question.answer);
        });
        if (chosen !== null) {
          feedback.hidden = false;
          feedback.innerHTML = "";
          feedback.className = `notes-q-feedback ${chosen === question.answer ? "ok" : "ko"}`;
          feedback.append(h("strong", { text: chosen === question.answer ? t("notes_correct") : t("notes_incorrect") }), " ", question.explanation || "");
          if (question.source) feedback.appendChild(h("span", { class: "notes-q-src", text: ` (${question.source})` }));
        }
      };
      (question.options || []).forEach((option, optIndex) => {
        const button = h("button", { type: "button", class: "notes-q-option" },
          h("span", { class: "notes-q-letter", text: "ABCD"[optIndex] || "•" }), h("span", { text: option }));
        button.addEventListener("click", () => { quiz.answers[index] = optIndex; paint(); updateScore(); });
        options.appendChild(button);
      });
      item.append(options, feedback);
      list.appendChild(item);
      paint();
    });
    container.append(score, list);
    updateScore();
  }

  /* Tarjetas de memoria que se voltean */
  function renderCards(container, data) {
    const cards = data.cards || [];
    if (!cards.length) return;
    if (!state.cards || state.cards.total !== cards.length) state.cards = { index: 0, flipped: false, known: new Set(), order: cards.map((_, i) => i), total: cards.length };
    const deck = state.cards;
    const wrap = h("div", { class: "notes-cards" });
    const progress = h("div", { class: "notes-cards-progress" });
    const card = h("button", { type: "button", class: "notes-flashcard", "aria-live": "polite" });
    const inner = h("div", { class: "notes-flashcard-inner" });
    const front = h("div", { class: "notes-flashcard-face front" });
    const back = h("div", { class: "notes-flashcard-face back" });
    inner.append(front, back);
    card.appendChild(inner);
    const draw = () => {
      const current = cards[deck.order[deck.index]];
      front.innerHTML = "";
      back.innerHTML = "";
      front.append(h("span", { class: "notes-flashcard-label", text: t("notes_card_front") }), h("div", { class: "notes-flashcard-text", text: current.front }));
      back.append(h("span", { class: "notes-flashcard-label", text: t("notes_card_back") }), h("div", { class: "notes-flashcard-text", text: current.back }));
      card.classList.toggle("flipped", deck.flipped);
      progress.innerHTML = "";
      progress.append(h("span", { text: `${deck.index + 1} / ${cards.length}` }),
        h("span", { class: "muted small", text: t("notes_cards_known", { n: deck.known.size, total: cards.length }) }));
      const bar = h("div", { class: "notes-bar" }, h("i", { style: `width:${Math.round((deck.known.size / cards.length) * 100)}%` }));
      progress.appendChild(bar);
    };
    const move = (delta) => { deck.index = (deck.index + delta + cards.length) % cards.length; deck.flipped = false; draw(); };
    card.addEventListener("click", () => { deck.flipped = !deck.flipped; card.classList.toggle("flipped", deck.flipped); });
    const controls = h("div", { class: "notes-cards-controls" },
      h("button", { class: "btn btn-secondary btn-sm", type: "button", onclick: () => move(-1), text: "←" }),
      h("button", { class: "btn btn-secondary btn-sm", type: "button", onclick: () => { deck.known.delete(deck.order[deck.index]); move(1); }, text: `🔁 ${t("notes_card_again")}` }),
      h("button", { class: "btn btn-primary btn-sm", type: "button", onclick: () => { deck.known.add(deck.order[deck.index]); move(1); }, text: `✓ ${t("notes_card_known")}` }),
      h("button", { class: "btn btn-secondary btn-sm", type: "button", onclick: () => move(1), text: "→" }),
      h("button", { class: "btn btn-ghost btn-sm", type: "button", onclick: () => {
        deck.order.sort(() => Math.random() - 0.5); deck.index = 0; deck.flipped = false; draw();
      }, text: `🔀 ${t("notes_card_shuffle")}` }));
    wrap.append(progress, card, controls, h("p", { class: "muted small notes-center", text: t("notes_card_hint") }));
    // Teclado: espacio voltea, flechas cambian de tarjeta
    card.addEventListener("keydown", (event) => {
      if (event.key === "ArrowRight") { event.preventDefault(); move(1); }
      if (event.key === "ArrowLeft") { event.preventDefault(); move(-1); }
    });
    container.appendChild(wrap);
    draw();
  }

  /* Preguntas abiertas: el alumno responde y la IA corrige */
  function renderQuestions(container, data) {
    const list = h("ol", { class: "notes-open" });
    (data.questions || []).forEach((question) => {
      const item = h("li", { class: "notes-open-q" });
      item.appendChild(h("div", { class: "notes-q-text", text: question.q }));
      const area = h("textarea", { class: "input notes-answer", rows: "3", maxlength: "3000", placeholder: t("notes_your_answer") });
      const result = h("div", { class: "notes-grade-box", hidden: true });
      const hint = h("div", { class: "notes-hint", hidden: true, text: `💡 ${question.hint || ""}` });
      const answer = h("div", { class: "notes-model-answer", hidden: true });
      answer.append(h("strong", { text: `${t("notes_model_answer")}: ` }), question.answer || "");
      const gradeBtn = h("button", { class: "btn btn-primary btn-sm", type: "button", text: t("notes_grade") });
      gradeBtn.addEventListener("click", async () => {
        if (!area.value.trim()) { area.focus(); return; }
        gradeBtn.disabled = true;
        gradeBtn.textContent = t("notes_grading");
        try {
          const res = await api(`/notes/${state.current.notebook.id}/grade`, {
            method: "POST", body: { question: question.q, expected: question.answer || "", answer: area.value.trim() },
          });
          setUsage(res.usage);
          const r = res.result || {};
          const scoreValue = Number(r.score) || 0;
          result.hidden = false;
          result.innerHTML = "";
          result.className = `notes-grade-box ${scoreValue >= 7 ? "ok" : scoreValue >= 5 ? "mid" : "ko"}`;
          result.append(h("div", { class: "notes-grade-score", text: `${scoreValue}/10` }));
          const detail = h("div", { class: "notes-grade-detail" });
          if (r.good) detail.appendChild(h("p", {}, h("strong", { text: "✓ " }), r.good));
          if (r.missing) detail.appendChild(h("p", {}, h("strong", { text: "✗ " }), r.missing));
          if (r.tip) detail.appendChild(h("p", { class: "muted" }, h("strong", { text: "💡 " }), r.tip));
          result.appendChild(detail);
        } catch (error) {
          toast(notesError(error), "error");
        } finally {
          gradeBtn.disabled = false;
          gradeBtn.textContent = t("notes_grade");
        }
      });
      const actions = h("div", { class: "notes-open-actions" },
        question.hint ? h("button", { class: "btn btn-ghost btn-sm", type: "button", onclick: () => { hint.hidden = !hint.hidden; }, text: t("notes_show_hint") }) : null,
        h("button", { class: "btn btn-ghost btn-sm", type: "button", onclick: () => { answer.hidden = !answer.hidden; }, text: t("notes_show_answer") }),
        gradeBtn);
      item.append(area, actions, hint, result, answer);
      list.appendChild(item);
    });
    container.appendChild(list);
  }

  /* ---------------- Tutor (chat con streaming solo sobre las fuentes) ---------------- */
  function renderTutor(panel) {
    const log = h("div", { class: "notes-chat", id: "notes-chat", role: "log", "aria-live": "polite" });
    const messages = state.current.tutor || [];
    if (!messages.length) {
      const intro = h("div", { class: "notes-chat-intro" },
        h("div", { class: "notes-empty-icon", text: "🧑‍🏫" }),
        h("p", { text: t("notes_tutor_intro") }));
      const chips = h("div", { class: "notes-chips" });
      ["notes_tutor_s1", "notes_tutor_s2", "notes_tutor_s3", "notes_tutor_s4"].forEach((key) => {
        chips.appendChild(h("button", { class: "notes-chip", type: "button", onclick: () => sendTutor(t(key)), text: t(key) }));
      });
      intro.appendChild(chips);
      log.appendChild(intro);
    } else {
      messages.forEach((m) => log.appendChild(tutorBubble(m.role, m.content)));
    }
    const input = h("textarea", { class: "input notes-chat-input", id: "notes-chat-input", rows: "1", maxlength: "4000", placeholder: t("notes_tutor_placeholder") });
    const send = h("button", { class: "icon-btn notes-chat-send", type: "button", id: "notes-chat-send", html: Icons.send, title: t("send") });
    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); send.click(); }
    });
    input.addEventListener("input", () => { input.style.height = "auto"; input.style.height = `${Math.min(160, input.scrollHeight)}px`; });
    send.addEventListener("click", () => {
      if (state.busy && state.controller) { state.controller.abort(); return; }
      const text = input.value.trim();
      if (!text) return;
      input.value = "";
      input.style.height = "auto";
      sendTutor(text);
    });
    const bar = h("div", { class: "notes-chat-bar" }, input, send);
    const footer = h("div", { class: "notes-chat-footer" },
      h("span", { class: "muted small", text: t("notes_tutor_only_sources") }),
      messages.length ? h("button", { class: "btn btn-ghost btn-sm", type: "button", onclick: () => clearTutor(), text: t("notes_tutor_clear") }) : null);
    panel.append(log, bar, footer);
    requestAnimationFrame(() => { log.scrollTop = log.scrollHeight; });
  }

  function tutorBubble(role, content) {
    const row = h("div", { class: `notes-msg ${role === "user" ? "user" : "ai"}` });
    const bubble = h("div", { class: "notes-bubble markdown-body" });
    if (role === "user") bubble.textContent = content;
    else Markdown.render(bubble, content || "");
    row.appendChild(bubble);
    return row;
  }

  function setSending(on) {
    state.busy = on;
    const send = $("#notes-chat-send");
    if (send) {
      send.innerHTML = on ? Icons.stop : Icons.send;
      send.classList.toggle("stop", on);
      send.title = on ? t("stop") : t("send");
    }
  }

  async function sendTutor(text) {
    if (state.busy) return;
    const ids = selectedIds();
    if (!ids.length) { toast(t("notes_select_some"), "warning"); return; }
    const log = $("#notes-chat");
    const intro = log.querySelector(".notes-chat-intro");
    if (intro) intro.remove();
    log.appendChild(tutorBubble("user", text));
    const aiRow = tutorBubble("assistant", "");
    const bubble = aiRow.querySelector(".notes-bubble");
    bubble.appendChild(h("span", { class: "typing-dots" }, h("span"), h("span"), h("span")));
    log.appendChild(aiRow);
    log.scrollTop = log.scrollHeight;
    setSending(true);
    const controller = new AbortController();
    state.controller = controller;
    const notebookId = state.current.notebook.id;
    let answer = "";
    let failed = false;
    try {
      const response = await api(`/notes/${notebookId}/tutor`, { method: "POST", body: { message: text, source_ids: ids }, raw: true, signal: controller.signal });
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let lastPaint = 0;
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let boundary;
        while ((boundary = buffer.indexOf("\n\n")) !== -1) {
          const raw = buffer.slice(0, boundary);
          buffer = buffer.slice(boundary + 2);
          const line = raw.split("\n").find((l) => l.startsWith("data: "));
          if (!line) continue;
          let event;
          try { event = JSON.parse(line.slice(6)); } catch (_) { continue; }
          if (event.type === "start") {
            setUsage(event.usage);
            if (event.moderation && typeof Chat !== "undefined") Chat.showModeration(event.moderation);
          } else if (event.type === "token") {
            answer += event.content || "";
            const now = performance.now();
            if (now - lastPaint > 60) {
              lastPaint = now;
              Markdown.render(bubble, answer, { streaming: true });
              if (log.scrollHeight - log.scrollTop - log.clientHeight < 140) log.scrollTop = log.scrollHeight;
            }
          } else if (event.type === "waiting") {
            if (!answer) bubble.textContent = t("notes_waiting", { s: Math.ceil(event.seconds || 1) });
          } else if (event.type === "error") {
            failed = true;
            if (!answer) bubble.textContent = event.message || t("notes_err_ai");
          }
        }
      }
    } catch (error) {
      if (error.name === "AbortError") {
        if (!answer) aiRow.remove();
      } else {
        failed = true;
        aiRow.remove();
        // Mensaje borrado por la moderación: también se quita del chat
        if (error.code === "moderated" || error.code === "banned") {
          const rows = log.querySelectorAll(".notes-msg.user");
          if (rows.length) rows[rows.length - 1].remove();
          if (error.code === "moderated" && typeof Chat !== "undefined") Chat.showModeration({ ...((error.data && error.data.moderation) || {}), action: "block" });
        } else {
          toast(notesError(error), "error", 6000);
        }
      }
    } finally {
      if (state.controller === controller) state.controller = null;
      setSending(false);
    }
    if (!state.current || state.current.notebook.id !== notebookId) return;
    if (answer) {
      Markdown.render(bubble, answer);
      state.current.tutor = [...(state.current.tutor || []), { role: "user", content: text }, { role: "assistant", content: answer }];
      log.scrollTop = log.scrollHeight;
    } else if (!failed && aiRow.isConnected) {
      aiRow.remove();
    }
  }

  async function clearTutor() {
    const ok = await dialog({ title: t("notes_tutor_clear"), text: t("notes_tutor_clear_text"), confirmText: t("delete"), danger: true, icon: "🧹" });
    if (!ok) return;
    try {
      await api(`/notes/${state.current.notebook.id}/tutor`, { method: "DELETE" });
      state.current.tutor = [];
      renderNotebook();
    } catch (error) {
      toast(notesError(error), "error");
    }
  }

  /* ------------------------------------------------------------------ */
  /* Inicio                                                              */
  /* ------------------------------------------------------------------ */
  function init() {
    const button = $("#pedusnotes-btn");
    if (!button) return;
    button.addEventListener("click", () => open());
    $("#notes-menu-btn").addEventListener("click", () => Sidebar.openMobile());
    $("#notes-sidebar-btn").addEventListener("click", () => Sidebar.toggle());
    $("#notes-back-btn").addEventListener("click", () => { if (!state.busy) showHome(); });
    document.addEventListener("languagechange", () => {
      if (App.section !== "notes") return;
      if (state.current) renderNotebook();
      else if (state.notebooks) renderHome();
      renderUsage();
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    try { init(); } catch (_) { /* PedusNotes no disponible */ }
  });

  return { open, reset, renderAccess, showHome };
})();
