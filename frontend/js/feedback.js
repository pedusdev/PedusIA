/* =====================================================================
   PedusGPT — Sugerencias y bugs
   - Usuarios: enviar una sugerencia, un bug u otro comentario y ver
     el estado de sus envíos (con la respuesta del equipo).
   - Admin y owner: bandeja con filtros, cambio de estado, respuesta y borrado.
   ===================================================================== */

const FEEDBACK_STATUSES = ["new", "reviewing", "planned", "done", "rejected"];
const FEEDBACK_KIND_ICONS = { suggestion: "lightbulb", bug: "bug", other: "mail" };

const Feedback = {
  kind: "suggestion",
  sending: false,
  admin: { status: "new", kind: "", page: 1, pageSize: 20, total: 0, items: [], counts: {} },

  init() {
    const open = $("#feedback-btn");
    if (open) open.addEventListener("click", () => { Sidebar.closeMobile(); this.open(); });

    $$("#feedback-modal [data-fbtab]").forEach((tab) => {
      tab.addEventListener("click", () => this.switchTab(tab.dataset.fbtab));
    });
    $$("#feedback-form .fb-kind").forEach((button) => {
      button.addEventListener("click", () => this.setKind(button.dataset.kind));
    });
    $("#feedback-form").addEventListener("submit", (event) => { event.preventDefault(); this.submit(); });
    const message = $("#feedback-message");
    message.addEventListener("input", () => {
      $("#feedback-counter").textContent = `${message.value.length}/4000`;
      message.classList.remove("invalid");
    });
    $("#feedback-title-input").addEventListener("input", (event) => event.target.classList.remove("invalid"));

    // Bandeja de admin
    $("#admin-feedback-btn").addEventListener("click", () => this.openAdmin());
    $("#feedback-admin-refresh").addEventListener("click", () => this.loadAdmin());
    $("#feedback-kind-filter").addEventListener("change", (event) => {
      this.admin.kind = event.target.value;
      this.admin.page = 1;
      this.loadAdmin();
    });
    $("#feedback-admin-list").addEventListener("click", (event) => this.handleAdminClick(event));
    $("#feedback-admin-list").addEventListener("change", (event) => {
      const select = event.target.closest(".fb-status-select");
      if (select) this.updateItem(select.dataset.id, { status: select.value }, select);
    });

    document.addEventListener("languagechange", () => {
      this.setKind(this.kind);
      this.renderLimitNote();
      if (Modal.isOpen("feedback-modal") && $("#fbtab-mine").classList.contains("active")) this.loadMine();
      if (Modal.isOpen("feedback-admin-modal")) { this.renderAdmin(); }
    });
  },

  /** Muestra el botón de la barra lateral cuando hay sesión */
  render() {
    const button = $("#feedback-btn");
    if (button) button.hidden = !App.profile;
  },

  get isStaff() {
    return Boolean(App.profile && ["admin", "owner"].includes(App.profile.role));
  },

  /* ------------------------------------------------------------------ */
  /* Usuario: enviar y ver mis envíos                                     */
  /* ------------------------------------------------------------------ */
  open(kind) {
    if (!App.profile) return;
    if (kind) this.setKind(kind);
    this.switchTab("send");
    this.renderLimitNote();
    Modal.open("feedback-modal");
  },

  switchTab(name) {
    $$("#feedback-modal [data-fbtab]").forEach((tab) => {
      const active = tab.dataset.fbtab === name;
      tab.classList.toggle("active", active);
      tab.setAttribute("aria-selected", String(active));
    });
    $$("#feedback-modal .tab-panel").forEach((panel) => panel.classList.toggle("active", panel.id === `fbtab-${name}`));
    if (name === "mine") this.loadMine();
  },

  setKind(kind) {
    this.kind = ["suggestion", "bug", "other"].includes(kind) ? kind : "suggestion";
    $$("#feedback-form .fb-kind").forEach((button) => {
      const active = button.dataset.kind === this.kind;
      button.classList.toggle("active", active);
      button.setAttribute("aria-checked", String(active));
    });
    const message = $("#feedback-message");
    message.placeholder = t(`fb_message_ph_${this.kind}`);
  },

  renderLimitNote() {
    const note = $("#feedback-limit-note");
    if (!note) return;
    const limit = (App.config && App.config.feedback_daily_limit) || 5;
    note.textContent = t("fb_limit_note", { n: limit });
  },

  /** Datos técnicos opcionales para reproducir un fallo (nada personal) */
  context() {
    if (!$("#feedback-context").checked) return {};
    return {
      page: App.section || "chat",
      model: (typeof ModelSelector !== "undefined" && ModelSelector.selected) || undefined,
      language: I18n.current,
      theme: document.documentElement.dataset.theme || undefined,
      screen: `${window.innerWidth}x${window.innerHeight}`,
    };
  },

  async submit() {
    if (this.sending) return;
    const titleInput = $("#feedback-title-input");
    const messageInput = $("#feedback-message");
    const title = titleInput.value.trim();
    const message = messageInput.value.trim();
    if (title.length < 3) {
      titleInput.classList.add("invalid");
      titleInput.focus();
      toast(t("fb_err_title"), "error");
      return;
    }
    if (message.length < 10) {
      messageInput.classList.add("invalid");
      messageInput.focus();
      toast(t("fb_err_message"), "error");
      return;
    }
    const button = $("#feedback-submit");
    this.sending = true;
    button.classList.add("loading");
    button.disabled = true;
    try {
      await api("/feedback", { method: "POST", body: { kind: this.kind, title, message, ...this.context() } });
      titleInput.value = "";
      messageInput.value = "";
      $("#feedback-counter").textContent = "0/4000";
      toast(t("fb_sent"), "success", 4500);
      this.switchTab("mine");
    } catch (error) {
      toast(this.errorText(error), "error", 5000);
    } finally {
      this.sending = false;
      button.classList.remove("loading");
      button.disabled = false;
    }
  },

  errorText(error) {
    if (!error) return t("error_generic");
    if (error.code === "feedback_limit") return t("fb_err_limit");
    if (error.code === "schema_outdated") return t("fb_err_schema");
    if (error.code === "invalid_title") return t("fb_err_title");
    if (error.code === "invalid_message") return t("fb_err_message");
    return errorMessage(error);
  },

  async loadMine() {
    const list = $("#feedback-mine-list");
    list.innerHTML = '<div class="skeleton skeleton-line" style="height:64px"></div><div class="skeleton skeleton-line" style="height:64px;margin-top:10px"></div>';
    try {
      const data = await api("/feedback/mine");
      this.renderList(list, data.items || [], false);
    } catch (error) {
      list.innerHTML = "";
      list.appendChild(h("p", { class: "muted fb-empty", text: this.errorText(error) }));
    }
  },

  /* ------------------------------------------------------------------ */
  /* Pintado de tarjetas (compartido usuario / admin)                     */
  /* ------------------------------------------------------------------ */
  statusBadge(status) {
    return h("span", { class: `fb-status fb-status-${status}`, text: t(`fb_status_${status}`) });
  },

  kindBadge(kind) {
    return h("span", { class: `fb-kind-badge fb-kind-${kind}` },
      h("span", { class: "fb-kind-icon", html: Icons[FEEDBACK_KIND_ICONS[kind]] || Icons.mail }),
      h("span", { text: t(`fb_kind_${kind}`) }));
  },

  renderList(container, items, admin) {
    container.innerHTML = "";
    if (!items.length) {
      container.appendChild(h("div", { class: "fb-empty" },
        h("span", { class: "fb-empty-icon", html: Icons.inbox }),
        h("p", { class: "muted", text: admin ? t("fb_admin_empty") : t("fb_mine_empty") })));
      return;
    }
    items.forEach((item) => container.appendChild(admin ? this.adminCard(item) : this.userCard(item)));
  },

  userCard(item) {
    const card = h("article", { class: "fb-card" },
      h("div", { class: "fb-card-head" },
        this.kindBadge(item.kind),
        h("strong", { class: "fb-card-title", text: item.title }),
        this.statusBadge(item.status)),
      h("p", { class: "fb-card-message", text: item.message }),
      h("div", { class: "fb-card-meta muted small", text: formatDate(item.created_at, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) }));
    if (item.admin_note) {
      card.appendChild(h("div", { class: "fb-reply" },
        h("span", { class: "fb-reply-label", text: t("fb_team_reply") }),
        h("p", { text: item.admin_note })));
    }
    return card;
  },

  adminCard(item) {
    const select = h("select", { class: "select select-sm fb-status-select", "data-id": item.id, "aria-label": t("col_status") },
      ...FEEDBACK_STATUSES.map((status) => {
        const option = h("option", { value: status, text: t(`fb_status_${status}`) });
        if (status === item.status) option.selected = true;
        return option;
      }));
    const context = item.context && typeof item.context === "object" ? item.context : {};
    const contextText = Object.entries(context).map(([key, value]) => `${key}: ${value}`).join(" · ");
    const who = [item.user_name, item.user_email].filter(Boolean).join(" · ") || t("fb_deleted_user");
    const card = h("article", { class: "fb-card fb-card-admin", "data-id": item.id },
      h("div", { class: "fb-card-head" },
        this.kindBadge(item.kind),
        h("strong", { class: "fb-card-title", text: item.title }),
        select),
      h("p", { class: "fb-card-message", text: item.message }),
      h("div", { class: "fb-card-meta muted small" },
        h("span", { text: who }),
        h("span", { text: formatDate(item.created_at, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) })),
      contextText ? h("details", { class: "fb-context" },
        h("summary", { text: t("fb_tech_data") }),
        h("code", { text: contextText })) : null);
    if (item.admin_note) {
      card.appendChild(h("div", { class: "fb-reply" },
        h("span", { class: "fb-reply-label", text: t("fb_team_reply") }),
        h("p", { text: item.admin_note })));
    }
    card.appendChild(h("div", { class: "fb-card-actions" },
      h("button", { type: "button", class: "btn btn-secondary btn-sm", "data-fbaction": "reply" },
        h("span", { html: Icons.edit }), h("span", { text: item.admin_note ? t("fb_edit_reply") : t("fb_reply") })),
      h("button", { type: "button", class: "btn btn-ghost btn-sm btn-danger-text", "data-fbaction": "delete" },
        h("span", { html: Icons.trash }), h("span", { text: t("delete") }))));
    return card;
  },

  /* ------------------------------------------------------------------ */
  /* Admin: bandeja                                                       */
  /* ------------------------------------------------------------------ */
  openAdmin() {
    if (!this.isStaff) {
      toast(t("no_permission"), "error");
      return;
    }
    this.admin.page = 1;
    Modal.open("feedback-admin-modal");
    this.loadAdmin();
  },

  /** Contador de "nuevas" junto al botón del panel de administración */
  async refreshAdminCount() {
    if (!this.isStaff) return;
    try {
      const data = await api("/admin/feedback?status=new&page_size=5");
      this.setAdminCount((data.counts && data.counts.new) || 0);
    } catch (_) {
      this.setAdminCount(0);
    }
  },

  setAdminCount(count) {
    const badge = $("#admin-feedback-count");
    if (!badge) return;
    badge.hidden = !count;
    badge.textContent = count > 99 ? "99+" : String(count);
  },

  async loadAdmin() {
    const list = $("#feedback-admin-list");
    list.innerHTML = '<div class="skeleton skeleton-line" style="height:90px"></div><div class="skeleton skeleton-line" style="height:90px;margin-top:10px"></div>';
    const params = new URLSearchParams({ page: String(this.admin.page), page_size: String(this.admin.pageSize) });
    if (this.admin.status) params.set("status", this.admin.status);
    if (this.admin.kind) params.set("kind", this.admin.kind);
    try {
      const data = await api(`/admin/feedback?${params}`);
      this.admin.items = data.items || [];
      this.admin.total = data.total || 0;
      this.admin.counts = data.counts || {};
      this.setAdminCount(this.admin.counts.new || 0);
      this.renderAdmin();
    } catch (error) {
      list.innerHTML = "";
      list.appendChild(h("p", { class: "muted fb-empty", text: this.errorText(error) }));
    }
  },

  renderAdmin() {
    const chips = $("#feedback-status-chips");
    chips.innerHTML = "";
    const all = FEEDBACK_STATUSES.reduce((sum, status) => sum + (this.admin.counts[status] || 0), 0);
    [["", t("fb_all_status"), all], ...FEEDBACK_STATUSES.map((status) => [status, t(`fb_status_${status}`), this.admin.counts[status] || 0])]
      .forEach(([status, label, count]) => {
        chips.appendChild(h("button", {
          type: "button",
          class: `fb-chip${this.admin.status === status ? " active" : ""}`,
          onclick: () => { this.admin.status = status; this.admin.page = 1; this.loadAdmin(); },
        }, h("span", { text: label }), h("span", { class: "fb-chip-count", text: String(count) })));
      });
    this.renderList($("#feedback-admin-list"), this.admin.items, true);
    this.renderPagination();
  },

  renderPagination() {
    const container = $("#feedback-admin-pagination");
    container.innerHTML = "";
    const pages = Math.max(1, Math.ceil(this.admin.total / this.admin.pageSize));
    if (pages <= 1) return;
    const prev = h("button", { type: "button", class: "btn btn-secondary", text: t("prev"), disabled: this.admin.page <= 1,
      onclick: () => { this.admin.page -= 1; this.loadAdmin(); } });
    const next = h("button", { type: "button", class: "btn btn-secondary", text: t("next"), disabled: this.admin.page >= pages,
      onclick: () => { this.admin.page += 1; this.loadAdmin(); } });
    container.append(h("span", { text: t("page_of", { page: this.admin.page, pages }) }), prev, next);
  },

  findItem(id) {
    return this.admin.items.find((item) => item.id === id);
  },

  async handleAdminClick(event) {
    const button = event.target.closest("[data-fbaction]");
    if (!button) return;
    const card = button.closest(".fb-card");
    const item = card && this.findItem(card.dataset.id);
    if (!item) return;
    if (button.dataset.fbaction === "reply") {
      const note = await dialog({
        title: t("fb_reply"),
        text: t("fb_reply_help"),
        input: true,
        allowEmpty: true,
        value: item.admin_note || "",
        placeholder: t("fb_reply_ph"),
        maxLength: 1000,
        confirmText: t("save"),
      });
      if (note === null) return;
      const changes = { admin_note: note.trim() };
      // Responder a algo nuevo lo pasa a "en revisión" automáticamente
      if (item.status === "new" && changes.admin_note) changes.status = "reviewing";
      this.updateItem(item.id, changes);
    } else if (button.dataset.fbaction === "delete") {
      const ok = await dialog({ title: t("fb_delete_title"), text: item.title, confirmText: t("delete"), danger: true });
      if (!ok) return;
      try {
        await api(`/admin/feedback/${encodeURIComponent(item.id)}`, { method: "DELETE" });
        toast(t("fb_deleted"), "success");
        this.loadAdmin();
      } catch (error) {
        toast(this.errorText(error), "error");
      }
    }
  },

  async updateItem(id, changes, control) {
    if (control) control.disabled = true;
    try {
      const updated = await api(`/admin/feedback/${encodeURIComponent(id)}`, { method: "PATCH", body: changes });
      const index = this.admin.items.findIndex((item) => item.id === id);
      if (index >= 0) this.admin.items[index] = { ...this.admin.items[index], ...updated };
      toast(t("fb_updated"), "success", 1800);
      // Si el filtro actual ya no incluye el elemento, se recarga la lista
      if (this.admin.status && changes.status && changes.status !== this.admin.status) this.loadAdmin();
      else this.renderAdmin();
    } catch (error) {
      toast(this.errorText(error), "error");
      this.renderAdmin();
    } finally {
      if (control) control.disabled = false;
    }
  },
};
