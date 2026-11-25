/* =====================================================================
   PedusGPT — Subida de archivos (clip, arrastrar y soltar, pegar imagen)
   Varios adjuntos por mensaje (por defecto hasta 5): imágenes (jpg, png,
   gif, webp), PDF, .txt, .md, .csv — máx. 10 MB cada uno.
   Cada archivo se sube en cuanto se elige; se puede quitar uno a uno.
   ===================================================================== */

const Files = {
  items: [],          // { key, name, size, type, isImage, preview, status: "uploading"|"ready", result }
  nextKey: 1,

  ALLOWED_MIME: ["image/jpeg", "image/png", "image/gif", "image/webp", "application/pdf", "text/plain", "text/markdown", "text/csv"],
  ALLOWED_EXT: ["jpg", "jpeg", "png", "gif", "webp", "pdf", "txt", "md", "csv"],

  get maxBytes() {
    return ((App.config && App.config.max_upload_mb) || 10) * 1024 * 1024;
  },

  get maxFiles() {
    return (App.config && App.config.max_attachments) || 5;
  },

  /** true mientras algún archivo se está subiendo */
  get uploading() {
    return this.items.some((item) => item.status === "uploading");
  },

  /** Archivos ya subidos y listos para enviar (compatibilidad: el primero) */
  get pending() {
    const ready = this.ready();
    return ready.length ? ready[0] : null;
  },

  ready() {
    return this.items.filter((item) => item.status === "ready").map((item) => item.result);
  },

  init() {
    const input = $("#file-input");
    input.multiple = true;
    $("#attach-btn").addEventListener("click", () => input.click());
    input.addEventListener("change", () => {
      if (input.files && input.files.length) this.handleMany(Array.from(input.files));
      input.value = "";
    });

    // Arrastrar y soltar sobre el área de chat
    const area = $("#chat-area");
    const overlay = $("#drop-overlay");
    let depth = 0;
    area.addEventListener("dragenter", (event) => {
      if (!this.hasFiles(event)) return;
      event.preventDefault();
      depth += 1;
      overlay.hidden = false;
    });
    area.addEventListener("dragover", (event) => {
      if (this.hasFiles(event)) event.preventDefault();
    });
    area.addEventListener("dragleave", () => {
      depth = Math.max(0, depth - 1);
      if (!depth) overlay.hidden = true;
    });
    area.addEventListener("drop", (event) => {
      if (!this.hasFiles(event)) return;
      event.preventDefault();
      depth = 0;
      overlay.hidden = true;
      this.handleMany(Array.from(event.dataTransfer.files || []));
    });

    // Pegar imágenes con Ctrl+V (también varias a la vez)
    $("#message-input").addEventListener("paste", (event) => {
      const items = event.clipboardData ? Array.from(event.clipboardData.items) : [];
      const files = items.filter((item) => item.kind === "file").map((item) => item.getAsFile()).filter(Boolean);
      if (files.length) {
        event.preventDefault();
        this.handleMany(files);
      }
    });
  },

  hasFiles(event) {
    return event.dataTransfer && Array.from(event.dataTransfer.types || []).includes("Files");
  },

  validate(file) {
    const ext = (file.name.split(".").pop() || "").toLowerCase();
    if (!this.ALLOWED_MIME.includes(file.type) && !this.ALLOWED_EXT.includes(ext)) return t("file_type_invalid");
    if (file.size > this.maxBytes) return t("file_too_big");
    if (file.size === 0) return t("file_type_invalid");
    return null;
  },

  /** Añade varios archivos respetando el máximo por mensaje */
  handleMany(files) {
    if (!App.profile || !files.length) return;
    const free = this.maxFiles - this.items.length;
    if (free <= 0) {
      toast(t("file_max_reached", { n: this.maxFiles }), "info");
      return;
    }
    if (files.length > free) toast(t("file_max_reached", { n: this.maxFiles }), "info");
    files.slice(0, free).forEach((file) => this.handle(file));
  },

  /** Compatibilidad con versiones anteriores: un solo archivo */
  async handle(file) {
    if (!App.profile) return;
    const problem = this.validate(file);
    if (problem) { toast(`${file.name}: ${problem}`, "error"); return; }
    if (this.items.length >= this.maxFiles) { toast(t("file_max_reached", { n: this.maxFiles }), "info"); return; }

    const isImage = file.type.startsWith("image/");
    const item = {
      key: this.nextKey++,
      name: file.name,
      size: file.size,
      type: file.type,
      isImage,
      preview: isImage ? URL.createObjectURL(file) : null,
      status: "uploading",
      result: null,
    };
    this.items.push(item);
    this.render();
    Chat.updateSendState();

    try {
      const form = new FormData();
      form.append("file", file, file.name);
      const result = await api("/files/upload", { method: "POST", formData: form });
      if (!this.items.includes(item)) return; // se quitó mientras subía
      item.result = result;
      item.status = "ready";
    } catch (error) {
      if (!this.items.includes(item)) return;
      toast(`${file.name}: ${errorMessage(error)}`, "error");
      this.remove(item.key);
      return;
    } finally {
      Chat.updateSendState();
    }
    this.render();
  },

  /** Restaura adjuntos ya subidos (cuando falla el envío) */
  setPending(files) {
    this.clear();
    (Array.isArray(files) ? files : [files]).filter(Boolean).forEach((result) => {
      this.items.push({
        key: this.nextKey++,
        name: result.file_name,
        size: result.file_size,
        type: result.file_type,
        isImage: !!result.is_image || (result.file_type || "").startsWith("image/"),
        preview: null,
        status: "ready",
        result,
      });
    });
    this.render();
    Chat.updateSendState();
  },

  remove(key) {
    const index = this.items.findIndex((item) => item.key === key);
    if (index < 0) return;
    const [item] = this.items.splice(index, 1);
    if (item.preview) URL.revokeObjectURL(item.preview);
    this.render();
    if (typeof Chat !== "undefined" && Chat.updateSendState) Chat.updateSendState();
  },

  clear() {
    this.items.forEach((item) => { if (item.preview) URL.revokeObjectURL(item.preview); });
    this.items = [];
    this.render();
    if (typeof Chat !== "undefined" && Chat.updateSendState) Chat.updateSendState();
  },

  /** URL segura para la miniatura (blob local o https del Storage) */
  thumbUrl(item) {
    if (item.preview) return item.preview;
    const url = item.result && item.result.file_url;
    return item.isImage && /^https:\/\//.test(url || "") ? url : null;
  },

  render() {
    const preview = $("#attachment-preview");
    if (!preview) return;
    preview.innerHTML = "";
    preview.hidden = !this.items.length;
    preview.classList.toggle("multi", this.items.length > 1);

    this.items.forEach((file) => {
      const item = document.createElement("div");
      item.className = `attachment-item${file.status === "uploading" ? " uploading" : ""}${file.isImage ? " is-image" : ""}`;

      const imageUrl = this.thumbUrl(file);
      if (imageUrl) {
        const img = document.createElement("img");
        img.src = imageUrl;
        img.alt = "";
        item.appendChild(img);
      } else {
        const icon = document.createElement("div");
        icon.className = "file-icon";
        icon.innerHTML = Icons.file;
        item.appendChild(icon);
      }

      const meta = document.createElement("div");
      meta.className = "attachment-meta";
      const name = document.createElement("span");
      name.className = "attachment-name";
      name.textContent = file.name;
      name.title = file.name;
      const sub = document.createElement("span");
      sub.className = "attachment-sub";
      sub.textContent = file.status === "uploading" ? t("file_uploading") : formatBytes(file.size || 0);
      meta.append(name, sub);
      item.appendChild(meta);

      if (file.status === "uploading") {
        const bar = document.createElement("span");
        bar.className = "attachment-progress";
        item.appendChild(bar);
      }

      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "attachment-remove";
      remove.setAttribute("aria-label", `${t("file_remove")}: ${file.name}`);
      remove.title = t("file_remove");
      remove.innerHTML = Icons.x;
      remove.addEventListener("click", () => this.remove(file.key));
      item.appendChild(remove);

      preview.appendChild(item);
    });

    if (this.items.length > 1) {
      const count = document.createElement("span");
      count.className = "attachment-count";
      count.textContent = `${this.items.length}/${this.maxFiles}`;
      preview.appendChild(count);
    }
  },
};
