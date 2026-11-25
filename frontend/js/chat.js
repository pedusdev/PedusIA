/* =====================================================================
   PedusGPT — Chat: selector de modelo, mensajes, streaming SSE y acciones
   ===================================================================== */

const ULTRA_MODEL = "pedus-gpt-2-pro-ultra";

const MODELS = [
  { id: "pedus-gpt-2", name: "PedusGPT 2", icon: "⚡", descKey: "model_basic_desc" },
  { id: "pedus-gpt-2-pro", name: "PedusGPT 2 PRO", icon: "🚀", descKey: "model_pro_desc" },
  { id: ULTRA_MODEL, name: "PedusGPT 2 PRO ULTRA", icon: "👑", descKey: "model_ultra_desc", ultra: true },
];

/* Modelos Labs (de prueba, solo admin y owner): llegan en el perfil desde el servidor */
const LABS_META = {
  "pedus-gpt-3-preview": { icon: "🧪", descKey: "model_labs_preview_desc" },
  "pedus-gpt-3-reasoning": { icon: "🔬", descKey: "model_labs_reasoning_desc" },
  "pedus-gpt-3-flash": { icon: "✨", descKey: "model_labs_flash_desc" },
};

/** Modelos que puede elegir el usuario actual (los públicos + los Labs si es admin) */
function allModels() {
  const labs = (App.profile && Array.isArray(App.profile.labs) ? App.profile.labs : []).map((model) => ({
    id: model.id,
    name: model.name,
    icon: (LABS_META[model.id] || {}).icon || "🧪",
    descKey: (LABS_META[model.id] || {}).descKey || "model_labs_preview_desc",
    labs: true,
  }));
  return [...MODELS, ...labs];
}

/* ===================================================================== */
/* Selector de modelo (sidebar + inline en el compositor)                 */
/* ===================================================================== */
const ModelSelector = {
  selected: "pedus-gpt-2",
  containers: ["#model-selector-sidebar", "#model-selector-inline"],

  get current() {
    return allModels().find((m) => m.id === this.selected) || MODELS[0];
  },

  setInitial() {
    const saved = localStorage.getItem("pedus_model");
    let model = saved || (App.profile && App.profile.default_model) || "pedus-gpt-2";
    if (!allModels().some((m) => m.id === model)) model = "pedus-gpt-2";
    if (model === ULTRA_MODEL && !App.hasUltra) model = "pedus-gpt-2";
    this.selected = model;
    this.render();
  },

  select(id, { silent = false } = {}) {
    const model = allModels().find((m) => m.id === id);
    if (!model) return;
    if (model.ultra && !App.hasUltra) {
      toast(t("model_locked"), "info");
      Settings.openPlanModal();
      return;
    }
    this.selected = id;
    localStorage.setItem("pedus_model", id);
    this.render();
    if (!silent) toast(t("model_selected", { name: model.name }), "info", 1800);
  },

  render() {
    const model = this.current;
    this.containers.forEach((selector) => {
      const container = $(selector);
      if (!container) return;
      container.innerHTML = "";
      const trigger = document.createElement("button");
      trigger.type = "button";
      trigger.className = "model-trigger";
      trigger.setAttribute("aria-haspopup", "menu");
      trigger.setAttribute("aria-expanded", "false");
      trigger.title = t("model_label");
      trigger.innerHTML = `<span class="model-icon">${model.icon}</span><span class="model-name"></span>${Icons.chevronDown}`;
      trigger.querySelector(".model-name").textContent = model.name;
      trigger.addEventListener("click", () => this.openMenu(trigger));
      container.appendChild(trigger);
    });

    // Indicador sutil del modelo activo en la cabecera
    const badge = $("#active-model-badge");
    if (badge) {
      badge.textContent = `${model.icon} ${model.name}`;
      badge.classList.toggle("ultra", !!model.ultra);
      badge.classList.toggle("labs", !!model.labs);
      badge.classList.toggle("priority", App.hasUltra);
    }
  },

  openMenu(anchor) {
    const wrap = document.createElement("div");
    wrap.className = "model-menu";
    const usage = App.profile && App.profile.ultra;

    let labsHeader = false;
    allModels().forEach((model) => {
      if (model.labs && !labsHeader) {
        // Separador de la categoría Labs (solo la ven admin y owner)
        labsHeader = true;
        const head = document.createElement("div");
        head.className = "model-section labs";
        head.innerHTML = `<span class="model-section-title"></span><span class="model-section-sub"></span>`;
        head.querySelector(".model-section-title").textContent = `🧪 ${t("labs_title")}`;
        head.querySelector(".model-section-sub").textContent = t("labs_sub");
        wrap.appendChild(head);
      }
      const locked = model.ultra && !App.hasUltra;
      const option = document.createElement("button");
      option.type = "button";
      option.setAttribute("role", "menuitemradio");
      option.setAttribute("aria-checked", String(model.id === this.selected));
      option.className = `model-option${model.ultra ? " ultra" : ""}${model.labs ? " labs" : ""}${model.id === this.selected ? " selected" : ""}${locked ? " locked" : ""}`;
      if (locked) option.title = t("model_locked");

      let usageLine = "";
      if (model.ultra && !locked && usage) {
        usageLine = usage.unlimited
          ? `<span class="model-usage">∞</span>`
          : `<span class="model-usage">${usage.used}/${usage.limit}</span>`;
      }
      option.innerHTML = `
        <span class="model-icon">${model.icon}</span>
        <span class="model-option-text">
          <span class="model-option-name"><span class="mo-name"></span>${model.ultra ? '<span class="badge badge-gold badge-xs">MAX</span>' : ""}${model.labs ? '<span class="badge badge-labs badge-xs">LABS</span>' : ""}${locked ? `<span class="model-lock">${Icons.lock}</span>` : ""}</span>
          <span class="model-option-desc"></span>
          ${usageLine}
        </span>
        <span class="model-check">${Icons.check}</span>`;
      option.querySelector(".mo-name").textContent = model.name;
      option.querySelector(".model-option-desc").textContent = locked ? t("model_locked") : t(model.descKey);
      option.addEventListener("click", () => {
        Popover.close();
        this.select(model.id);
      });
      wrap.appendChild(option);
    });
    Popover.open(anchor, wrap);
  },
};

/* ===================================================================== */
/* Chat                                                                   */
/* ===================================================================== */
const Chat = {
  currentId: null,
  messages: [], // { id, role, content, file_url, file_type, file_name, liked, el, contentEl }
  streaming: false,
  abortController: null,
  editing: null,
  autoScroll: true,
  openToken: 0,
  renderPending: false,

  init() {
    const input = $("#message-input");
    input.addEventListener("input", () => { this.autoResize(); this.updateSendState(); Skills.handleInput(); });
    input.addEventListener("blur", () => setTimeout(() => Skills.hideSuggest(), 120));
    input.addEventListener("keydown", (event) => {
      // Sugerencias de skills ("/") tienen prioridad sobre Enter
      if (Skills.handleKeydown(event)) return;
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        this.send();
      }
    });

    $("#send-btn").addEventListener("click", () => {
      if (this.streaming) this.stop();
      else this.send();
    });

    $("#suggestions").addEventListener("click", (event) => {
      const card = event.target.closest(".suggestion-card");
      if (!card) return;
      input.value = t(card.dataset.prompt);
      this.autoResize();
      this.updateSendState();
      input.focus();
    });

    $("#message-list").addEventListener("click", (event) => this.handleAction(event));

    const scroller = $("#messages");
    scroller.addEventListener("scroll", () => {
      const distance = scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight;
      this.autoScroll = distance < 80;
      $("#scroll-bottom-btn").hidden = this.autoScroll || !this.messages.length;
      $(".chat-header").classList.toggle("scrolled", scroller.scrollTop > 4);
    }, { passive: true });

    $("#scroll-bottom-btn").addEventListener("click", () => this.scrollToBottom(true, true));
    $("#cancel-edit-btn").addEventListener("click", () => this.cancelEdit());
    $("#export-btn").addEventListener("click", (event) => Exporter.openMenu(event.currentTarget, this.currentId));

    document.addEventListener("languagechange", () => {
      this.updateGreeting();
      this.setStreaming(this.streaming);
      ModelSelector.render();
    });

    this.updateGreeting();
    this.updateSendState();
  },

  /* ------------------------------------------------------------------ */
  /* Estado general                                                      */
  /* ------------------------------------------------------------------ */
  reset() {
    this.stop();
    this.openToken += 1;
    this.currentId = null;
    this.messages = [];
    $("#message-list").innerHTML = "";
    this.cancelEdit(false);
    this.showEmpty(true);
    $("#chat-title").textContent = "PedusGPT";
    Files.clear();
    Voice.stopSpeaking();
    Skills.resetSelection();
  },

  newConversation() {
    App.showSection("chat");
    this.reset();
    Sidebar.setActive(null);
    if (location.hash) history.replaceState(null, "", location.pathname);
    Sidebar.closeMobile();
    $("#message-input").focus();
  },

  updateGreeting() {
    const name = (App.profile && App.profile.display_name) || "";
    $("#greeting-text").textContent = t("greeting", { name: name.split(" ")[0] || "👋" });
  },

  showEmpty(empty) {
    $("#empty-state").hidden = !empty;
    $("#export-btn").hidden = empty;
    $("#scroll-bottom-btn").hidden = true;
  },

  autoResize() {
    const input = $("#message-input");
    input.style.height = "auto";
    input.style.height = `${input.scrollHeight}px`;
  },

  updateSendState() {
    const button = $("#send-btn");
    if (this.streaming) { button.disabled = false; return; }
    const hasText = $("#message-input").value.trim().length > 0;
    button.disabled = Files.uploading || (!hasText && !Files.ready().length);
  },

  setStreaming(streaming) {
    this.streaming = streaming;
    const button = $("#send-btn");
    button.classList.toggle("stop", streaming);
    button.innerHTML = streaming ? Icons.stop : Icons.send;
    button.title = t(streaming ? "stop" : "send");
    button.setAttribute("aria-label", button.title);
    document.title = streaming ? `PedusGPT — ${t("writing_title")}` : `PedusGPT — ${t("app_tagline")}`;
    this.updateSendState();
  },

  scrollToBottom(force = false, smooth = false) {
    if (!force && !this.autoScroll) return;
    const scroller = $("#messages");
    scroller.scrollTo({ top: scroller.scrollHeight, behavior: smooth ? "smooth" : "auto" });
  },

  /* ------------------------------------------------------------------ */
  /* Abrir conversaciones                                                */
  /* ------------------------------------------------------------------ */
  async open(id) {
    App.showSection("chat");
    if (!id || id === this.currentId) {
      if (id) { history.replaceState(null, "", `#/c/${id}`); Sidebar.setActive(id); }
      return;
    }
    this.reset();
    const token = this.openToken;
    this.currentId = id;
    Sidebar.setActive(id);
    history.replaceState(null, "", `#/c/${id}`);
    const conv = Sidebar.find(id);
    $("#chat-title").textContent = (conv && conv.title) || t("new_chat");
    this.showEmpty(false);
    this.showSkeleton();

    try {
      const data = await api(`/conversations/${id}/messages`);
      if (token !== this.openToken) return; // el usuario cambió de conversación mientras cargaba
      $("#message-list").innerHTML = "";
      if (data.conversation && data.conversation.title) $("#chat-title").textContent = data.conversation.title;
      (data.messages || []).forEach((row) => this.appendMessage({ ...row }, { animate: false }));
      if (!this.messages.length) this.showEmpty(true);
      this.updateLastClass();
      requestAnimationFrame(() => this.scrollToBottom(true));
    } catch (error) {
      if (token !== this.openToken) return;
      if (error.status === 404) {
        Sidebar.remove(id);
        this.newConversation();
      } else {
        $("#message-list").innerHTML = "";
        toast(t("error_load"), "error");
      }
    }
  },

  openFromHash() {
    const match = location.hash.match(/^#\/c\/([0-9a-f-]{36})$/i);
    if (match && Sidebar.find(match[1])) this.open(match[1]);
  },

  showSkeleton() {
    const list = $("#message-list");
    list.innerHTML = "";
    for (let i = 0; i < 3; i += 1) {
      const user = document.createElement("div");
      user.className = "skeleton skeleton-bubble-user";
      const ai = document.createElement("div");
      ai.className = "skeleton-message";
      ai.innerHTML = '<div class="skeleton skeleton-avatar"></div><div class="skeleton-lines"><div class="skeleton skeleton-line" style="width:92%"></div><div class="skeleton skeleton-line" style="width:76%"></div><div class="skeleton skeleton-line" style="width:54%"></div></div>';
      list.append(user, ai);
    }
  },

  /* ------------------------------------------------------------------ */
  /* Renderizado de mensajes                                             */
  /* ------------------------------------------------------------------ */
  actionButton(action, icon, labelKey) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "icon-btn";
    button.dataset.action = action;
    button.title = t(labelKey);
    button.setAttribute("aria-label", t(labelKey));
    button.innerHTML = Icons[icon];
    return button;
  },

  /** Adjuntos de un mensaje: lista nueva (files) o el adjunto único de versiones anteriores */
  messageFiles(msg) {
    if (Array.isArray(msg.files) && msg.files.length) return msg.files.filter((f) => f && f.file_name);
    if (msg.file_url || msg.file_name) return [{ file_url: msg.file_url, file_type: msg.file_type, file_name: msg.file_name }];
    return [];
  },

  buildAttachment(msg) {
    const files = this.messageFiles(msg);
    if (!files.length) return null;
    const safe = (url) => (url && (/^https:\/\//i.test(url) || url.startsWith("blob:")) ? url : "");
    const images = files.filter((f) => (f.file_type || "").startsWith("image/") && safe(f.file_url));
    const others = files.filter((f) => !images.includes(f));
    const wrap = document.createElement("div");
    wrap.className = "message-attachment";

    if (images.length) {
      const grid = document.createElement("div");
      grid.className = `attachment-grid count-${Math.min(images.length, 4)}`;
      images.forEach((file, index) => {
        const img = document.createElement("img");
        img.src = safe(file.file_url);
        img.alt = file.file_name || "";
        img.title = file.file_name || "";
        img.loading = "lazy";
        img.addEventListener("click", () => Lightbox.open(images.map((f) => ({ url: safe(f.file_url), name: f.file_name })), index));
        grid.appendChild(img);
      });
      wrap.appendChild(grid);
    }
    others.forEach((file) => {
      const url = safe(file.file_url);
      const chip = document.createElement("a");
      chip.className = "file-chip";
      if (url) { chip.href = url; chip.target = "_blank"; chip.rel = "noopener noreferrer"; }
      chip.innerHTML = Icons.file;
      const name = document.createElement("span");
      name.textContent = file.file_name || "archivo";
      chip.appendChild(name);
      wrap.appendChild(chip);
    });
    return wrap;
  },

  createMessageElement(msg, { typing = false } = {}) {
    const el = document.createElement("div");
    el.className = `message message-${msg.role === "user" ? "user" : "ai"}`;
    const body = document.createElement("div");
    body.className = "message-body";
    const actions = document.createElement("div");
    actions.className = "message-actions";

    if (msg.role === "user") {
      const attachment = this.buildAttachment(msg);
      if (attachment) body.appendChild(attachment);
      if (msg.content) {
        const bubble = document.createElement("div");
        bubble.className = "bubble bubble-user";
        bubble.textContent = msg.content; // texto plano: nunca HTML del usuario
        body.appendChild(bubble);
        msg.contentEl = bubble;
      }
      actions.append(this.actionButton("copy", "copy", "copy"), this.actionButton("edit", "edit", "edit"));
    } else {
      const avatar = document.createElement("img");
      avatar.className = "message-avatar";
      avatar.src = "/assets/logo.png";
      avatar.alt = "PedusGPT";
      el.appendChild(avatar);

      const bubble = document.createElement("div");
      bubble.className = "bubble bubble-ai";
      // Razonamiento guardado (plegado) y skills usadas
      if (!typing && (msg.reasoning || msg.effort)) {
        bubble.appendChild(Reasoning.createBlock(msg));
        bubble.classList.add("has-think");
      }
      const content = document.createElement("div");
      content.className = "markdown";
      if (typing) {
        content.innerHTML = `<div class="typing"><span class="typing-dots"><span></span><span></span><span></span></span><span>${escapeHtml(t("thinking"))}</span></div>`;
      } else {
        Markdown.render(content, msg.content);
      }
      bubble.appendChild(content);
      body.appendChild(bubble);
      msg.contentEl = content;
      msg.bubbleEl = bubble;
      if (!typing && Array.isArray(msg.skills) && msg.skills.length) Skills.renderUsed(msg, msg.skills);
      // Fuentes de la búsqueda web (y citas [n] enlazadas)
      if (!typing && Array.isArray(msg.sources) && msg.sources.length) WebSearch.renderSources(msg, msg.sources);

      const like = this.actionButton("like", "thumbsUp", "like");
      const dislike = this.actionButton("dislike", "thumbsDown", "dislike");
      if (msg.liked === true) like.classList.add("liked");
      if (msg.liked === false) dislike.classList.add("disliked");
      actions.append(
        this.actionButton("copy", "copy", "copy"),
        this.actionButton("regenerate", "refresh", "regenerate"),
        like,
        dislike,
        this.actionButton("speak", "volume", "listen"),
      );
      if (typing) actions.hidden = true;
    }
    body.appendChild(actions);
    msg.actionsEl = actions;
    el.appendChild(body);
    if (msg.id) el.dataset.id = msg.id;
    return el;
  },

  appendMessage(msg, { animate = true, typing = false } = {}) {
    const el = this.createMessageElement(msg, { typing });
    if (animate) el.classList.add("message-enter");
    msg.el = el;
    this.messages.push(msg);
    $("#message-list").appendChild(el);
    this.updateLastClass();
    return msg;
  },

  removeMessage(msg) {
    if (!msg) return;
    const index = this.messages.indexOf(msg);
    if (index >= 0) this.messages.splice(index, 1);
    if (msg.el) msg.el.remove();
    this.updateLastClass();
  },

  /** Solo el último mensaje de la IA muestra "Regenerar" y acciones visibles */
  updateLastClass() {
    const lastAi = [...this.messages].reverse().find((m) => m.role === "assistant");
    this.messages.forEach((m) => {
      if (!m.el) return;
      m.el.classList.toggle("last", m === lastAi && m === this.messages[this.messages.length - 1]);
      const regen = m.el.querySelector('[data-action="regenerate"]');
      if (regen) regen.hidden = m !== this.messages[this.messages.length - 1];
    });
  },

  findMessage(el) {
    return this.messages.find((m) => m.el === el);
  },

  /** Asigna ids reales a los mensajes que aún no los tienen */
  async syncIds() {
    if (!this.currentId) return;
    try {
      const data = await api(`/conversations/${this.currentId}/messages`);
      const rows = data.messages || [];
      if (rows.length !== this.messages.length) return;
      rows.forEach((row, index) => {
        const msg = this.messages[index];
        if (msg.role === row.role) {
          msg.id = row.id;
          if (msg.el) msg.el.dataset.id = row.id;
        }
      });
    } catch (_) { /* silencioso */ }
  },

  /* ------------------------------------------------------------------ */
  /* Enviar                                                              */
  /* ------------------------------------------------------------------ */
  async send() {
    if (this.streaming || Files.uploading) return;
    const input = $("#message-input");
    const text = input.value.trim();
    const files = Files.ready();
    if (!text && !files.length) return;

    if (ModelSelector.selected === ULTRA_MODEL && !App.hasUltra) {
      Settings.openPlanModal();
      return;
    }

    // Edición: borrar el mensaje editado y todo lo posterior
    if (this.editing) {
      const target = this.editing.message;
      try {
        if (!target.id) await this.syncIds();
        if (target.id) {
          await api(`/conversations/${this.currentId}/messages?from_id=${encodeURIComponent(target.id)}`, { method: "DELETE" });
        }
      } catch (error) {
        toast(errorMessage(error), "error");
        return;
      }
      const index = this.messages.indexOf(target);
      if (index >= 0) this.messages.splice(index).forEach((m) => m.el && m.el.remove());
      this.cancelEdit(false);
    }

    // Crear la conversación si es nueva
    let isFirst = this.messages.length === 0;
    if (!this.currentId) {
      try {
        const conv = await api("/conversations", { method: "POST", body: { model: ModelSelector.selected } });
        this.currentId = conv.id;
        Sidebar.upsert(conv);
        Sidebar.setActive(conv.id);
        history.replaceState(null, "", `#/c/${conv.id}`);
        $("#chat-title").textContent = conv.title || t("new_chat");
        isFirst = true;
      } catch (error) {
        toast(errorMessage(error), "error");
        return;
      }
    }

    const userMsg = {
      id: null,
      role: "user",
      content: text,
      file_url: files.length ? files[0].file_url : null,
      file_type: files.length ? files[0].file_type : null,
      file_name: files.length ? files[0].file_name : null,
      files: files.map((f) => ({ id: f.id, file_url: f.file_url, file_type: f.file_type, file_name: f.file_name, file_size: f.file_size })),
    };
    this.showEmpty(false);
    this.appendMessage(userMsg);
    input.value = "";
    this.autoResize();
    Files.clear();
    this.autoScroll = true;
    this.scrollToBottom(true);

    const conversationId = this.currentId;
    const ok = await this.stream({
      message: text,
      fileIds: files.map((f) => f.id),
      userMsg,
      restore: { text, files },
    });
    if (ok && isFirst) this.generateTitle(conversationId, text || files.map((f) => f.file_name).join(", "));
  },

  stop() {
    if (this.abortController) {
      this.abortController.abort();
      this.abortController = null;
    }
  },

  /**
   * Envía la petición de streaming y va pintando la respuesta.
   * Devuelve true si se llegó a recibir respuesta.
   */
  async stream({ message = "", fileIds = [], regenerate = false, userMsg = null, restore = null, restoreMessage = null }) {
    const conversationId = this.currentId;
    const model = ModelSelector.selected;
    const thinking = Reasoning.payload();
    const skills = Skills.payload();
    const aiMsg = this.appendMessage({ id: null, role: "assistant", content: "", liked: null }, { typing: true });
    if (thinking.think) Reasoning.attachLive(aiMsg, thinking.effort);
    this.scrollToBottom(true);
    this.setStreaming(true);
    const controller = new AbortController();
    this.abortController = controller;

    let response;
    try {
      response = await api("/chat/stream", {
        method: "POST",
        body: {
          conversation_id: conversationId, message, model, files: fileIds, regenerate,
          ...thinking, ...skills, ...WebSearch.payload(),
        },
        raw: true,
        signal: controller.signal,
      });
    } catch (error) {
      this.setStreaming(false);
      this.abortController = null;
      // El usuario cambió de conversación mientras tanto: no tocar la UI nueva
      if (conversationId !== this.currentId) return false;
      this.removeMessage(aiMsg);
      if (error.name === "AbortError") {
        if (restoreMessage) this.appendMessage(restoreMessage, { animate: false });
        return false;
      }
      // El backend rechazó la petición antes de guardar nada: deshacer en la UI
      if (userMsg) {
        this.removeMessage(userMsg);
        // Un mensaje borrado por la moderación NO se devuelve al cuadro de texto
        const blocked = error.code === "moderated" || error.code === "banned";
        if (restore && !blocked) {
          $("#message-input").value = restore.text;
          this.autoResize();
          if (restore.files && restore.files.length) Files.setPending(restore.files);
        }
        if (!this.messages.length) this.showEmpty(true);
      }
      if (restoreMessage) this.appendMessage(restoreMessage, { animate: false });
      this.handleRequestError(error);
      return false;
    }

    let aborted = false;
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let boundary;
        while ((boundary = buffer.indexOf("\n\n")) !== -1) {
          const rawEvent = buffer.slice(0, boundary);
          buffer = buffer.slice(boundary + 2);
          const line = rawEvent.split("\n").find((l) => l.startsWith("data: "));
          if (!line) continue;
          let event;
          try { event = JSON.parse(line.slice(6)); } catch (_) { continue; }
          this.handleStreamEvent(event, aiMsg, userMsg);
        }
      }
    } catch (error) {
      if (error.name === "AbortError") aborted = true;
      else if (!aiMsg.errorMessage) aiMsg.errorMessage = t("error_network");
    } finally {
      this.setStreaming(false);
      if (this.abortController === controller) this.abortController = null;
    }

    // Si el usuario cambió de conversación mientras tanto, no tocar la UI
    if (conversationId !== this.currentId) return true;

    this.finalizeAiMessage(aiMsg, { stopped: aborted });
    if (aborted && aiMsg.content) setTimeout(() => this.syncIds(), 1200);
    if (aiMsg.errorMessage) toast(aiMsg.errorMessage, "error");
    Sidebar.touch(conversationId);
    return true;
  },

  handleStreamEvent(event, aiMsg, userMsg) {
    // Búsqueda web: "search", "sources", "search_limit", "search_failed"
    if (WebSearch.handleEvent(event, aiMsg)) {
      this.scrollToBottom();
      return;
    }
    switch (event.type) {
      case "moderation":
        this.showModeration(event);
        break;
      case "start":
        if (userMsg && event.user_message_id) {
          userMsg.id = event.user_message_id;
          if (userMsg.el) userMsg.el.dataset.id = userMsg.id;
        }
        if (event.ultramax && App.profile) {
          App.profile.ultramax = { ...(App.profile.ultramax || {}), ...event.ultramax };
          const left = event.ultramax.remaining;
          if (typeof left === "number" && left <= 3) toast(t("ultramax_remaining", { n: left }), "warning", 4000);
        }
        if (event.ultra && App.profile) {
          App.profile.ultra = { ...App.profile.ultra, ...event.ultra };
          const remaining = event.ultra.remaining;
          if (typeof remaining === "number" && remaining <= 5) {
            toast(t("ultra_remaining", { n: remaining }), "warning", 4000);
          }
        }
        break;
      case "token":
        if (!aiMsg.content) {
          Chat.setVisionStatus(aiMsg, 0);
          Reasoning.answerStarted(aiMsg);
          Skills.setRouting(aiMsg, false);
          WebSearch.setSearching(aiMsg, null);
        }
        aiMsg.content += event.content || "";
        this.scheduleRender(aiMsg);
        break;
      case "reasoning":
        Skills.setRouting(aiMsg, false);
        Reasoning.append(aiMsg, event.content || "");
        this.scrollToBottom();
        break;
      case "phase":
        Reasoning.setPhase(aiMsg, event.phase);
        break;
      case "waiting":
        Reasoning.setWaiting(aiMsg, event.seconds);
        break;
      case "vision":
        // El servidor está preparando las imágenes para la IA
        Chat.setVisionStatus(aiMsg, event.images || 1);
        break;
      case "vision_failed":
        Chat.setVisionStatus(aiMsg, 0);
        toast(t("vision_failed"), "warning", 4000);
        break;
      case "skills_routing":
        Skills.setRouting(aiMsg, true);
        break;
      case "skills":
        Skills.setRouting(aiMsg, false);
        Skills.renderUsed(aiMsg, event.skills, !!event.auto);
        break;
      case "done":
        if (event.message_id) {
          aiMsg.id = event.message_id;
          aiMsg.el.dataset.id = aiMsg.id;
        }
        Reasoning.finish(aiMsg, { thinkingMs: event.thinking_ms });
        break;
      case "error":
        if (event.message_id) {
          aiMsg.id = event.message_id;
          aiMsg.el.dataset.id = aiMsg.id;
        }
        aiMsg.errorMessage = event.status === 429 ? t("rate_limit_general") : t("error_generic");
        break;
      default:
        break; // "thinking": el indicador de escritura ya está visible
    }
  },

  /** Indicador "Mirando N imágenes…" dentro de la burbuja (0 = quitarlo) */
  setVisionStatus(msg, count) {
    if (!msg || !msg.bubbleEl) return;
    let row = msg.bubbleEl.querySelector(".vision-status");
    if (!count) { if (row) row.remove(); return; }
    if (!row) {
      row = document.createElement("div");
      row.className = "vision-status";
      row.setAttribute("role", "status");
      msg.bubbleEl.insertBefore(row, msg.contentEl || null);
    }
    row.innerHTML = `<span class="vision-eye">${Icons.image || "👁"}</span><span></span>`;
    row.lastChild.textContent = t("vision_looking", { n: count });
    this.scrollToBottom();
  },

  /** Repinta el markdown como mucho una vez por frame */
  scheduleRender(aiMsg) {
    if (this.renderPending) return;
    this.renderPending = true;
    requestAnimationFrame(() => {
      this.renderPending = false;
      // Si la respuesta ya terminó, no volver a pintar el cursor de escritura
      if (!aiMsg.contentEl || !aiMsg.content || aiMsg.finalized) return;
      Markdown.render(aiMsg.contentEl, aiMsg.content, { streaming: true });
      WebSearch.linkCitations(aiMsg);
      this.scrollToBottom();
    });
  },

  finalizeAiMessage(aiMsg, { stopped = false } = {}) {
    this.renderPending = false;
    aiMsg.finalized = true;
    Skills.setRouting(aiMsg, false);
    WebSearch.setSearching(aiMsg, null);
    Reasoning.finish(aiMsg, { stopped });
    if (!aiMsg.content) {
      if (aiMsg.errorMessage) {
        aiMsg.bubbleEl.classList.add("error");
        aiMsg.contentEl.textContent = aiMsg.errorMessage;
        aiMsg.actionsEl.hidden = false;
        $$('[data-action]:not([data-action="regenerate"])', aiMsg.actionsEl).forEach((b) => { b.hidden = true; });
        aiMsg.failed = true;
      } else {
        this.removeMessage(aiMsg);
      }
    } else {
      Markdown.render(aiMsg.contentEl, aiMsg.content);
      WebSearch.linkCitations(aiMsg);
      aiMsg.actionsEl.hidden = false;
    }
    this.updateLastClass();
    this.scrollToBottom();
  },

  handleRequestError(error) {
    const limit = (App.config && App.config.ultra_daily_limit) || 30;
    if (error.code === "rate_limit" && error.data && error.data.feature === "ultramax") {
      if (App.profile && App.profile.ultramax) {
        App.profile.ultramax.remaining = 0;
        App.profile.ultramax.used = App.profile.ultramax.limit;
      }
      dialog({
        icon: "⏳",
        title: t("ultramax_limit_title"),
        text: t("ultramax_limit_text", { limit: (App.config && App.config.ultramax_daily_limit) || 10 }),
        confirmText: t("understood"),
        hideCancel: true,
      });
      return;
    }
    if (error.code === "rate_limit") {
      if (App.profile && App.profile.ultra) {
        App.profile.ultra.remaining = 0;
        App.profile.ultra.used = App.profile.ultra.limit;
      }
      dialog({
        icon: "⏳",
        title: t("rate_limit_title"),
        text: t("rate_limit_text", { limit }),
        confirmText: t("understood"),
        hideCancel: true,
      });
      return;
    }
    if (error.code === "needs_max") {
      Settings.openPlanModal();
      return;
    }
    if (error.code === "labs_only") {
      // Modelo Labs sin permiso (p. ej. ya no eres admin): volver al modelo normal
      toast(t("labs_only"), "warning");
      ModelSelector.select("pedus-gpt-2", { silent: true });
      return;
    }
    if (error.code === "moderated") {
      this.showModeration({ ...((error.data && error.data.moderation) || {}), action: "block" });
      return;
    }
    // "banned": api() ya ha mostrado la pantalla de cuenta suspendida
    if (error.code === "banned" || error.status === 401) return;
    toast(errorMessage(error), "error");
  },

  /**
   * Resultado de la moderación automática:
   *  - support: mensaje de apoyo con teléfonos de ayuda (nunca castiga)
   *  - warn: aviso suave (la respuesta sigue)
   *  - block: el mensaje se ha borrado; se avisa de cuántos avisos quedan antes de suspender
   */
  showModeration(info = {}) {
    const action = info.action || "warn";
    if (action === "support") {
      dialog({
        icon: "💙",
        title: t("mod_support_title"),
        text: `${t("mod_support_text")}\n\n${info.helplines || t("mod_support_lines")}`,
        confirmText: t("mod_support_ok"),
        hideCancel: true,
      });
      return;
    }
    if (action === "warn") {
      toast(t("mod_warn_toast"), "warning", 6000);
      return;
    }
    const strikes = Number(info.strikes) || 0;
    const banAt = Number(info.ban_at) || 3;
    const left = Math.max(0, banAt - strikes);
    const category = info.category ? t(`mod_cat_${info.category}`) : "";
    let text = t("mod_block_text");
    if (category && !category.startsWith("mod_cat_")) text += `\n\n${t("mod_block_category", { category })}`;
    if (strikes > 0) text += `\n\n${left > 0 ? t("mod_block_strikes", { n: strikes, max: banAt, left }) : t("mod_block_last")}`;
    dialog({ icon: "🛑", title: t("mod_block_title"), text, confirmText: t("understood"), hideCancel: true });
  },

  async generateTitle(conversationId, text) {
    if (!text) return;
    try {
      const { title } = await api("/chat/title", {
        method: "POST",
        body: { message: text.slice(0, 1500), conversation_id: conversationId },
      });
      Sidebar.updateTitle(conversationId, title);
      if (conversationId === this.currentId) $("#chat-title").textContent = title;
    } catch (_) { /* el título por defecto se queda */ }
  },

  /* ------------------------------------------------------------------ */
  /* Acciones sobre mensajes                                             */
  /* ------------------------------------------------------------------ */
  async handleAction(event) {
    const button = event.target.closest("[data-action]");
    if (!button) return;
    const action = button.dataset.action;

    if (action === "copy-code") {
      const code = button.closest(".code-block").querySelector("code");
      if (await copyToClipboard(code.innerText)) {
        const label = button.querySelector("span");
        button.classList.add("copied");
        label.textContent = t("copied");
        setTimeout(() => { button.classList.remove("copied"); label.textContent = t("copy_code"); }, 2000);
      }
      return;
    }

    const msg = this.findMessage(button.closest(".message"));
    if (!msg) return;

    switch (action) {
      case "copy":
        if (await copyToClipboard(msg.content || msg.file_name || "")) {
          toast(t("copied"), "success", 2000);
          button.innerHTML = Icons.check;
          setTimeout(() => { button.innerHTML = Icons.copy; }, 1500);
        }
        break;
      case "regenerate":
        this.regenerate();
        break;
      case "like":
      case "dislike":
        this.feedback(msg, action === "like", button);
        break;
      case "speak":
        Voice.toggleSpeak(msg.content, button);
        break;
      case "edit":
        this.startEdit(msg);
        break;
      default:
        break;
    }
  },

  async regenerate() {
    if (this.streaming || !this.currentId) return;
    if (ModelSelector.selected === ULTRA_MODEL && !App.hasUltra) { Settings.openPlanModal(); return; }
    const last = this.messages[this.messages.length - 1];
    let removed = null;
    if (last && last.role === "assistant") {
      removed = last.failed ? null : { ...last, el: null };
      this.removeMessage(last);
    }
    if (!this.messages.some((m) => m.role === "user")) return;
    await this.stream({ regenerate: true, restoreMessage: removed });
  },

  async feedback(msg, positive, button) {
    if (!msg.id) await this.syncIds();
    if (!msg.id) return;
    const value = positive ? (msg.liked === true ? null : true) : (msg.liked === false ? null : false);
    try {
      await api(`/messages/${msg.id}/feedback`, { method: "PATCH", body: { liked: value } });
      msg.liked = value;
      const like = msg.el.querySelector('[data-action="like"]');
      const dislike = msg.el.querySelector('[data-action="dislike"]');
      like.classList.toggle("liked", value === true);
      dislike.classList.toggle("disliked", value === false);
      button.classList.remove("pop");
      void button.offsetWidth; // reiniciar animación
      button.classList.add("pop");
      if (value !== null) toast(t("feedback_thanks"), "success", 2000);
    } catch (error) {
      toast(errorMessage(error), "error");
    }
  },

  startEdit(msg) {
    if (this.streaming) return;
    this.editing = { message: msg };
    const input = $("#message-input");
    input.value = msg.content || "";
    $("#edit-bar").hidden = false;
    this.messages.forEach((m) => m.el && m.el.classList.toggle("editing-target", m === msg));
    this.autoResize();
    this.updateSendState();
    input.focus();
    input.setSelectionRange(input.value.length, input.value.length);
  },

  cancelEdit(clearInput = true) {
    if (!this.editing) { $("#edit-bar").hidden = true; return; }
    this.editing = null;
    $("#edit-bar").hidden = true;
    if (clearInput) {
      $("#message-input").value = "";
      this.autoResize();
    }
    this.updateSendState();
  },
};

/* ===================================================================== */
/* Visor de imágenes a pantalla completa (varias imágenes con ← →)        */
/* ===================================================================== */
const Lightbox = {
  items: [],
  index: 0,
  el: null,

  open(items, index = 0) {
    this.items = items.filter((item) => item.url);
    if (!this.items.length) return;
    this.index = Math.max(0, Math.min(index, this.items.length - 1));
    if (!this.el) this.build();
    this.el.hidden = false;
    document.body.classList.add("lightbox-open");
    this.show();
    this.el.focus();
  },

  build() {
    const el = document.createElement("div");
    el.className = "lightbox";
    el.tabIndex = -1;
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-modal", "true");
    el.innerHTML = `
      <button type="button" class="lightbox-btn lightbox-close" aria-label="${escapeHtml(t("close"))}">${Icons.x}</button>
      <button type="button" class="lightbox-btn lightbox-prev" aria-label="←">‹</button>
      <figure class="lightbox-figure"><img alt=""><figcaption></figcaption></figure>
      <button type="button" class="lightbox-btn lightbox-next" aria-label="→">›</button>`;
    el.addEventListener("click", (event) => {
      if (event.target === el || event.target.closest(".lightbox-close")) this.close();
      else if (event.target.closest(".lightbox-prev")) this.step(-1);
      else if (event.target.closest(".lightbox-next")) this.step(1);
    });
    el.addEventListener("keydown", (event) => {
      if (event.key === "Escape") { event.stopPropagation(); this.close(); }
      else if (event.key === "ArrowLeft") this.step(-1);
      else if (event.key === "ArrowRight") this.step(1);
    });
    document.body.appendChild(el);
    this.el = el;
  },

  step(delta) {
    this.index = (this.index + delta + this.items.length) % this.items.length;
    this.show();
  },

  show() {
    const item = this.items[this.index];
    const img = this.el.querySelector("img");
    img.src = item.url;
    img.alt = item.name || "";
    const many = this.items.length > 1;
    this.el.querySelector("figcaption").textContent = `${item.name || ""}${many ? `  ·  ${this.index + 1}/${this.items.length}` : ""}`;
    this.el.querySelector(".lightbox-prev").hidden = !many;
    this.el.querySelector(".lightbox-next").hidden = !many;
  },

  close() {
    if (!this.el) return;
    this.el.hidden = true;
    document.body.classList.remove("lightbox-open");
  },
};
