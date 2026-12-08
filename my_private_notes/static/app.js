"use strict";

const state = {
  token: localStorage.getItem("mpn_token") || null,
  user: null,
  view: "all",
  category: null,
  tag: null,
  search: "",
  notes: [],
  activeNoteId: null,
  activeTags: [],
  dirty: false,
  saveTimer: null,
  idleSecondsLeft: 900,
  idleInterval: null,
  idleLimitSeconds: 900,
  lastActivityTs: Date.now(),
};

const $ = (id) => document.getElementById(id);

function setTheme(theme) {
  const chosen = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", chosen);
  localStorage.setItem("mpn_theme", chosen);
  const iconSvg =
    chosen === "dark"
      ? '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="5"></circle><line x1="12" y1="1" x2="12" y2="3"></line><line x1="12" y1="21" x2="12" y2="23"></line><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"></line><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"></line><line x1="1" y1="12" x2="3" y2="12"></line><line x1="21" y1="12" x2="23" y2="12"></line></svg>'
      : '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path></svg>';
  $("theme-toggle-btn").innerHTML = iconSvg;
  $("auth-theme-toggle").innerHTML = iconSvg;
}

function showAuthAlert(msg, type = "error") {
  const el = $("auth-alert");
  el.textContent = msg;
  el.className = `alert ${type}`;
  el.classList.remove("hidden");
}

function clearAuthAlert() {
  $("auth-alert").classList.add("hidden");
}

async function api(path, options = {}) {
  const headers = Object.assign({ "Content-Type": "application/json" }, options.headers || {});
  if (state.token) {
    headers["Authorization"] = `Bearer ${state.token}`;
  }
  const resp = await fetch(path, { ...options, headers });
  if (resp.status === 401 && state.token && !path.startsWith("/api/auth/login")) {
    handleAutoLogout("Session expired due to inactivity or invalid token.");
    throw new Error("Session expired.");
  }
  if (resp.status === 204) return null;
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.detail || `Request failed (${resp.status})`);
  }
  return data;
}

function formatDate(iso) {
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

/* Auth Tab Switching */
document.querySelectorAll("[data-auth-tab]").forEach((btn) => {
  btn.addEventListener("click", () => {
    clearAuthAlert();
    const target = btn.dataset.authTab;
    document.querySelectorAll("[data-auth-tab]").forEach((b) => b.classList.toggle("active", b === btn));
    $("login-form").classList.toggle("hidden", target !== "login");
    $("register-form").classList.toggle("hidden", target !== "register");
    $("reset-panel").classList.toggle("hidden", target !== "reset");
  });
});

$("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAuthAlert();
  try {
    const res = await api("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({
        username: $("login-email").value.trim(),
        password: $("login-password").value,
      }),
    });
    $("login-password").value = "";
    enterWorkspace(res.access_token, res.user);
  } catch (err) {
    showAuthAlert(err.message);
  }
});

$("register-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAuthAlert();
  const pw = $("reg-password").value;
  if (pw !== $("reg-confirm").value) {
    showAuthAlert("Passwords do not match.");
    return;
  }
  try {
    const uname = $("reg-email").value.trim();
    const res = await api("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({
        username: uname,
        full_name: $("reg-name").value.trim() || uname,
        password: pw,
      }),
    });
    $("reg-password").value = "";
    $("reg-confirm").value = "";
    enterWorkspace(res.access_token, res.user);
  } catch (err) {
    showAuthAlert(err.message);
  }
});

$("copy-recovery-btn").addEventListener("click", async () => {
  await navigator.clipboard.writeText($("recovery-key-display").textContent);
  $("copy-recovery-btn").textContent = "Copied";
  setTimeout(() => ($("copy-recovery-btn").textContent = "Copy Key"), 1500);
});

$("confirm-recovery-btn").addEventListener("click", () => {
  $("recovery-modal").classList.add("hidden");
  if (state.pendingRecoverySession) {
    const { token, user } = state.pendingRecoverySession;
    state.pendingRecoverySession = null;
    enterWorkspace(token, user);
  }
});

$("reset-request-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAuthAlert();
  try {
    const res = await api("/api/auth/password-reset/request", {
      method: "POST",
      body: JSON.stringify({ username: $("reset-email").value.trim() }),
    });
    const notice = $("reset-code-notice");
    notice.innerHTML = res.local_reset_token
      ? `Verification code generated (valid ${res.expires_in_minutes} min): <strong>${escapeHtml(res.local_reset_token)}</strong>`
      : escapeHtml(res.message);
    notice.classList.remove("hidden");
    $("reset-confirm-form").classList.remove("hidden");
  } catch (err) {
    showAuthAlert(err.message);
  }
});

$("reset-confirm-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAuthAlert();
  try {
    const res = await api("/api/auth/password-reset/confirm", {
      method: "POST",
      body: JSON.stringify({
        username: $("reset-email").value.trim(),
        reset_token: $("reset-token").value.trim(),
        new_password: $("reset-new-password").value,
      }),
    });
    $("reset-confirm-form").reset();
    $("reset-confirm-form").classList.add("hidden");
    $("reset-code-notice").classList.add("hidden");
    document.querySelector('[data-auth-tab="login"]').click();
    showAuthAlert(res.message, "success");
  } catch (err) {
    showAuthAlert(err.message);
  }
});

/* Workspace Entry & Inactivity Timer */
function enterWorkspace(token, user) {
  state.token = token;
  state.user = user;
  localStorage.setItem("mpn_token", token);
  setTheme(user.theme_preference || localStorage.getItem("mpn_theme") || "light");

  $("user-name-label").textContent = user.full_name;
  $("user-email-label").textContent = user.email;
  state.idleLimitSeconds = (user.inactivity_minutes || 15) * 60;
  resetIdleClock();
  startIdleMonitor();

  $("auth-screen").classList.add("hidden");
  $("app-shell").classList.remove("hidden");
  refreshWorkspace();
}

function handleAutoLogout(reason) {
  stopIdleMonitor();
  clearTimeout(state.saveTimer);
  state.token = null;
  state.user = null;
  state.notes = [];
  state.activeNoteId = null;
  localStorage.removeItem("mpn_token");
  $("idle-modal").classList.add("hidden");
  $("app-shell").classList.add("hidden");
  $("auth-screen").classList.remove("hidden");
  if (reason) showAuthAlert(reason, "error");
}

async function logoutNow() {
  try {
    if (state.dirty) await saveCurrentNote();
    await api("/api/auth/logout", { method: "POST" });
  } catch {
    // Ignore errors during explicit logout
  }
  handleAutoLogout(null);
}

function resetIdleClock() {
  state.lastActivityTs = Date.now();
  if (!$("idle-modal").classList.contains("hidden")) {
    $("idle-modal").classList.add("hidden");
  }
}

function startIdleMonitor() {
  stopIdleMonitor();
  state.idleInterval = setInterval(() => {
    if (!state.token) return;
    const elapsedSec = Math.floor((Date.now() - state.lastActivityTs) / 1000);
    const remaining = state.idleLimitSeconds - elapsedSec;
    if (remaining <= 0) {
      handleAutoLogout("Automatically signed out after inactivity.");
      return;
    }
    if (remaining <= 60) {
      $("idle-countdown-text").textContent = `You will be signed out in ${remaining} seconds due to inactivity.`;
      $("idle-modal").classList.remove("hidden");
    }
  }, 1000);
}

function stopIdleMonitor() {
  if (state.idleInterval) {
    clearInterval(state.idleInterval);
    state.idleInterval = null;
  }
}

["mousemove", "mousedown", "keydown", "scroll", "touchstart"].forEach((evt) => {
  window.addEventListener(evt, () => {
    if (state.token && $("idle-modal").classList.contains("hidden")) {
      state.lastActivityTs = Date.now();
    }
  }, { passive: true });
});

$("idle-stay-btn").addEventListener("click", async () => {
  resetIdleClock();
  try {
    await api("/api/auth/session/ping", { method: "POST" });
  } catch {
    // Handled by api()
  }
});
$("idle-logout-btn").addEventListener("click", logoutNow);
$("logout-btn").addEventListener("click", logoutNow);

/* Theme Toggles */
async function toggleTheme() {
  const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
  setTheme(next);
  if (state.token && state.user) {
    state.user.theme_preference = next;
    await api("/api/auth/preferences", {
      method: "PATCH",
      body: JSON.stringify({ theme_preference: next }),
    }).catch(() => {});
  }
}
$("theme-toggle-btn").addEventListener("click", toggleTheme);
$("auth-theme-toggle").addEventListener("click", toggleTheme);

/* Mobile Navigation */
function openSidebar() {
  $("sidebar").classList.add("open");
  $("sidebar-backdrop").classList.remove("hidden");
}
function closeSidebar() {
  $("sidebar").classList.remove("open");
  $("sidebar-backdrop").classList.add("hidden");
}
$("sidebar-open-btn").addEventListener("click", openSidebar);
$("sidebar-close-btn").addEventListener("click", closeSidebar);
$("sidebar-backdrop").addEventListener("click", closeSidebar);
$("mobile-back-btn").addEventListener("click", () => {
  $("app-shell").classList.remove("mobile-editing");
});

/* Workspace Data & Facets */
async function refreshWorkspace() {
  await Promise.all([loadFacets(), loadNotes()]);
}

async function loadFacets() {
  const data = await api("/api/notes/meta/facets");
  $("count-all").textContent = data.counts.all;
  $("count-favorites").textContent = data.counts.favorites;
  $("count-archived").textContent = data.counts.archived;

  const catList = $("category-list");
  catList.innerHTML = "";
  data.categories.forEach((cat) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `nav-item ${state.category === cat.name ? "active" : ""}`;
    btn.innerHTML = `<span>${escapeHtml(cat.name)}</span><span class="nav-count">${cat.count}</span>`;
    btn.addEventListener("click", () => {
      state.view = "all";
      state.category = state.category === cat.name ? null : cat.name;
      state.tag = null;
      syncNavHighlight();
      closeSidebar();
      loadNotes();
    });
    catList.appendChild(btn);
  });

  const tagList = $("tag-list");
  tagList.innerHTML = "";
  data.tags.forEach((t) => {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = `tag-chip ${state.tag === t.name ? "active" : ""}`;
    chip.textContent = `#${t.name}`;
    chip.addEventListener("click", () => {
      state.view = "all";
      state.tag = state.tag === t.name ? null : t.name;
      syncNavHighlight();
      closeSidebar();
      loadNotes();
    });
    tagList.appendChild(chip);
  });
}

function syncNavHighlight() {
  document.querySelectorAll("[data-view]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === state.view && !state.category && !state.tag);
  });
  const titles = {
    all: "All Notes",
    recent: "Recently Updated",
    favorites: "Favorites",
    archived: "Archived Notes",
  };
  let heading = titles[state.view] || "All Notes";
  if (state.category) heading = `Category: ${state.category}`;
  if (state.tag) heading = `Tag: #${state.tag}`;
  $("view-heading").textContent = heading;
}

async function loadNotes() {
  const params = new URLSearchParams({ view: state.view });
  if (state.category) params.set("category", state.category);
  if (state.tag) params.set("tag", state.tag);
  if (state.search.trim()) params.set("q", state.search.trim());

  const notes = await api(`/api/notes?${params.toString()}`);
  state.notes = notes;
  $("view-subheading").textContent = `${notes.length} encrypted ${notes.length === 1 ? "note" : "notes"}`;
  renderNotesList();

  if (state.activeNoteId) {
    const match = notes.find((n) => n.id === state.activeNoteId);
    if (match) {
      populateEditor(match, false);
    } else if (notes.length > 0) {
      populateEditor(notes[0], false);
    } else {
      showEmptyEditor();
    }
  } else if (notes.length > 0) {
    populateEditor(notes[0], false);
  } else {
    showEmptyEditor();
  }
}

function renderNotesList() {
  const container = $("notes-list");
  container.innerHTML = "";
  if (state.notes.length === 0) {
    container.innerHTML = '<div class="muted" style="padding:1rem; text-align:center;">No matching notes found.</div>';
    return;
  }
  state.notes.forEach((note) => {
    const card = document.createElement("div");
    card.className = `note-card ${note.id === state.activeNoteId ? "active" : ""}`;
    card.innerHTML = `
      <div class="note-card-top">
        <h4 class="note-card-title">${escapeHtml(note.title)}</h4>
        ${note.is_favorite ? '<span class="fav-marker">Starred</span>' : ""}
      </div>
      <p class="note-card-snippet">${escapeHtml(note.snippet || "Empty note")}</p>
      <div class="note-card-meta">
        <span>${escapeHtml(note.category)}</span>
        <span>${escapeHtml(formatDate(note.updated_at))}</span>
      </div>
    `;
    card.addEventListener("click", async () => {
      if (state.dirty) await saveCurrentNote();
      populateEditor(note, true);
    });
    container.appendChild(card);
  });
}

function showEmptyEditor() {
  state.activeNoteId = null;
  $("editor-empty").classList.remove("hidden");
  $("editor-surface-wrap").classList.add("hidden");
}

function populateEditor(note, enterMobileEdit) {
  state.activeNoteId = note.id;
  state.activeTags = [...(note.tags || [])];
  state.dirty = false;

  $("editor-empty").classList.add("hidden");
  $("editor-surface-wrap").classList.remove("hidden");
  $("note-title-input").value = note.title;
  $("note-editor").innerHTML = note.content_html || "";

  const catSelect = $("note-category-select");
  if (![...catSelect.options].some((o) => o.value === note.category)) {
    const opt = document.createElement("option");
    opt.value = note.category;
    opt.textContent = note.category;
    catSelect.appendChild(opt);
  }
  catSelect.value = note.category;

  renderTagPills();
  $("fav-btn").textContent = note.is_favorite ? "Favorited" : "Favorite";
  $("fav-btn").classList.toggle("active-state", note.is_favorite);
  $("archive-btn").textContent = note.is_archived ? "Restore" : "Archive";
  $("save-status").textContent = `Saved ${formatDate(note.updated_at)}`;

  document.querySelectorAll(".note-card").forEach((el, idx) => {
    el.classList.toggle("active", state.notes[idx] && state.notes[idx].id === note.id);
  });

  if (enterMobileEdit) {
    $("app-shell").classList.add("mobile-editing");
  }
}

function renderTagPills() {
  const wrap = $("note-tags-pills");
  wrap.innerHTML = "";
  state.activeTags.forEach((tag, idx) => {
    const pill = document.createElement("span");
    pill.className = "tag-pill";
    pill.innerHTML = `#${escapeHtml(tag)} <button type="button" aria-label="Remove tag">x</button>`;
    pill.querySelector("button").addEventListener("click", () => {
      state.activeTags.splice(idx, 1);
      renderTagPills();
      scheduleAutoSave();
    });
    wrap.appendChild(pill);
  });
}

/* Create, Auto-Save, Favorite, Archive, Delete */
async function createNewNote() {
  if (state.dirty) await saveCurrentNote();
  const created = await api("/api/notes", {
    method: "POST",
    body: JSON.stringify({
      title: "Untitled Note",
      content_html: "<p></p>",
      category: state.category || "Personal",
      tags: state.tag ? [state.tag] : [],
      is_favorite: state.view === "favorites",
    }),
  });
  if (state.view === "archived") state.view = "all";
  syncNavHighlight();
  state.activeNoteId = created.id;
  await refreshWorkspace();
  populateEditor(created, true);
  $("note-title-input").focus();
  $("note-title-input").select();
  closeSidebar();
}

function scheduleAutoSave() {
  if (!state.activeNoteId) return;
  state.dirty = true;
  $("save-status").textContent = "Saving...";
  clearTimeout(state.saveTimer);
  state.saveTimer = setTimeout(saveCurrentNote, 750);
}

async function saveCurrentNote() {
  if (!state.activeNoteId) return;
  clearTimeout(state.saveTimer);
  const noteId = state.activeNoteId;
  try {
    const updated = await api(`/api/notes/${noteId}`, {
      method: "PUT",
      body: JSON.stringify({
        title: $("note-title-input").value,
        content_html: $("note-editor").innerHTML,
        category: $("note-category-select").value,
        tags: state.activeTags,
      }),
    });
    state.dirty = false;
    $("save-status").textContent = `Saved ${formatDate(updated.updated_at)}`;
    const idx = state.notes.findIndex((n) => n.id === noteId);
    if (idx !== -1) state.notes[idx] = updated;
    renderNotesList();
    loadFacets();
  } catch (err) {
    $("save-status").textContent = `Save error: ${err.message}`;
  }
}

$("note-title-input").addEventListener("input", scheduleAutoSave);
$("note-category-select").addEventListener("change", scheduleAutoSave);
$("note-editor").addEventListener("input", scheduleAutoSave);
$("note-editor").addEventListener("change", (e) => {
  if (e.target && e.target.matches("input.note-checkbox")) {
    if (e.target.checked) {
      e.target.setAttribute("checked", "");
    } else {
      e.target.removeAttribute("checked");
    }
    scheduleAutoSave();
  }
});

$("note-tag-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === ",") {
    e.preventDefault();
    const raw = $("note-tag-input").value.trim().replace(/^#/, "");
    if (raw && !state.activeTags.some((t) => t.toLowerCase() === raw.toLowerCase())) {
      state.activeTags.push(raw.slice(0, 30));
      renderTagPills();
      scheduleAutoSave();
    }
    $("note-tag-input").value = "";
  }
});

document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s" && state.activeNoteId) {
    e.preventDefault();
    saveCurrentNote();
  }
});

$("fav-btn").addEventListener("click", async () => {
  if (!state.activeNoteId) return;
  if (state.dirty) await saveCurrentNote();
  const updated = await api(`/api/notes/${state.activeNoteId}/favorite`, { method: "PATCH" });
  await refreshWorkspace();
  populateEditor(updated, false);
});

$("archive-btn").addEventListener("click", async () => {
  if (!state.activeNoteId) return;
  if (state.dirty) await saveCurrentNote();
  await api(`/api/notes/${state.activeNoteId}/archive`, { method: "PATCH" });
  state.activeNoteId = null;
  $("app-shell").classList.remove("mobile-editing");
  await refreshWorkspace();
});

$("delete-btn").addEventListener("click", () => {
  if (state.activeNoteId) $("delete-modal").classList.remove("hidden");
});
$("cancel-delete-btn").addEventListener("click", () => $("delete-modal").classList.add("hidden"));
$("confirm-delete-btn").addEventListener("click", async () => {
  $("delete-modal").classList.add("hidden");
  if (!state.activeNoteId) return;
  await api(`/api/notes/${state.activeNoteId}`, { method: "DELETE" });
  state.activeNoteId = null;
  $("app-shell").classList.remove("mobile-editing");
  await refreshWorkspace();
});

/* Rich Text Toolbar */
document.querySelectorAll(".rte-toolbar [data-cmd]").forEach((btn) => {
  btn.addEventListener("click", () => {
    $("note-editor").focus();
    document.execCommand(btn.dataset.cmd, false, btn.dataset.val || null);
    scheduleAutoSave();
  });
});

$("insert-checklist-btn").addEventListener("click", () => {
  $("note-editor").focus();
  document.execCommand(
    "insertHTML",
    false,
    '<div class="checklist-item"><input type="checkbox" class="note-checkbox" /><span>Task item</span></div>'
  );
  scheduleAutoSave();
});

$("insert-link-btn").addEventListener("click", () => {
  const url = prompt("Enter URL (https://...):");
  if (url && /^https?:\/\//i.test(url.trim())) {
    $("note-editor").focus();
    document.execCommand("createLink", false, url.trim());
    scheduleAutoSave();
  }
});

/* Sidebar & Search Events */
document.querySelectorAll("[data-view]").forEach((btn) => {
  btn.addEventListener("click", () => {
    state.view = btn.dataset.view;
    state.category = null;
    state.tag = null;
    syncNavHighlight();
    closeSidebar();
    loadNotes();
  });
});

let searchTimer = null;
$("search-input").addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    state.search = $("search-input").value;
    loadNotes();
  }, 220);
});

$("new-note-sidebar-btn").addEventListener("click", createNewNote);
$("new-note-top-btn").addEventListener("click", createNewNote);
$("empty-new-btn").addEventListener("click", createNewNote);

/* Settings Modal */
$("open-settings-btn").addEventListener("click", () => {
  if (!state.user) return;
  $("settings-name").value = state.user.full_name;
  $("settings-theme").value = state.user.theme_preference || "light";
  $("settings-inactivity").value = String(state.user.inactivity_minutes || 15);
  $("settings-modal").classList.remove("hidden");
});
$("close-settings-btn").addEventListener("click", () => $("settings-modal").classList.add("hidden"));
$("cancel-settings-btn").addEventListener("click", () => $("settings-modal").classList.add("hidden"));

$("settings-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const updated = await api("/api/auth/preferences", {
    method: "PATCH",
    body: JSON.stringify({
      full_name: $("settings-name").value.trim(),
      theme_preference: $("settings-theme").value,
      inactivity_minutes: Number($("settings-inactivity").value),
    }),
  });
  state.user = updated;
  $("user-name-label").textContent = updated.full_name;
  setTheme(updated.theme_preference);
  state.idleLimitSeconds = updated.inactivity_minutes * 60;
  resetIdleClock();
  $("settings-modal").classList.add("hidden");
});

/* Bootstrap */
(async function init() {
  setTheme(localStorage.getItem("mpn_theme") || "light");
  if (!state.token) return;
  try {
    const user = await api("/api/auth/me");
    enterWorkspace(state.token, user);
  } catch {
    handleAutoLogout(null);
  }
})();
