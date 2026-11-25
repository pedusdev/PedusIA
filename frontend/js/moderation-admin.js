/* =========================================================================
   PedusGPT · Panel de moderación automática (admin y owner)
   Lista de avisos, mensajes borrados, suspensiones y mensajes de apoyo.
   Permite marcar como revisado, borrar falsos positivos (dejan de contar
   para la suspensión automática) y probar el filtro con un texto.
   ========================================================================= */

const ModerationAdmin = {
  /** Nombre de la categoría en el idioma de la interfaz (si no hay traducción, el del servidor) */
  catLabel(item) {
    const key = `mod_cat_${item.category}`;
    const text = t(key);
    return text !== key ? text : (item.category_label || item.category || "—");
  },

  page: 1,
  pageSize: 20,
  action: "",
  reviewed: "",
  data: null,

  ACTION_ICON: { warn: "⚠️", block: "🛑", ban: "⛔", support: "💙" },

  init() {
    const button = $("#admin-moderation-btn");
    if (button) button.addEventListener("click", () => this.open());
    document.addEventListener("languagechange", () => {
      if (Modal.isOpen("moderation-admin-modal") && this.data) this.render();
    });
  },

  ensureModal() {
    let overlay = document.getElementById("moderation-admin-modal");
    if (overlay) return overlay;
    overlay = h("div", { id: "moderation-admin-modal", class: "modal-overlay", role: "dialog", "aria-modal": "true", "aria-labelledby": "moderation-admin-title", hidden: true },
      h("div", { class: "modal modal-xl" },
        h("header", { class: "modal-header" },
          h("h2", { id: "moderation-admin-title" }, h("span", { html: Icons.shield }), " ", t("mod_admin_title")),
          h("div", { class: "modal-header-actions" },
            h("button", { class: "icon-btn", type: "button", html: Icons.refresh, title: t("refresh"), onclick: () => this.load() }),
            h("button", { class: "icon-btn", type: "button", "data-close": "", html: Icons.x, title: t("close") }))),
        h("div", { class: "modal-body", id: "moderation-admin-body" })));
    document.body.appendChild(overlay);
    return overlay;
  },

  async open() {
    Modal.open(this.ensureModal().id);
    this.page = 1;
    await this.load();
  },

  async load() {
    const root = $("#moderation-admin-body");
    if (!this.data) root.innerHTML = `<div class="notes-loading"><span class="notes-spinner"></span><span>${escapeHtml(t("loading"))}</span></div>`;
    const params = new URLSearchParams({ page: String(this.page), page_size: String(this.pageSize) });
    if (this.action) params.set("action", this.action);
    if (this.reviewed) params.set("reviewed", this.reviewed);
    try {
      this.data = await api(`/admin/moderation?${params}`);
      this.render();
      this.updateBadge();
    } catch (error) {
      root.innerHTML = "";
      root.appendChild(h("p", { class: "muted", text: error.code === "schema_outdated" ? t("notes_err_schema") : errorMessage(error) }));
    }
  },

  /** Actualiza solo el contador (al abrir el panel de admin) */
  async refreshCount() {
    try {
      const data = await api("/admin/moderation?page=1&page_size=5");
      this.data = this.data || data;
      const badge = $("#admin-moderation-count");
      const pending = (data.counts && data.counts.pending) || 0;
      if (badge) { badge.textContent = pending > 99 ? "99+" : String(pending); badge.hidden = !pending; }
    } catch (_) { /* tabla aún no creada o sin conexión */ }
  },

  /** Contador de eventos sin revisar en el botón del panel de admin */
  updateBadge() {
    const badge = $("#admin-moderation-count");
    if (!badge || !this.data) return;
    const pending = (this.data.counts && this.data.counts.pending) || 0;
    badge.textContent = pending > 99 ? "99+" : String(pending);
    badge.hidden = !pending;
  },

  render() {
    const root = $("#moderation-admin-body");
    const data = this.data || { items: [], counts: {}, settings: {} };
    root.innerHTML = "";

    // Estado de la configuración
    const cfg = data.settings || {};
    root.appendChild(h("div", { class: `mod-settings ${cfg.enabled ? "on" : "off"}` },
      h("span", { text: cfg.enabled ? `🟢 ${t("mod_enabled")}` : `⚪ ${t("mod_disabled")}` }),
      h("span", { class: "muted small", text: cfg.auto_ban
        ? t("mod_auto_ban_on", { n: cfg.ban_strikes ?? 3, days: cfg.strike_days ?? 30 })
        : t("mod_auto_ban_off") })));

    // Tarjetas con totales
    const counts = data.counts || {};
    const stats = h("div", { class: "stats-grid mod-stats" });
    [["warn", "mod_action_warn"], ["block", "mod_action_block"], ["ban", "mod_action_ban"], ["support", "mod_action_support"], ["pending", "mod_pending"]].forEach(([key, label]) => {
      stats.appendChild(h("button", {
        type: "button", class: `stat-card mod-stat${(key === "pending" ? this.reviewed === "false" : this.action === key) ? " active" : ""}`,
        onclick: () => {
          if (key === "pending") { this.reviewed = this.reviewed === "false" ? "" : "false"; this.action = ""; }
          else { this.action = this.action === key ? "" : key; }
          this.page = 1;
          this.load();
        },
      }, h("div", { class: "stat-value", text: String(counts[key] ?? 0) }),
      h("div", { class: "stat-label", text: `${this.ACTION_ICON[key] || "🕓"} ${t(label)}` })));
    });
    root.appendChild(stats);

    // Probar el filtro sin guardar nada
    const testInput = h("input", { class: "input", type: "text", maxlength: "2000", placeholder: t("mod_test_ph") });
    const testOut = h("div", { class: "mod-test-out", hidden: true });
    const testBtn = h("button", { class: "btn btn-secondary btn-sm", type: "button", text: t("mod_test_btn") });
    const runTest = async () => {
      const text = testInput.value.trim();
      if (!text) return;
      testBtn.disabled = true;
      try {
        const r = await api("/admin/moderation/test", { method: "POST", body: { text } });
        testOut.hidden = false;
        testOut.className = `mod-test-out action-${r.action}`;
        testOut.textContent = `${this.ACTION_ICON[r.action] || "✅"} ${t(`mod_action_${r.action}`)}`
          + (r.category ? ` · ${ModerationAdmin.catLabel(r)}` : "")
          + ` · ${t("mod_severity")} ${r.severity}`
          + (r.points ? ` · ${t("mod_points", { n: r.points })}` : "")
          + ` · ${r.detector}${r.reason ? ` — ${r.reason}` : ""}`;
      } catch (error) {
        toast(errorMessage(error), "error");
      } finally {
        testBtn.disabled = false;
      }
    };
    testBtn.addEventListener("click", runTest);
    testInput.addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); runTest(); } });
    root.appendChild(h("details", { class: "mod-test" },
      h("summary", { text: `🧪 ${t("mod_test_title")}` }),
      h("div", { class: "mod-test-row" }, testInput, testBtn),
      testOut));

    // Lista de eventos
    const items = data.items || [];
    if (!items.length) {
      root.appendChild(h("div", { class: "notes-empty small" }, h("div", { class: "notes-empty-icon", text: "🛡️" }), h("p", { text: t("mod_empty") })));
      return;
    }
    const list = h("div", { class: "mod-list" });
    items.forEach((item) => {
      const reviewed = h("input", { type: "checkbox", checked: !!item.reviewed, "aria-label": t("mod_reviewed") });
      reviewed.addEventListener("change", async () => {
        try {
          await api(`/admin/moderation/${item.id}`, { method: "PATCH", body: { reviewed: reviewed.checked } });
          item.reviewed = reviewed.checked;
          row.classList.toggle("reviewed", reviewed.checked);
          if (this.data.counts) {
            this.data.counts.pending = Math.max(0, (this.data.counts.pending || 0) + (reviewed.checked ? -1 : 1));
            this.updateBadge();
          }
        } catch (error) {
          reviewed.checked = !reviewed.checked;
          toast(errorMessage(error), "error");
        }
      });
      const row = h("div", { class: `mod-row action-${item.action}${item.reviewed ? " reviewed" : ""}` },
        h("span", { class: "mod-row-icon", text: this.ACTION_ICON[item.action] || "•" }),
        h("div", { class: "mod-row-main" },
          h("div", { class: "mod-row-top" },
            h("strong", { text: t(`mod_action_${item.action}`) }),
            h("span", { class: "mod-tag", text: ModerationAdmin.catLabel(item) }),
            h("span", { class: "mod-tag", text: `${t("mod_severity")} ${item.severity}` }),
            item.points ? h("span", { class: "mod-tag", text: t("mod_points", { n: item.points }) }) : null,
            h("span", { class: "mod-tag", text: (t(`mod_source_${item.source}`) === `mod_source_${item.source}` ? String(item.source || "—") : t(`mod_source_${item.source}`)) })),
          item.excerpt ? h("div", { class: "mod-excerpt", text: `“${item.excerpt}”` }) : h("div", { class: "mod-excerpt muted", text: t("mod_no_excerpt") }),
          h("div", { class: "muted small", text: [item.user_email || "—", new Date(item.created_at).toLocaleString(I18n.locale()), item.detector, item.reason].filter(Boolean).join(" · ") })),
        h("label", { class: "mod-reviewed", title: t("mod_reviewed") }, reviewed, h("span", { text: t("mod_reviewed") })),
        h("button", { class: "icon-btn danger", type: "button", html: Icons.trash, title: t("mod_delete"), onclick: () => this.remove(item) }));
      list.appendChild(row);
    });
    root.appendChild(list);

    // Paginación
    const pages = Math.max(1, Math.ceil((data.total || 0) / this.pageSize));
    if (pages > 1) {
      root.appendChild(h("div", { class: "pagination" },
        h("button", { class: "btn btn-secondary btn-sm", type: "button", disabled: this.page <= 1, onclick: () => { this.page -= 1; this.load(); }, text: "←" }),
        h("span", { class: "muted small", text: `${this.page} / ${pages}` }),
        h("button", { class: "btn btn-secondary btn-sm", type: "button", disabled: this.page >= pages, onclick: () => { this.page += 1; this.load(); }, text: "→" })));
    }
  },

  async remove(item) {
    const ok = await dialog({ title: t("mod_delete"), text: t("mod_delete_text"), confirmText: t("delete"), danger: true, icon: "🗑️" });
    if (!ok) return;
    try {
      await api(`/admin/moderation/${item.id}`, { method: "DELETE" });
      await this.load();
    } catch (error) {
      toast(errorMessage(error), "error");
    }
  },
};

document.addEventListener("DOMContentLoaded", () => {
  try { ModerationAdmin.init(); } catch (_) { /* sin panel de moderación */ }
});
