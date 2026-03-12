const parseJsonScript = (root, role, fallback) => {
  const node = root.querySelector(`script[data-role="${role}"]`);
  if (!node || !node.textContent) {
    return fallback;
  }
  try {
    return JSON.parse(node.textContent);
  } catch {
    return fallback;
  }
};

const cleanValue = (value) => {
  const trimmed = value.trim();
  return trimmed === "" ? null : trimmed;
};

const MONTH_ABBREVIATIONS = [
  "",
  "Jan.",
  "Feb.",
  "Mar.",
  "Apr.",
  "May",
  "Jun.",
  "Jul.",
  "Aug.",
  "Sep.",
  "Oct.",
  "Nov.",
  "Dec.",
];

const ordinalDay = (day) => {
  if (day % 100 >= 11 && day % 100 <= 13) {
    return `${day}th`;
  }
  const suffix = { 1: "st", 2: "nd", 3: "rd" }[day % 10] || "th";
  return `${day}${suffix}`;
};

const formatDisplayDate = (value) => {
  const trimmed = (value || "").trim();
  if (!trimmed) {
    return "";
  }
  if (/^\d{4}-\d{2}-\d{2}$/.test(trimmed)) {
    const [year, month, day] = trimmed.split("-").map(Number);
    return `${MONTH_ABBREVIATIONS[month]} ${ordinalDay(day)}, ${year}`;
  }
  if (/^\d{4}-\d{2}$/.test(trimmed)) {
    const [year, month] = trimmed.split("-").map(Number);
    return `${MONTH_ABBREVIATIONS[month]} ${year}`;
  }
  if (/^\d{4}$/.test(trimmed)) {
    return trimmed;
  }
  return trimmed;
};

const formatDateRange = (startDate, endDate, isCurrent = false) => {
  const start = formatDisplayDate(startDate);
  const end = isCurrent ? "Present" : formatDisplayDate(endDate);
  return [start, end].filter(Boolean).join(" — ");
};

const CONTACT_CREATE_VALUE = "__create_contact__";
const CONTACT_COLLECTION_MAP = {
  "contact.name": "contact_names",
  "contact.email": "contact_emails",
  "contact.phone": "contact_phones",
  "contact.location": "contact_locations",
  "contact.website": "contact_websites",
};

class ResumeComposer extends HTMLElement {
  connectedCallback() {
    if (this.dataset.ready === "true") {
      return;
    }
    this.dataset.ready = "true";

    this.reusable = parseJsonScript(this, "reusable-data", {
      contact_names: [],
      contact_emails: [],
      contact_phones: [],
      contact_locations: [],
      contact_websites: [],
      educations: [],
      experiences: [],
      highlights: [],
    });
    this.initialResume = parseJsonScript(this, "initial-resume", null);
    this.form = this.closest("form");
    this.payloadInput = this.form.querySelector("#resume-payload");
    this.contactModal = this.querySelector('[data-role="contact-modal"]');
    this.contactModalTitle = this.contactModal?.querySelector('[data-role="contact-modal-title"]') ?? null;
    this.contactModalLabel = this.contactModal?.querySelector('[data-role="contact-modal-label"]') ?? null;
    this.contactModalInput = this.contactModal?.querySelector('[data-role="contact-modal-input"]') ?? null;
    this.pendingContactSelect = null;
    this.highlightModal = this.querySelector('[data-role="highlight-modal"]');
    this.highlightModalInput = this.highlightModal?.querySelector('[data-role="highlight-modal-input"]') ?? null;
    this.highlightModalError = this.highlightModal?.querySelector('[data-role="highlight-modal-error"]') ?? null;
    this.highlightCreateResult = this.querySelector('[data-role="highlight-create-result"]');
    this.pendingHighlightEntry = null;

    this.educationList = this.querySelector('[data-role="education-list"]');
    this.experienceList = this.querySelector('[data-role="experience-list"]');
    this.contactReadonly = this.querySelector('[data-role="contact-readonly"]');
    this.contactEdit = this.querySelector('[data-role="contact-edit"]');
    this.contactEditBtn = this.querySelector('[data-action="edit-contact"]');

    this.sortHighlights();
    this.refreshHighlightIndexes();
    this.configureTemplateSelectors();
    this.bindEvents();
    this.hydrate();
  }

  bindEvents() {
    this.addEventListener("click", (event) => {
      const highlightItem = event.target.closest('[data-role="highlight-item"]');
      if (highlightItem) {
        this.selectHighlightItem(highlightItem);
      }

      const button = event.target.closest("button[data-action]");
      if (!button) {
        return;
      }

      const { action } = button.dataset;
      if (action === "add-education") {
        this.addEducationEntry();
      } else if (action === "add-experience") {
        this.addExperienceEntry();
      } else if (action === "add-education-template") {
        this.addEducationFromTemplate();
      } else if (action === "add-experience-template") {
        this.addExperienceFromTemplate();
      } else if (action === "remove-entry") {
        button.closest("article")?.remove();
      } else if (action === "activate-highlight") {
        this.moveSelectedHighlights(button, "available-highlights", "active-highlights");
      } else if (action === "deactivate-highlight") {
        this.moveSelectedHighlights(button, "active-highlights", "available-highlights");
      } else if (action === "open-highlight-modal") {
        this.openHighlightModal(button.closest(".experience-entry"));
      } else if (action === "move-highlight-up") {
        this.reorderSelectedHighlight(button.closest(".experience-entry"), -1);
      } else if (action === "move-highlight-down") {
        this.reorderSelectedHighlight(button.closest(".experience-entry"), 1);
      } else if (action === "edit-contact") {
        this.openContactEdit();
      } else if (action === "save-contact") {
        this.saveContact();
      } else if (action === "highlight-modal-cancel") {
        this.closeHighlightModal();
      } else if (action === "highlight-modal-save") {
        this.saveHighlightModalValue();
      } else if (action === "edit-entry") {
        this.openEntryEdit(button.closest("article.entry-card"));
      } else if (action === "save-entry") {
        this.saveEntry(button.closest("article.entry-card"));
      }
    });

    this.querySelectorAll('[data-role="contact-select"]').forEach((select) => {
      select.dataset.currentValue = select.value || "";
      select.addEventListener("change", () => this.handleContactSelectChange(select));
    });

    this.querySelector('[data-action="contact-modal-cancel"]')?.addEventListener("click", () =>
      this.closeContactModal(),
    );
    this.querySelector('[data-action="contact-modal-save"]')?.addEventListener("click", () =>
      this.saveContactModalValue(),
    );
    this.contactModal?.addEventListener("cancel", () => this.closeContactModal());

    // Enter in the modal input saves the value; prevents it from submitting the outer form.
    this.contactModalInput?.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        this.saveContactModalValue();
      }
    });

    this.highlightModal?.addEventListener("cancel", (event) => {
      event.preventDefault();
      this.closeHighlightModal();
    });
    this.highlightModalInput?.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        this.saveHighlightModalValue();
      }
    });
    this.highlightCreateResult?.addEventListener("htmx:afterSwap", () => this.handleHighlightCreateResult());
    this.addEventListener("keydown", (event) => this.handleHighlightListKeydown(event));
    this.addEventListener("dragstart", (event) => this.handleHighlightDragStart(event));
    this.addEventListener("dragover", (event) => this.handleHighlightDragOver(event));
    this.addEventListener("drop", (event) => this.handleHighlightDrop(event));
    this.addEventListener("dragend", () => this.handleHighlightDragEnd());

    this.form?.addEventListener("submit", () => {
      const payload = this.buildPayload();
      this.payloadInput.value = JSON.stringify(payload);
    });
  }

  configureTemplateSelectors() {
    const educationSelect = this.querySelector('[data-role="education-template"]');
    this.reusable.educations.forEach((education, index) => {
      const option = document.createElement("option");
      option.value = String(index);
      option.textContent = `${education.school} - ${education.degree}`;
      educationSelect?.append(option);
    });

    const experienceSelect = this.querySelector('[data-role="experience-template"]');
    this.reusable.experiences.forEach((experience, index) => {
      const option = document.createElement("option");
      option.value = String(index);
      option.textContent = `${experience.job_title} @ ${experience.employer}`;
      experienceSelect?.append(option);
    });
  }

  sortHighlights() {
    if (!Array.isArray(this.reusable.highlights)) {
      this.reusable.highlights = [];
      return;
    }
    this.reusable.highlights.sort((left, right) => left.text.localeCompare(right.text));
  }

  refreshHighlightIndexes() {
    this.highlightByText = new Map();
    this.highlightById = new Map();
    this.reusable.highlights.forEach((item) => {
      this.highlightByText.set(item.text, item);
      if (item.id !== null && typeof item.id !== "undefined") {
        this.highlightById.set(Number(item.id), item);
      }
    });
  }

  highlightKey(item) {
    if (item && item.id !== null && typeof item.id !== "undefined") {
      return `id:${item.id}`;
    }
    return `text:${item.text}`;
  }

  optionToHighlight(option) {
    if (!option) {
      return null;
    }
    const id = option.dataset.highlightId ? Number(option.dataset.highlightId) : null;
    return {
      id: Number.isNaN(id) ? null : id,
      text: option.dataset.highlightText || option.textContent || "",
    };
  }

  createHighlightOption(item, role) {
    const option = document.createElement("button");
    option.type = "button";
    option.className = "highlight-item";
    option.dataset.role = "highlight-item";
    option.dataset.highlightKey = this.highlightKey(item);
    option.dataset.highlightText = item.text;
    option.dataset.highlightId = item.id ?? "";
    option.setAttribute("role", "option");
    option.setAttribute("aria-selected", "false");
    option.textContent = item.text;
    if (role === "active-highlights") {
      option.draggable = true;
    }
    return option;
  }

  normalizeHighlight(highlight) {
    if (!highlight) {
      return null;
    }
    if (typeof highlight === "string") {
      const text = highlight.trim();
      if (!text) {
        return null;
      }
      return this.highlightByText.get(text) ?? { id: null, text };
    }
    const text = (highlight.text || "").trim();
    if (!text) {
      return null;
    }
    if (highlight.id !== null && typeof highlight.id !== "undefined") {
      return this.highlightById.get(Number(highlight.id)) ?? { id: Number(highlight.id), text };
    }
    return this.highlightByText.get(text) ?? { id: null, text };
  }

  normalizeHighlights(highlights = []) {
    const seen = new Set();
    return highlights
      .map((item) => this.normalizeHighlight(item))
      .filter((item) => item && item.text)
      .filter((item) => {
        const key = this.highlightKey(item);
        if (seen.has(key)) {
          return false;
        }
        seen.add(key);
        return true;
      });
  }

  getHighlightSelect(entry, role) {
    return entry?.querySelector(`[data-role="${role}"]`) ?? null;
  }

  populateHighlightSelect(select, items, options = {}) {
    if (!select) {
      return;
    }
    const { sort = false } = options;
    const nextItems = sort
      ? [...items].sort((left, right) => left.text.localeCompare(right.text))
      : items;
    const children = nextItems.map((item) => this.createHighlightOption(item, select.dataset.role));
    if (children.length === 0) {
      const emptyState = document.createElement("div");
      emptyState.className = "highlight-empty-state";
      emptyState.textContent = "No highlights";
      select.replaceChildren(emptyState);
      return;
    }
    select.replaceChildren(...children);
  }

  getEntryHighlights(entry, role) {
    const select = this.getHighlightSelect(entry, role);
    return select
      ? Array.from(select.querySelectorAll('[data-role="highlight-item"]'))
          .map((option) => this.optionToHighlight(option))
          .filter(Boolean)
      : [];
  }

  renderExperienceHighlights(entry, activeHighlights = []) {
    const active = this.normalizeHighlights(activeHighlights);
    const activeKeys = new Set(active.map((item) => this.highlightKey(item)));
    const available = this.reusable.highlights.filter((item) => !activeKeys.has(this.highlightKey(item)));
    this.populateHighlightSelect(this.getHighlightSelect(entry, "active-highlights"), active);
    this.populateHighlightSelect(this.getHighlightSelect(entry, "available-highlights"), available, { sort: true });
  }

  clearSelectedHighlights(entry) {
    entry?.querySelectorAll('[data-role="highlight-item"][aria-selected="true"]').forEach((item) => {
      item.setAttribute("aria-selected", "false");
      item.classList.remove("is-selected");
    });
  }

  selectHighlightItem(item) {
    const entry = item.closest(".experience-entry");
    if (!entry) {
      return;
    }
    this.clearSelectedHighlights(entry);
    item.setAttribute("aria-selected", "true");
    item.classList.add("is-selected");
    item.focus();
  }

  getSelectedHighlightItem(entry, role) {
    const container = role ? this.getHighlightSelect(entry, role) : entry;
    return container?.querySelector('[data-role="highlight-item"][aria-selected="true"]') ?? null;
  }

  reorderSelectedHighlight(entry, direction) {
    if (!entry) {
      return;
    }
    const selected = this.getSelectedHighlightItem(entry, "active-highlights");
    if (!selected) {
      return;
    }
    this.moveHighlightItem(selected, direction);
  }

  moveHighlightItem(item, direction) {
    const list = item.closest('[data-role="active-highlights"]');
    if (!list) {
      return;
    }
    const sibling = direction < 0 ? item.previousElementSibling : item.nextElementSibling;
    if (!sibling || !sibling.matches('[data-role="highlight-item"]')) {
      return;
    }
    if (direction < 0) {
      list.insertBefore(item, sibling);
    } else {
      list.insertBefore(sibling, item);
    }
    this.selectHighlightItem(item);
  }

  focusAdjacentHighlight(item, direction) {
    const sibling = direction < 0 ? item.previousElementSibling : item.nextElementSibling;
    if (sibling?.matches?.('[data-role="highlight-item"]')) {
      this.selectHighlightItem(sibling);
    }
  }

  handleHighlightListKeydown(event) {
    const item = event.target.closest('[data-role="highlight-item"]');
    if (!item) {
      return;
    }
    const list = item.parentElement;
    const isActiveList = list?.dataset.role === "active-highlights";
    if (event.key === "ArrowUp") {
      event.preventDefault();
      if (isActiveList) {
        this.moveHighlightItem(item, -1);
      } else {
        this.focusAdjacentHighlight(item, -1);
      }
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      if (isActiveList) {
        this.moveHighlightItem(item, 1);
      } else {
        this.focusAdjacentHighlight(item, 1);
      }
    }
  }

  handleHighlightDragStart(event) {
    const item = event.target.closest('[data-role="highlight-item"]');
    const list = item?.parentElement;
    if (!item || list?.dataset.role !== "active-highlights") {
      return;
    }
    this.draggedHighlightItem = item;
    this.selectHighlightItem(item);
    item.classList.add("is-dragging");
    event.dataTransfer?.setData("text/plain", item.dataset.highlightKey || "");
    if (event.dataTransfer) {
      event.dataTransfer.effectAllowed = "move";
    }
  }

  handleHighlightDragOver(event) {
    const list = event.target.closest('[data-role="active-highlights"]');
    if (!list || !this.draggedHighlightItem) {
      return;
    }
    event.preventDefault();
    const items = Array.from(list.querySelectorAll('[data-role="highlight-item"]:not(.is-dragging)'));
    const nextItem = items.find((item) => {
      const rect = item.getBoundingClientRect();
      return event.clientY < rect.top + rect.height / 2;
    });
    if (nextItem) {
      list.insertBefore(this.draggedHighlightItem, nextItem);
    } else {
      list.append(this.draggedHighlightItem);
    }
  }

  handleHighlightDrop(event) {
    const list = event.target.closest('[data-role="active-highlights"]');
    if (!list || !this.draggedHighlightItem) {
      return;
    }
    event.preventDefault();
    this.selectHighlightItem(this.draggedHighlightItem);
  }

  handleHighlightDragEnd() {
    if (!this.draggedHighlightItem) {
      return;
    }
    this.draggedHighlightItem.classList.remove("is-dragging");
    this.draggedHighlightItem = null;
  }

  moveSelectedHighlights(button, fromRole, toRole) {
    const entry = button.closest(".experience-entry");
    if (!entry) {
      return;
    }
    const fromSelect = this.getHighlightSelect(entry, fromRole);
    const toSelect = this.getHighlightSelect(entry, toRole);
    if (!fromSelect || !toSelect) {
      return;
    }
    const selected = this.getSelectedHighlightItem(entry, fromRole);
    if (!selected) {
      return;
    }
    const selectedHighlight = this.optionToHighlight(selected);
    if (!selectedHighlight) {
      return;
    }
    const existing = new Set(this.getEntryHighlights(entry, toRole).map((item) => this.highlightKey(item)));
    const selectedKey = this.highlightKey(selectedHighlight);
    if (!existing.has(this.highlightKey(selectedHighlight))) {
      const nextItem = this.createHighlightOption(selectedHighlight, toRole);
      toSelect.querySelector(".highlight-empty-state")?.remove();
      toSelect.append(nextItem);
      this.selectHighlightItem(nextItem);
    }
    selected.remove();
    if (toRole === "available-highlights") {
      this.populateHighlightSelect(toSelect, this.getEntryHighlights(entry, toRole), { sort: true });
      const movedItem = toSelect.querySelector(`[data-highlight-key="${selectedKey}"]`);
      if (movedItem) {
        this.selectHighlightItem(movedItem);
      }
    }
    if (!fromSelect.querySelector('[data-role="highlight-item"]')) {
      this.populateHighlightSelect(fromSelect, [], { sort: false });
    }
  }

  openHighlightModal(entry) {
    if (!entry || !this.highlightModal) {
      return;
    }
    this.pendingHighlightEntry = entry;
    if (this.highlightCreateResult) {
      this.highlightCreateResult.replaceChildren();
    }
    if (this.highlightModalInput) {
      this.highlightModalInput.value = "";
      this.highlightModalInput.focus();
    }
    this.setHighlightModalError("");
    if (!this.highlightModal.open) {
      this.highlightModal.showModal();
    }
    queueMicrotask(() => this.highlightModalInput?.focus());
  }

  closeHighlightModal() {
    if (this.highlightModal?.open) {
      this.highlightModal.close();
    }
    if (this.highlightModalInput) {
      this.highlightModalInput.value = "";
    }
    if (this.highlightCreateResult) {
      this.highlightCreateResult.replaceChildren();
    }
    this.setHighlightModalError("");
    this.pendingHighlightEntry = null;
  }

  setHighlightModalError(message) {
    if (!this.highlightModalError) {
      return;
    }
    if (!message) {
      this.highlightModalError.setAttribute("hidden", "");
      this.highlightModalError.textContent = "";
      this.highlightModalError.className = "highlight-modal-error";
      return;
    }
    this.highlightModalError.removeAttribute("hidden");
    this.highlightModalError.className = "highlight-modal-error error-banner";
    this.highlightModalError.textContent = message;
  }

  saveHighlightModalValue() {
    const value = this.highlightModalInput?.value.trim() || "";
    if (!value) {
      this.setHighlightModalError("Highlight text is required.");
      this.highlightModalInput?.focus();
      return;
    }
    if (typeof htmx === "undefined" || !this.highlightCreateResult) {
      this.setHighlightModalError("HTMX is required to create highlights from this dialog.");
      return;
    }
    this.setHighlightModalError("");
    htmx.ajax("POST", "/ui/highlights/create", {
      source: this.querySelector('[data-action="highlight-modal-save"]'),
      target: this.highlightCreateResult,
      swap: "innerHTML",
      values: { value },
    });
  }

  handleHighlightCreateResult() {
    const payload = this.highlightCreateResult?.querySelector('[data-role="highlight-create-payload"]');
    if (!payload) {
      return;
    }
    if (payload.dataset.status === "error") {
      this.setHighlightModalError(payload.dataset.message || "Could not create highlight.");
      this.highlightModalInput?.focus();
      return;
    }
    const text = payload.dataset.highlightText || "";
    const id = Number(payload.dataset.highlightId);
    const highlight = {
      id: Number.isNaN(id) ? null : id,
      text,
    };
    const reusableHighlight = this.upsertReusableHighlight(highlight);
    this.refreshAvailableHighlightsAcrossEntries();
    if (this.pendingHighlightEntry) {
      this.addHighlightToActiveList(this.pendingHighlightEntry, reusableHighlight);
    }
    this.closeHighlightModal();
  }

  upsertReusableHighlight(highlight) {
    const existingById =
      highlight.id !== null && typeof highlight.id !== "undefined"
        ? this.highlightById.get(Number(highlight.id))
        : null;
    if (existingById) {
      return existingById;
    }
    const existingByText = this.highlightByText.get(highlight.text);
    if (existingByText) {
      return existingByText;
    }
    this.reusable.highlights.push({ id: highlight.id, text: highlight.text });
    this.sortHighlights();
    this.refreshHighlightIndexes();
    return this.highlightByText.get(highlight.text) ?? { id: highlight.id, text: highlight.text };
  }

  addHighlightToActiveList(entry, highlight) {
    const activeSelect = this.getHighlightSelect(entry, "active-highlights");
    const availableSelect = this.getHighlightSelect(entry, "available-highlights");
    if (!activeSelect || !availableSelect) {
      return;
    }
    const key = this.highlightKey(highlight);
    const activeExists = Array.from(activeSelect.querySelectorAll('[data-role="highlight-item"]')).some(
      (option) => option.dataset.highlightKey === key,
    );
    if (!activeExists) {
      activeSelect.querySelector(".highlight-empty-state")?.remove();
      const nextItem = this.createHighlightOption(highlight, "active-highlights");
      activeSelect.append(nextItem);
      this.selectHighlightItem(nextItem);
    }
    Array.from(availableSelect.querySelectorAll('[data-role="highlight-item"]'))
      .filter((option) => option.dataset.highlightKey === key)
      .forEach((option) => option.remove());
    if (!availableSelect.querySelector('[data-role="highlight-item"]')) {
      this.populateHighlightSelect(availableSelect, [], { sort: true });
    }
  }

  refreshAvailableHighlightsAcrossEntries() {
    this.experienceList?.querySelectorAll(".experience-entry").forEach((entry) => {
      const activeKeys = new Set(
        this.getEntryHighlights(entry, "active-highlights").map((item) => this.highlightKey(item)),
      );
      const available = this.reusable.highlights.filter((item) => !activeKeys.has(this.highlightKey(item)));
      this.populateHighlightSelect(this.getHighlightSelect(entry, "available-highlights"), available, { sort: true });
    });
  }

  handleContactSelectChange(select) {
    const field = select.dataset.field;
    if (!field) {
      return;
    }
    const value = select.value;
    if (value === CONTACT_CREATE_VALUE) {
      this.openContactModal(select);
      return;
    }
    select.dataset.currentValue = value;
    this.setField(field, value);
  }

  openContactModal(select) {
    if (!this.contactModal) {
      return;
    }
    const label = select.dataset.contactLabel || "value";
    select.value = select.dataset.currentValue || "";
    this.pendingContactSelect = select;
    if (this.contactModalTitle) {
      this.contactModalTitle.textContent = `Create ${label}`;
    }
    if (this.contactModalLabel) {
      this.contactModalLabel.textContent = label;
    }
    if (this.contactModalInput) {
      this.contactModalInput.value = "";
      this.contactModalInput.placeholder = label;
    }
    if (!this.contactModal.open) {
      this.contactModal.showModal();
    }
    queueMicrotask(() => this.contactModalInput?.focus());
  }

  closeContactModal() {
    if (this.contactModal?.open) {
      this.contactModal.close();
    }
    if (this.contactModalInput) {
      this.contactModalInput.value = "";
    }
    this.pendingContactSelect = null;
  }

  saveContactModalValue() {
    if (!this.pendingContactSelect || !this.contactModalInput) {
      this.closeContactModal();
      return;
    }
    const newValue = this.contactModalInput.value.trim();
    if (!newValue) {
      this.contactModalInput.focus();
      return;
    }
    this.addContactOption(this.pendingContactSelect, newValue);
    this.pendingContactSelect.value = newValue;
    this.pendingContactSelect.dataset.currentValue = newValue;
    const field = this.pendingContactSelect.dataset.field;
    if (field) {
      this.setField(field, newValue);
    }
    this.closeContactModal();
  }

  addContactOption(select, value) {
    this.ensureSelectOption(select, value);
    const field = select.dataset.field;
    const collectionKey = field ? CONTACT_COLLECTION_MAP[field] : null;
    if (!collectionKey || !Array.isArray(this.reusable[collectionKey])) {
      return;
    }
    const list = this.reusable[collectionKey];
    if (!list.some((item) => item.value === value)) {
      list.push({ id: null, value });
    }
  }

  openContactEdit() {
    this.contactReadonly?.setAttribute("hidden", "");
    this.contactEdit?.removeAttribute("hidden");
    this.contactEditBtn?.setAttribute("hidden", "");
  }

  saveContact() {
    this.updateContactDisplay();
    this.contactEdit?.setAttribute("hidden", "");
    this.contactReadonly?.removeAttribute("hidden");
    this.contactEditBtn?.removeAttribute("hidden");
  }

  updateContactDisplay() {
    const fields = ["name", "email", "phone", "location", "website"];
    fields.forEach((field) => {
      const select = this.querySelector(`[data-field="contact.${field}"]`);
      const display = this.querySelector(`[data-contact-display="${field}"]`);
      if (display) {
        display.textContent = select?.value || "—";
      }
    });
  }

  openEntryEdit(article) {
    if (!article) return;
    article.querySelector('[data-role="entry-readonly"]')?.setAttribute("hidden", "");
    article.querySelector('[data-role="entry-edit"]')?.removeAttribute("hidden");
  }

  saveEntry(article) {
    if (!article) return;
    this.updateEntryDisplay(article);
    article.querySelector('[data-role="entry-edit"]')?.setAttribute("hidden", "");
    article.querySelector('[data-role="entry-readonly"]')?.removeAttribute("hidden");
  }

  updateEntryDisplay(article) {
    const jobTitleInput = article.querySelector('[data-field="job_title"]');
    if (jobTitleInput) {
      const jobTitle = jobTitleInput.value.trim() || "—";
      const employer = article.querySelector('[data-field="employer"]')?.value.trim() || "—";
      const startDate = article.querySelector('[data-field="start_date"]')?.value.trim() || "";
      const endDate = article.querySelector('[data-field="end_date"]')?.value.trim() || "";
      const isCurrent = article.querySelector('[data-field="is_current"]')?.checked;
      const datesText = formatDateRange(startDate, endDate, isCurrent);
      const el = (role) => article.querySelector(`[data-entry-display="${role}"]`);
      if (el("title")) el("title").textContent = jobTitle;
      if (el("subtitle")) el("subtitle").textContent = employer;
      if (el("dates")) el("dates").textContent = datesText;
      return;
    }
    const schoolInput = article.querySelector('[data-field="school"]');
    if (schoolInput) {
      const school = schoolInput.value.trim() || "—";
      const degree = article.querySelector('[data-field="degree"]')?.value.trim() || "";
      const fieldOfStudy = article.querySelector('[data-field="field_of_study"]')?.value.trim() || "";
      const startDate = article.querySelector('[data-field="start_date"]')?.value.trim() || "";
      const endDate = article.querySelector('[data-field="end_date"]')?.value.trim() || "";
      const degreeLabel = [degree, fieldOfStudy].filter(Boolean).join(", ");
      const datesText = formatDateRange(startDate, endDate);
      const el = (role) => article.querySelector(`[data-entry-display="${role}"]`);
      if (el("title")) el("title").textContent = school;
      if (el("subtitle")) el("subtitle").textContent = degreeLabel;
      if (el("dates")) el("dates").textContent = datesText;
    }
  }

  hydrate() {
    if (this.initialResume) {
      this.setField("title", this.initialResume.title || "");
      const contact = this.initialResume.contact_info || {};
      this.setField("contact.name", contact.name || "");
      this.setField("contact.email", contact.email || "");
      this.setField("contact.phone", contact.phone || "");
      this.setField("contact.location", contact.location || "");
      this.setField("contact.website", contact.website || "");

      // Switch contact to read-only card
      this.updateContactDisplay();
      this.contactEdit?.setAttribute("hidden", "");
      this.contactReadonly?.removeAttribute("hidden");
      this.contactEditBtn?.removeAttribute("hidden");

      (this.initialResume.education || []).forEach((education) => this.addEducationEntry(education, false));
      (this.initialResume.experiences || []).forEach((experience) => this.addExperienceEntry(experience, false));
    }
    // No auto-add of empty entries; user clicks Add to create new ones
  }

  setField(name, value) {
    const input = this.querySelector(`[data-field="${name}"]`);
    if (input) {
      if (input.tagName === "SELECT") {
        this.ensureSelectOption(input, value);
        input.value = value ?? "";
        if (input.dataset.role === "contact-select") {
          input.dataset.currentValue = input.value || "";
        }
      } else {
        input.value = value ?? "";
      }
    }
  }

  ensureSelectOption(select, value) {
    if (!value) {
      return;
    }
    const exists = Array.from(select.options).some((option) => option.value === value);
    if (exists) {
      return;
    }
    const option = document.createElement("option");
    option.value = value;
    option.textContent = value;
    const createOption = select.querySelector(`option[value="${CONTACT_CREATE_VALUE}"]`);
    if (createOption) {
      select.insertBefore(option, createOption);
    } else {
      select.append(option);
    }
  }

  addEducationFromTemplate() {
    const select = this.querySelector('[data-role="education-template"]');
    const index = Number(select?.value);
    if (Number.isNaN(index)) {
      return;
    }
    const selected = this.reusable.educations[index];
    if (!selected) {
      return;
    }
    this.addEducationEntry(selected);
  }

  addExperienceFromTemplate() {
    const select = this.querySelector('[data-role="experience-template"]');
    const index = Number(select?.value);
    if (Number.isNaN(index)) {
      return;
    }
    const selected = this.reusable.experiences[index];
    if (!selected) {
      return;
    }
    this.addExperienceEntry(selected);
  }

  addEducationEntry(initial = {}, editMode = true) {
    const school = initial.school || "";
    const degree = initial.degree || "";
    const fieldOfStudy = initial.field_of_study || "";
    const degreeLabel = [degree, fieldOfStudy].filter(Boolean).join(", ");
    const datesText = formatDateRange(initial.start_date, initial.end_date);

    const article = document.createElement("article");
    article.className = "entry-card education-entry";
    article.innerHTML = `
      <div data-role="entry-readonly"${editMode ? ' hidden' : ''} class="entry-readonly-view">
        <div class="entry-summary-row">
          <div class="entry-summary-info">
            <div class="entry-summary-title"><strong data-entry-display="title">${school || "—"}</strong></div>
            <div class="entry-summary-subtitle"><span data-entry-display="subtitle">${degreeLabel || ""}</span></div>
            <small data-entry-display="dates">${datesText}</small>
          </div>
          <div class="entry-summary-actions">
            <button type="button" class="icon-button secondary outline" data-action="edit-entry" title="Edit">
              <span class="material-symbols-outlined">edit</span>
            </button>
            <button type="button" class="icon-button secondary outline" data-action="remove-entry" title="Remove">
              <span class="material-symbols-outlined">delete</span>
            </button>
          </div>
        </div>
      </div>
      <div data-role="entry-edit"${editMode ? '' : ' hidden'}>
        <div class="entry-grid">
          <label>School <input type="text" data-field="school" /></label>
          <label>Degree <input type="text" data-field="degree" /></label>
          <label>Field of Study <input type="text" data-field="field_of_study" /></label>
          <label>Start Date <input type="text" data-field="start_date" /></label>
          <label>End Date <input type="text" data-field="end_date" /></label>
          <label>Location <input type="text" data-field="location" /></label>
        </div>
        <label>Details <textarea data-field="details" rows="2"></textarea></label>
        <footer class="actions-row entry-edit-actions">
          <button type="button" class="secondary" data-action="save-entry">Done</button>
          <button type="button" class="secondary outline" data-action="remove-entry">Remove</button>
        </footer>
      </div>
    `;
    this.educationList.append(article);
    Object.entries(initial).forEach(([key, value]) => {
      const input = article.querySelector(`[data-field="${key}"]`);
      if (input) {
        input.value = value ?? "";
      }
    });
  }

  addExperienceEntry(initial = {}, editMode = true) {
    const jobTitle = initial.job_title || "";
    const employer = initial.employer || "";
    const startDate = initial.start_date || "";
    const endDate = initial.end_date || "";
    const isCurrent = initial.is_current || false;
    const datesText = formatDateRange(startDate, endDate, isCurrent);

    const article = document.createElement("article");
    article.className = "entry-card experience-entry";
    article.innerHTML = `
      <div data-role="entry-readonly"${editMode ? ' hidden' : ''} class="entry-readonly-view">
        <div class="entry-summary-row">
          <div class="entry-summary-info">
            <div class="entry-summary-title">
              <strong data-entry-display="title">${jobTitle || "—"}</strong>
              <span class="entry-summary-sep"> @ </span>
              <span data-entry-display="subtitle">${employer || "—"}</span>
            </div>
            <small data-entry-display="dates">${datesText}</small>
          </div>
          <div class="entry-summary-actions">
            <button type="button" class="icon-button secondary outline" data-action="edit-entry" title="Edit">
              <span class="material-symbols-outlined">edit</span>
            </button>
            <button type="button" class="icon-button secondary outline" data-action="remove-entry" title="Remove">
              <span class="material-symbols-outlined">delete</span>
            </button>
          </div>
        </div>
      </div>
      <div data-role="entry-edit"${editMode ? '' : ' hidden'}>
        <div class="entry-grid">
          <label>Job Title <input type="text" data-field="job_title" /></label>
          <label>Employer <input type="text" data-field="employer" /></label>
          <label>Location <input type="text" data-field="location" /></label>
          <label>Start Date <input type="date" data-field="start_date" /></label>
          <label>End Date <input type="date" data-field="end_date" /></label>
          <label><input type="checkbox" data-field="is_current" /> Current Role</label>
        </div>
        <label>Description <textarea data-field="description" rows="2"></textarea></label>
        <div class="highlight-picker-toolbar">
          <button type="button" class="icon-button secondary outline highlight-toolbar-button" data-action="open-highlight-modal" title="Add highlight">
            <span class="material-symbols-outlined">add</span>
          </button>
        </div>
        <div class="highlight-picker">
          <div class="highlight-column">
            <span class="highlight-column-label">Active Highlights</span>
            <div class="highlight-list" data-role="active-highlights" role="listbox" aria-label="Active highlights"></div>
          </div>
          <div class="highlight-picker-actions">
            <button type="button" class="icon-button secondary outline highlight-picker-button" data-action="activate-highlight" title="Activate highlight">
              <span class="material-symbols-outlined">arrow_back</span>
            </button>
            <button type="button" class="icon-button secondary outline highlight-picker-button" data-action="deactivate-highlight" title="Deactivate highlight">
              <span class="material-symbols-outlined">arrow_forward</span>
            </button>
            <button type="button" class="icon-button secondary outline highlight-picker-button" data-action="move-highlight-up" title="Move highlight up">
              <span class="material-symbols-outlined">arrow_upward</span>
            </button>
            <button type="button" class="icon-button secondary outline highlight-picker-button" data-action="move-highlight-down" title="Move highlight down">
              <span class="material-symbols-outlined">arrow_downward</span>
            </button>
          </div>
          <div class="highlight-column">
            <span class="highlight-column-label">Available Highlights</span>
            <div class="highlight-list" data-role="available-highlights" role="listbox" aria-label="Available highlights"></div>
          </div>
        </div>
        <p class="directory-hint">Click a highlight to select it. Use the arrow buttons, keyboard arrows, or drag active highlights to reorder them.</p>
        <footer class="actions-row entry-edit-actions">
          <button type="button" class="secondary" data-action="save-entry">Done</button>
          <button type="button" class="secondary outline" data-action="remove-entry">Remove</button>
        </footer>
      </div>
    `;
    this.experienceList.append(article);

    Object.entries(initial).forEach(([key, value]) => {
      const input = article.querySelector(`[data-field="${key}"]`);
      if (!input) {
        return;
      }
      if (input.type === "checkbox") {
        input.checked = Boolean(value);
      } else {
        input.value = value ?? "";
      }
    });
    this.renderExperienceHighlights(article, initial.highlights || []);
  }

  buildPayload() {
    const payload = {
      title: this.querySelector('[data-field="title"]').value.trim(),
      contact_info: {
        name: this.querySelector('[data-field="contact.name"]').value.trim(),
        email: this.querySelector('[data-field="contact.email"]').value.trim(),
        phone: cleanValue(this.querySelector('[data-field="contact.phone"]').value),
        location: cleanValue(this.querySelector('[data-field="contact.location"]').value),
        website: cleanValue(this.querySelector('[data-field="contact.website"]').value),
      },
      summary: null,
      education: [],
      experiences: [],
    };

    this.educationList.querySelectorAll(".education-entry").forEach((entry) => {
      const education = {
        school: entry.querySelector('[data-field="school"]').value.trim(),
        degree: entry.querySelector('[data-field="degree"]').value.trim(),
        field_of_study: cleanValue(entry.querySelector('[data-field="field_of_study"]').value),
        start_date: cleanValue(entry.querySelector('[data-field="start_date"]').value),
        end_date: cleanValue(entry.querySelector('[data-field="end_date"]').value),
        location: cleanValue(entry.querySelector('[data-field="location"]').value),
        details: cleanValue(entry.querySelector('[data-field="details"]').value),
      };
      if (!education.school && !education.degree) {
        return;
      }
      payload.education.push(education);
    });

    this.experienceList.querySelectorAll(".experience-entry").forEach((entry) => {
      const highlights = this.getEntryHighlights(entry, "active-highlights").map((highlight) =>
        highlight.id !== null && typeof highlight.id !== "undefined"
          ? { id: highlight.id }
          : { text: highlight.text },
      );

      const experience = {
        job_title: entry.querySelector('[data-field="job_title"]').value.trim(),
        employer: entry.querySelector('[data-field="employer"]').value.trim(),
        location: cleanValue(entry.querySelector('[data-field="location"]').value),
        start_date: cleanValue(entry.querySelector('[data-field="start_date"]').value),
        end_date: cleanValue(entry.querySelector('[data-field="end_date"]').value),
        is_current: entry.querySelector('[data-field="is_current"]').checked,
        description: cleanValue(entry.querySelector('[data-field="description"]').value),
        highlights,
      };
      if (!experience.job_title && !experience.employer) {
        return;
      }
      payload.experiences.push(experience);
    });

    return payload;
  }
}

customElements.define("resume-composer", ResumeComposer);

document.body.addEventListener("resumeSaved", () => {
  const notice = document.createElement("dialog");
  notice.open = true;
  notice.innerHTML = "<article><p>Resume saved.</p></article>";
  document.body.append(notice);
  setTimeout(() => notice.remove(), 1000);
});

const submitDirectoryAction = (url, values) => {
  if (typeof htmx !== "undefined") {
    htmx.ajax("POST", url, {
      target: "#main-view",
      swap: "innerHTML",
      values,
    });
    return;
  }

  const body = new URLSearchParams();
  Object.entries(values).forEach(([key, val]) => {
    if (typeof val !== "undefined" && val !== null) {
      body.append(key, val);
    }
  });
  fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
    },
    body,
  })
    .then((response) => response.text())
    .then((html) => {
      const target = document.querySelector("#main-view");
      if (target) {
        target.innerHTML = html;
      }
    })
    .catch(() => {});
};

const initDirectory = () => {
  document.querySelectorAll('[data-role="directory"]').forEach((section) => {
    if (section.dataset.ready === "true") {
      return;
    }
    section.dataset.ready = "true";

    const modal = section.querySelector('[data-role="contact-admin-modal"]');
    if (!modal) {
      return;
    }
    const titleNode = modal.querySelector('[data-role="contact-admin-title"]');
    const labelNode = modal.querySelector('[data-role="contact-admin-label"]');
    const input = modal.querySelector('[data-role="contact-admin-input"]');
    const cancelButton = modal.querySelector('[data-action="contact-admin-cancel"]');
    const saveButton = modal.querySelector('[data-action="contact-admin-save"]');
    let pendingAction = null;

    const closeModal = () => {
      if (modal.open) {
        modal.close();
      }
      if (input) {
        input.value = "";
      }
      pendingAction = null;
    };

    const openModal = (config) => {
      pendingAction = config;
      if (titleNode) {
        titleNode.textContent = config.title;
      }
      if (labelNode) {
        labelNode.textContent = config.label;
      }
      if (input) {
        input.value = config.initialValue ?? "";
        input.placeholder = config.placeholder ?? config.label;
      }
      if (!modal.open) {
        modal.showModal();
      }
      queueMicrotask(() => input?.focus());
    };

    const handleSave = () => {
      if (!pendingAction || !input) {
        closeModal();
        return;
      }
      const value = input.value.trim();
      if (pendingAction.requireValue !== false && !value) {
        input.focus();
        return;
      }
      const payload = { value };
      Object.entries(pendingAction.extraFields ?? {}).forEach(([key, val]) => {
        if (typeof val !== "undefined" && val !== null) {
          payload[key] = val;
        }
      });
      submitDirectoryAction(pendingAction.url, payload);
      closeModal();
    };

    section.addEventListener("click", (event) => {
      const modalButton = event.target.closest(".directory-modal-btn");
      if (!modalButton) {
        return;
      }
      const label = modalButton.dataset.label || "Value";
      const title = modalButton.dataset.title || "Manage value";
      const placeholder = modalButton.dataset.placeholder || label;
      const initialValue = modalButton.dataset.currentValue || "";
      const url = modalButton.dataset.url;
      if (!url) {
        return;
      }
      const extraFields = {};
      if (modalButton.dataset.originalValue) {
        extraFields.original = modalButton.dataset.originalValue;
      }
      const requireValue = modalButton.dataset.requireValue !== "false";
      openModal({
        title,
        label,
        placeholder,
        initialValue,
        url,
        extraFields,
        requireValue,
      });
    });

    cancelButton?.addEventListener("click", (event) => {
      event.preventDefault();
      closeModal();
    });
    modal.addEventListener("cancel", closeModal);
    saveButton?.addEventListener("click", (event) => {
      event.preventDefault();
      handleSave();
    });
  });
};

document.addEventListener("DOMContentLoaded", () => {
  initDirectory();
});

document.body.addEventListener("htmx:afterSwap", (event) => {
  if (event.target && event.target.id === "main-view") {
    initDirectory();
  }
});
