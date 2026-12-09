const appElement = document.getElementById("app");
const viewToggle = document.getElementById("viewToggle");
const navigationControls = document.getElementById("navigationControls");
const backButton = document.getElementById("backButton");
const forwardButton = document.getElementById("forwardButton");
const NAVIGATION_STORAGE_KEY = "worldview-navigation";
let currentNavigation = { view: "solutions", id: null };
let recordsBySlug = null;
let slugByRecord = null;
let navigationHistory = [];
let historyIndex = 0;
let sessionId = `${Date.now()}-${Math.random()}`;
let lastUrl = location.href;
let pendingNavigation = null;

function saveNavigation() {
  try {
    sessionStorage.setItem(NAVIGATION_STORAGE_KEY, JSON.stringify({
      sessionId, entries: navigationHistory,
    }));
  } catch (error) {
    console.error("Could not save navigation history:", error);
  }
}

function updateNavigationControls() {
  backButton.disabled = historyIndex <= 0;
  forwardButton.disabled = historyIndex >= navigationHistory.length - 1;
  navigationControls.classList.toggle("visible", navigationHistory.length > 1);
}

function applyNavigation(entry) {
  currentNavigation = { view: entry.view, id: entry.id };
  appElement.dataset.view = entry.view;
  const nextView = entry.view === "solutions" ? "problem" : "solution";
  viewToggle.textContent = `${nextView[0].toUpperCase()}${nextView.slice(1)} view`;
  viewToggle.setAttribute("aria-label", `Switch to ${nextView} view`);
  window.dispatchEvent(new CustomEvent("worldview:navigate", { detail: currentNavigation }));
  if (entry.invalidHash) {
    document.getElementById("noteTitle").textContent = "Note not found";
    document.getElementById("noteContent").textContent = `No note matches ${entry.hash}.`;
    appElement.classList.add("pane-open");
  }
  updateNavigationControls();
}

function slugify(title) {
  return title.normalize("NFKD").toLowerCase()
    .replace(/\p{M}/gu, "")
    .replace(/[^\p{L}\p{N}]+/gu, "-")
    .replace(/^-|-$/g, "") || "note";
}

function recordKey(view, id) {
  return JSON.stringify([view, id]);
}

function registerRecords(records) {
  const groups = new Map();
  for (const record of records) {
    const slug = slugify(record.title);
    if (!groups.has(slug)) groups.set(slug, []);
    groups.get(slug).push(record);
  }
  recordsBySlug = new Map();
  slugByRecord = new Map();
  for (const [slug, group] of groups) {
    for (const record of group) {
      const uniqueSlug = group.length === 1 ? slug : `${slug}--${record.type}--${record.id}`;
      const key = recordKey(record.view, record.id);
      if (recordsBySlug.has(uniqueSlug) || slugByRecord.has(key)) {
        throw new Error(`Duplicate navigation record: ${record.id}`);
      }
      recordsBySlug.set(uniqueSlug, record);
      slugByRecord.set(key, uniqueSlug);
    }
  }
  restoreNavigation();
  if (pendingNavigation) {
    const { view, id } = pendingNavigation;
    pendingNavigation = null;
    navigateToView(view, id);
  }
}

function entryFromLocation(view) {
  const hash = location.hash;
  if (!hash) return { view, id: null, hash };
  let slug;
  try {
    slug = decodeURIComponent(hash.slice(1));
  } catch (error) {
    if (!(error instanceof URIError)) throw error;
    return { view, id: null, hash, invalidHash: true };
  }
  const record = recordsBySlug.get(slug);
  return record
    ? { view: record.view, id: record.id, hash }
    : { view, id: null, hash, invalidHash: true };
}

function stateFor(index) {
  return { ...history.state, worldview: { sessionId, index } };
}

function restoreNavigation() {
  let saved;
  try {
    saved = JSON.parse(sessionStorage.getItem(NAVIGATION_STORAGE_KEY));
  } catch (error) {
    console.error("Could not restore navigation history:", error);
  }
  const state = history.state?.worldview;
  if (saved && state && saved.sessionId === state.sessionId && Array.isArray(saved.entries) &&
      Number.isInteger(state.index) && saved.entries[state.index]) {
    sessionId = saved.sessionId;
    navigationHistory = saved.entries;
    historyIndex = state.index;
  }
  const previous = navigationHistory[historyIndex];
  const entry = entryFromLocation(previous?.view || "solutions");
  navigationHistory[historyIndex] = entry;
  history.replaceState(stateFor(historyIndex), "", location.href);
  lastUrl = location.href;
  saveNavigation();
  applyNavigation(entry);
}

function navigateToView(view, id = null) {
  if (view !== "solutions" && view !== "problems") {
    throw new Error(`Unknown graph view: ${view}`);
  }
  if (!recordsBySlug) {
    pendingNavigation = { view, id };
    return;
  }
  const slug = id === null ? null : slugByRecord?.get(recordKey(view, id));
  if (id !== null && !slug) throw new Error(`Unknown ${view} note: ${id}`);
  const hash = slug === null ? "" : `#${encodeURIComponent(slug)}`;
  const entry = { view, id, hash };
  const current = navigationHistory[historyIndex];
  if (!current || current.view !== view || current.id !== id || current.hash !== hash) {
    navigationHistory.splice(historyIndex + 1);
    navigationHistory.push(entry);
    historyIndex = navigationHistory.length - 1;
    history.pushState(stateFor(historyIndex), "", `${location.pathname}${location.search}${hash}`);
    lastUrl = location.href;
    saveNavigation();
  }
  applyNavigation(entry);
}

function onLocationChange() {
  if (!recordsBySlug) return;
  const state = history.state?.worldview;
  const existing = state?.sessionId === sessionId && navigationHistory[state.index];
  if (existing && existing.hash === location.hash) {
    historyIndex = state.index;
    navigationHistory[historyIndex] = entryFromLocation(existing.view);
  } else {
    navigationHistory.splice(historyIndex + 1);
    navigationHistory.push(entryFromLocation(currentNavigation.view));
    historyIndex = navigationHistory.length - 1;
    history.replaceState(stateFor(historyIndex), "", location.href);
  }
  lastUrl = location.href;
  saveNavigation();
  applyNavigation(navigationHistory[historyIndex]);
}

window.addEventListener("popstate", onLocationChange);
window.addEventListener("hashchange", () => {
  if (location.href !== lastUrl) onLocationChange();
});
viewToggle.addEventListener("click", () => {
  navigateToView(appElement.dataset.view === "solutions" ? "problems" : "solutions");
});
backButton.addEventListener("click", () => history.back());
forwardButton.addEventListener("click", () => history.forward());
document.getElementById("sidePaneClose").addEventListener("click", () => {
  navigateToView(appElement.dataset.view);
  viewToggle.focus();
});

window.WorldviewView = Object.freeze({
  navigate: navigateToView,
  registerRecords,
  get currentNavigation() {
    return currentNavigation;
  },
  get activeView() {
    return appElement.dataset.view;
  },
});
