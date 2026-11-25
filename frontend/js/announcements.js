/* =========================================================================
   PedusGPT · Avisos y novedades
   - Usuarios: al entrar ven primero los avisos/actualizaciones no vistos.
     Las actualizaciones tienen "Ver novedades" (lista de lo añadido) y
     botones "Probar" que abren directamente cada función.
   - Panel: los admins publican AVISOS; solo el owner publica ACTUALIZACIONES.
   ========================================================================= */

/** Ejecuta la acción del botón "Probar" (validada también en el servidor) */
function runAnnouncementAction(action) {
  const value = String(action || "");
  Modal.closeAll();
  try {
    if (value === "peduscode") PedusCode.open();
    else if (value === "pedusnotes") PedusNotes.open();
    else if (value === "new_chat") Chat.newConversation();
    else if (value === "settings") Settings.open();
    else if (value === "plan") Settings.openPlanModal();
    else if (value === "feedback") Feedback.open();
    else if (value === "skills") Skills.openModal("list");
    else if (value.startsWith("model:")) {
      Chat.newConversation();
      ModelSelector.select(value.slice(6));
    } else if (/^url:https:\/\//.test(value)) {
      window.open(value.slice(4), "_blank", "noopener,noreferrer");
    }
  } catch (_) {
    toast(t("error_generic"), "error");
  }
}

const ANNOUNCE_ACTIONS = ["", "peduscode", "pedusnotes", "new_chat", "settings", "plan", "feedback", "skills"];
const ANNOUNCE_LEVEL_ICON = { info: "ℹ️", success: "✅", warning: "⚠️", critical: "🚨" };

/* --------------------------------------------------------------------- */
/* Usuarios: modal de entrada                                             */
/* --------------------------------------------------------------------- */
const Announcements = {
  items: [],
  index: 0,
  checked: false,
  markedSeen: false,

  reset() {
    this.items = [];
    this.index = 0;
    this.checked = false;
    this.markedSeen = false;
  },

  /** Se llama al iniciar sesión: muestra lo no visto (si lo hay) */
  async check() {
    if (this.checked || (App.config && App.config.announcements_enabled === false)) return;
    this.checked = true;
    try {
      const data = await api("/announcements");
      // Solo lo que el usuario aún no ha visto (según el servidor y según este navegador)
      const seenLocal = this.localSeen();
      this.items = ((data && data.items) || []).filter((item) => item && item.unseen !== false && !seenLocal.has(String(item.id)));
      if (!this.items.length) return;
      // Las actualizaciones primero, luego los avisos por gravedad
      const weight = { critical: 0, warning: 1, success: 2, info: 3 };
      this.items.sort((a, b) => (a.kind === b.kind ? (weight[a.level] ?? 3) - (weight[b.level] ?? 3) : a.kind === "update" ? -1 : 1));
      this.index = 0;
      this.markedSeen = false;
      // Si hay otro modal abierto (p. ej. el de bienvenida), esperar un poco
      setTimeout(() => this.show(), Modal.stack.length ? 1200 : 350);
    } catch (_) { /* sin avisos: no molestar al usuario */ }
  },

  ensureModal() {
    let overlay = document.getElementById("announce-modal");
    if (overlay) return overlay;
    overlay = h("div", { id: "announce-modal", class: "modal-overlay", role: "dialog", "aria-modal": "true", "aria-labelledby": "announce-title", hidden: true },
      h("div", { class: "modal announce-modal" },
        h("button", { class: "icon-btn modal-close-floating", type: "button", "data-close": "", html: Icons.x, title: t("close") }),
        h("div", { class: "announce-content", id: "announce-content" }),
        h("footer", { class: "announce-footer", id: "announce-footer" })));
    document.body.appendChild(overlay);
    return overlay;
  },

  show() {
    if (!this.items.length || $("#app-view").hidden) return;
    const overlay = this.ensureModal();
    this.render();
    if (!Modal.isOpen("announce-modal")) Modal.open(overlay.id, { onClose: () => this.markSeen() });
    // Se marca como visto en cuanto aparece: aunque recargue o cierre la pestaña, no vuelve a salir
    this.markSeen();
  },

  /** Clave de localStorage por usuario (cada cuenta tiene su propia lista de vistos) */
  storageKey() {
    const id = (App.profile && App.profile.id) || "anon";
    return `pedus_ann_seen_${id}`;
  },

  /** IDs ya vistos en este navegador */
  localSeen() {
    try {
      const list = JSON.parse(localStorage.getItem(this.storageKey()) || "[]");
      return new Set(Array.isArray(list) ? list.map(String) : []);
    } catch (_) {
      return new Set();
    }
  },

  /** Guarda en este navegador los IDs mostrados (máximo 200, los más recientes) */
  rememberLocal(ids) {
    try {
      const seen = [...this.localSeen()];
      ids.forEach((id) => { if (id && !seen.includes(String(id))) seen.push(String(id)); });
      localStorage.setItem(this.storageKey(), JSON.stringify(seen.slice(-200)));
    } catch (_) { /* almacenamiento lleno o bloqueado: queda el registro del servidor */ }
  },

  async markSeen() {
    if (this.markedSeen) return;
    this.markedSeen = true;
    this.rememberLocal(this.items.map((item) => item.id));
    try { await api("/announcements/seen", { method: "POST" }); } catch (_) { /* queda guardado en este navegador */ }
  },

  render() {
    const item = this.items[this.index];
    if (!item) return;
    const content = $("#announce-content");
    const footer = $("#announce-footer");
    content.innerHTML = "";
    footer.innerHTML = "";
    const isUpdate = item.kind === "update";
    const card = $("#announce-modal .announce-modal");
    card.className = `modal announce-modal ${isUpdate ? "is-update" : `is-notice level-${item.level || "info"}`}`;

    const head = h("div", { class: "announce-head" },
      h("div", { class: "announce-icon", "aria-hidden": "true", text: isUpdate ? "🚀" : (ANNOUNCE_LEVEL_ICON[item.level] || "📣") }),
      h("div", { class: "announce-kicker" },
        h("span", { text: isUpdate ? t("ann_kind_update") : t("ann_kind_notice") }),
        item.version ? h("span", { class: "announce-version", text: item.version }) : null,
        h("span", { class: "announce-date", text: formatDate(item.created_at) })),
      h("h2", { id: "announce-title", class: "announce-title", text: item.title }));
    content.appendChild(head);

    if (item.body) {
      const bodyEl = h("div", { class: "announce-body markdown-body" });
      Markdown.render(bodyEl, item.body);
      content.appendChild(bodyEl);
    }

    const list = (item.items || []).filter((entry) => entry && entry.title);
    if (isUpdate && list.length) {
      const changes = h("div", { class: "announce-changes", hidden: true });
      list.forEach((entry) => {
        const row = h("div", { class: "announce-change" },
          h("span", { class: "announce-change-emoji", text: entry.emoji || "✨" }),
          h("div", { class: "announce-change-text" },
            h("strong", { text: entry.title }),
            entry.text ? h("p", { text: entry.text }) : null));
        if (entry.action) {
          row.appendChild(h("button", { class: "btn btn-secondary btn-sm announce-try", type: "button",
            onclick: () => runAnnouncementAction(entry.action), text: `${t("ann_try")} →` }));
        }
        changes.appendChild(row);
      });
      const toggle = h("button", { class: "btn btn-ghost announce-toggle", type: "button", text: `✨ ${t("ann_see_changes", { n: list.length })}` });
      toggle.addEventListener("click", () => {
        changes.hidden = !changes.hidden;
        toggle.textContent = changes.hidden ? `✨ ${t("ann_see_changes", { n: list.length })}` : t("ann_hide_changes");
      });
      content.append(toggle, changes);
      // Si es la única publicación, se muestran directamente
      if (this.items.length === 1 && list.length <= 4) toggle.click();
    }

    // Pie: puntos (si hay varias), "Probar" principal y siguiente/entendido
    if (this.items.length > 1) {
      const dots = h("div", { class: "announce-dots" });
      this.items.forEach((_, i) => dots.appendChild(h("button", {
        type: "button", class: `announce-dot${i === this.index ? " active" : ""}`, "aria-label": `${i + 1}`,
        onclick: () => { this.index = i; this.render(); },
      })));
      footer.appendChild(dots);
    }
    const actions = h("div", { class: "announce-actions" });
    if (item.action) {
      actions.appendChild(h("button", { class: "btn btn-secondary", type: "button",
        onclick: () => runAnnouncementAction(item.action), text: item.action_label || t("ann_try_now") }));
    }
    const last = this.index >= this.items.length - 1;
    actions.appendChild(h("button", { class: "btn btn-primary", type: "button",
      onclick: () => {
        if (last) Modal.close("announce-modal");
        else { this.index += 1; this.render(); }
      },
      text: last ? t("understood") : t("ann_next", { n: this.items.length - this.index - 1 }) }));
    footer.appendChild(actions);
  },
};

/* --------------------------------------------------------------------- */
/* Panel: crear y gestionar avisos / actualizaciones                      */
/* --------------------------------------------------------------------- */
const AnnouncementsAdmin = {
  items: [],
  canUpdates: false,
  filter: "",
  editing: null,

  init() {
    const button = $("#admin-announce-btn");
    if (button) button.addEventListener("click", () => this.open());
  },

  ensureModal() {
    let overlay = document.getElementById("announce-admin-modal");
    if (overlay) return overlay;
    overlay = h("div", { id: "announce-admin-modal", class: "modal-overlay", role: "dialog", "aria-modal": "true", "aria-labelledby": "announce-admin-title", hidden: true },
      h("div", { class: "modal modal-xl" },
        h("header", { class: "modal-header" },
          h("h2", { id: "announce-admin-title" }, h("span", { html: Icons.megaphone }), " ", t("ann_admin_title")),
          h("div", { class: "modal-header-actions" },
            h("button", { class: "btn btn-primary btn-sm", type: "button", id: "announce-new-btn", onclick: () => this.edit(null) }, "＋ ", t("ann_new")),
            h("button", { class: "icon-btn", type: "button", "data-close": "", html: Icons.x, title: t("close") }))),
        h("div", { class: "modal-body", id: "announce-admin-body" })));
    document.body.appendChild(overlay);
    return overlay;
  },

  async open() {
    const overlay = this.ensureModal();
    Modal.open(overlay.id);
    await this.load();
  },

  async load() {
    const root = $("#announce-admin-body");
    root.innerHTML = `<div class="notes-loading"><span class="notes-spinner"></span><span>${escapeHtml(t("loading"))}</span></div>`;
    try {
      const data = await api(`/admin/announcements?page_size=50${this.filter ? `&kind=${this.filter}` : ""}`);
      this.items = data.items || [];
      this.canUpdates = !!data.can_publish_updates;
      this.renderList();
    } catch (error) {
      root.innerHTML = "";
      root.appendChild(h("p", { class: "muted", text: error.code === "schema_outdated" ? t("notes_err_schema") : errorMessage(error) }));
    }
  },

  renderList() {
    const root = $("#announce-admin-body");
    root.innerHTML = "";
    root.appendChild(h("p", { class: "muted small", text: this.canUpdates ? t("ann_admin_hint_owner") : t("ann_admin_hint_admin") }));
    const chips = h("div", { class: "fb-status-chips announce-filter" });
    [["", "ann_filter_all"], ["notice", "ann_kind_notice"], ["update", "ann_kind_update"]].forEach(([value, key]) => {
      chips.appendChild(h("button", { type: "button", class: `fb-chip${this.filter === value ? " active" : ""}`,
        onclick: () => { this.filter = value; this.load(); }, text: t(key) }));
    });
    root.appendChild(chips);
    if (!this.items.length) {
      root.appendChild(h("div", { class: "notes-empty small" }, h("div", { class: "notes-empty-icon", text: "📣" }), h("p", { text: t("ann_empty") })));
      return;
    }
    const list = h("div", { class: "announce-admin-list" });
    this.items.forEach((item) => {
      const expired = item.expires_at && new Date(item.expires_at) < new Date();
      const row = h("div", { class: `announce-admin-row${item.published ? "" : " draft"}` },
        h("span", { class: "announce-admin-icon", text: item.kind === "update" ? "🚀" : (ANNOUNCE_LEVEL_ICON[item.level] || "📣") }),
        h("div", { class: "announce-admin-main" },
          h("strong", { text: item.title }),
          h("span", { class: "muted small", text: [
            item.kind === "update" ? `${t("ann_kind_update")}${item.version ? ` ${item.version}` : ""}` : t("ann_kind_notice"),
            formatDate(item.created_at),
            item.created_by_name || "",
            item.published ? (expired ? t("ann_expired") : t("ann_published")) : t("ann_draft"),
            item.pinned ? `📌 ${t("ann_pinned")}` : "",
          ].filter(Boolean).join(" · ") })));
      const canEdit = item.kind !== "update" || this.canUpdates;
      if (canEdit) {
        row.append(
          h("button", { class: "icon-btn", type: "button", html: Icons.edit, title: t("edit"), onclick: () => this.edit(item) }),
          h("button", { class: "icon-btn", type: "button", html: item.published ? Icons.eyeOff : Icons.eye,
            title: item.published ? t("ann_unpublish") : t("ann_publish"), onclick: () => this.togglePublished(item) }),
          h("button", { class: "icon-btn danger", type: "button", html: Icons.trash, title: t("delete"), onclick: () => this.remove(item) }));
      }
      list.appendChild(row);
    });
    root.appendChild(list);
  },

  async togglePublished(item) {
    try {
      await api(`/admin/announcements/${item.id}`, { method: "PATCH", body: { published: !item.published } });
      await this.load();
    } catch (error) {
      toast(error.code === "owner_only" ? t("ann_owner_only") : errorMessage(error), "error");
    }
  },

  async remove(item) {
    const ok = await dialog({ title: t("ann_delete_title"), text: item.title, confirmText: t("delete"), danger: true, icon: "🗑️" });
    if (!ok) return;
    try {
      await api(`/admin/announcements/${item.id}`, { method: "DELETE" });
      await this.load();
    } catch (error) {
      toast(error.code === "owner_only" ? t("ann_owner_only") : errorMessage(error), "error");
    }
  },

  /** Formulario de creación/edición (en el mismo modal) */
  edit(item) {
    this.editing = item;
    const root = $("#announce-admin-body");
    root.innerHTML = "";
    const data = item || { kind: "notice", level: "info", title: "", body: "", version: "", items: [], action: "", action_label: "", published: true, pinned: false };
    const form = h("form", { class: "announce-form", novalidate: true });

    const kind = h("select", { class: "select", id: "ann-kind" },
      h("option", { value: "notice", selected: data.kind === "notice", text: `📣 ${t("ann_kind_notice")}` }),
      this.canUpdates ? h("option", { value: "update", selected: data.kind === "update", text: `🚀 ${t("ann_kind_update")}` }) : null);
    kind.disabled = !!item;
    const level = h("select", { class: "select", id: "ann-level" },
      ...["info", "success", "warning", "critical"].map((value) => h("option", { value, selected: data.level === value, text: `${ANNOUNCE_LEVEL_ICON[value]} ${t(`ann_level_${value}`)}` })));
    const title = h("input", { class: "input", id: "ann-title", maxlength: "120", value: data.title || "", placeholder: t("ann_title_ph"), required: true });
    const version = h("input", { class: "input", id: "ann-version", maxlength: "30", value: data.version || "", placeholder: "v3.0" });
    const bodyField = h("textarea", { class: "input", id: "ann-body", rows: "5", maxlength: "4000", placeholder: t("ann_body_ph") });
    bodyField.value = data.body || "";
    const actionSelect = this.actionSelect(data.action);
    const actionLabel = h("input", { class: "input", id: "ann-action-label", maxlength: "40", value: data.action_label || "", placeholder: t("ann_try_now") });
    const published = h("input", { type: "checkbox", id: "ann-published", checked: data.published !== false });
    const pinned = h("input", { type: "checkbox", id: "ann-pinned", checked: !!data.pinned });
    const expires = h("select", { class: "select", id: "ann-expires" },
      ...[["", "ann_expires_never"], ["1", "ann_expires_1"], ["7", "ann_expires_7"], ["30", "ann_expires_30"]]
        .map(([value, key]) => h("option", { value, text: t(key) })));

    const field = (label, control, extraClass = "") => h("label", { class: `form-field ${extraClass}` }, h("span", { class: "form-label", text: label }), control);
    const updateOnly = h("div", { class: "announce-update-fields" });
    const itemsBox = h("div", { class: "announce-items-editor" });
    const addItemRow = (entry = { emoji: "✨", title: "", text: "", action: "" }) => {
      const row = h("div", { class: "announce-item-row" },
        h("input", { class: "input ann-item-emoji", maxlength: "8", value: entry.emoji || "✨", "aria-label": "Emoji" }),
        h("input", { class: "input ann-item-title", maxlength: "100", value: entry.title || "", placeholder: t("ann_item_title_ph") }),
        h("input", { class: "input ann-item-text", maxlength: "400", value: entry.text || "", placeholder: t("ann_item_text_ph") }),
        this.actionSelect(entry.action, "ann-item-action"),
        h("button", { class: "icon-btn", type: "button", html: Icons.trash, title: t("delete"), onclick: () => row.remove() }));
      itemsBox.appendChild(row);
    };
    (data.items || []).forEach((entry) => addItemRow(entry));
    if (!(data.items || []).length) addItemRow();
    updateOnly.append(
      field(t("ann_version"), version),
      h("div", { class: "form-label", text: t("ann_items") }),
      itemsBox,
      h("button", { class: "btn btn-ghost btn-sm", type: "button", onclick: () => addItemRow() }, "＋ ", t("ann_add_item")));

    const syncKind = () => {
      const isUpdate = kind.value === "update";
      updateOnly.hidden = !isUpdate;
      level.closest(".form-field").hidden = isUpdate;
    };
    kind.addEventListener("change", syncKind);

    form.append(
      h("div", { class: "form-grid-2" }, field(t("ann_kind"), kind), field(t("ann_level"), level)),
      field(t("ann_title"), title),
      field(t("ann_body"), bodyField),
      updateOnly,
      h("div", { class: "form-grid-2" }, field(t("ann_action"), actionSelect), field(t("ann_action_label"), actionLabel)),
      h("div", { class: "form-grid-2" }, field(t("ann_expires"), expires),
        h("div", { class: "announce-checks" },
          h("label", { class: "check-row" }, published, h("span", { text: t("ann_published_check") })),
          h("label", { class: "check-row" }, pinned, h("span", { text: t("ann_pinned_check") })))),
      h("div", { class: "dialog-actions" },
        h("button", { class: "btn btn-secondary", type: "button", onclick: () => this.renderList(), text: t("cancel") }),
        h("button", { class: "btn btn-primary", type: "submit", text: item ? t("save") : t("ann_publish_btn") })));
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (title.value.trim().length < 3) { title.focus(); title.classList.add("shake"); setTimeout(() => title.classList.remove("shake"), 450); return; }
      const isUpdate = kind.value === "update";
      const payload = {
        level: isUpdate ? "success" : level.value,
        title: title.value.trim(),
        body: bodyField.value.trim(),
        action: actionSelect.value || null,
        action_label: actionLabel.value.trim() || null,
        published: published.checked,
        pinned: pinned.checked,
      };
      if (expires.value) payload.expires_in_days = Number(expires.value);
      else if (item) payload.expires_in_days = 0;
      if (isUpdate) {
        payload.version = version.value.trim() || null;
        payload.items = $$(".announce-item-row", itemsBox).map((row) => ({
          emoji: row.querySelector(".ann-item-emoji").value.trim() || "✨",
          title: row.querySelector(".ann-item-title").value.trim(),
          text: row.querySelector(".ann-item-text").value.trim(),
          action: row.querySelector(".ann-item-action").value || null,
        })).filter((entry) => entry.title);
      }
      if (!item) payload.kind = kind.value;
      const submit = form.querySelector("[type=submit]");
      submit.disabled = true;
      try {
        if (item) await api(`/admin/announcements/${item.id}`, { method: "PATCH", body: payload });
        else await api("/admin/announcements", { method: "POST", body: payload });
        toast(t("ann_saved"), "success");
        await this.load();
      } catch (error) {
        submit.disabled = false;
        const map = { owner_only: "ann_owner_only", invalid_action: "ann_invalid_action", schema_outdated: "notes_err_schema" };
        toast(map[error.code] ? t(map[error.code]) : errorMessage(error), "error", 6000);
      }
    });
    root.appendChild(form);
    syncKind();
    setTimeout(() => title.focus(), 60);
  },

  /** Desplegable de acciones del botón "Probar" (incluye los modelos y un enlace https) */
  actionSelect(value, extraClass = "") {
    const select = h("select", { class: `select ${extraClass}`.trim() });
    ANNOUNCE_ACTIONS.forEach((action) => select.appendChild(h("option", { value: action, selected: (value || "") === action, text: t(`ann_action_${action || "none"}`) })));
    const models = typeof allModels === "function" ? allModels() : [];
    models.forEach((model) => select.appendChild(h("option", { value: `model:${model.id}`, selected: value === `model:${model.id}`, text: `🤖 ${model.name || model.id}` })));
    if (value && value.startsWith("url:")) select.appendChild(h("option", { value, selected: true, text: `🔗 ${value.slice(4, 60)}` }));
    const custom = h("option", { value: "__url", text: `🔗 ${t("ann_action_url")}` });
    select.appendChild(custom);
    select.addEventListener("change", async () => {
      if (select.value !== "__url") return;
      const url = await dialog({ title: t("ann_action_url"), input: true, inputType: "url", placeholder: "https://", maxLength: 280 });
      if (url && /^https:\/\/\S{4,}$/.test(url)) {
        const option = h("option", { value: `url:${url}`, text: `🔗 ${url.slice(0, 60)}` });
        select.insertBefore(option, custom);
        select.value = option.value;
      } else {
        select.value = "";
      }
    });
    return select;
  },
};

document.addEventListener("DOMContentLoaded", () => {
  try { AnnouncementsAdmin.init(); } catch (_) { /* sin panel de avisos */ }
});
