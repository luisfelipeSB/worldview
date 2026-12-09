const appElement = document.getElementById("app");
const viewToggle = document.getElementById("viewToggle");
const navigationControls = document.getElementById("navigationControls");
const backButton = document.getElementById("backButton");
const forwardButton = document.getElementById("forwardButton");
let currentNavigation = { view: "solutions", id: null };
const navigationHistory = [];
let historyIndex = -1;
viewToggle.setAttribute("aria-label", "Switch to problem view");

function updateNavigationControls() {
  backButton.disabled = historyIndex <= 0;
  forwardButton.disabled = historyIndex >= navigationHistory.length - 1;
  navigationControls.classList.toggle("visible", navigationHistory.length > 0);
}

function navigateToView(view, id = null, { recordHistory = true } = {}) {
  if (view !== "solutions" && view !== "problems") {
    throw new Error(`Unknown graph view: ${view}`);
  }

  if (recordHistory && id !== null) {
    const currentEntry = navigationHistory[historyIndex];
    if (currentEntry?.view !== view || currentEntry.id !== id) {
      navigationHistory.splice(historyIndex + 1);
      navigationHistory.push({ view, id });
      historyIndex = navigationHistory.length - 1;
    }
  }

  appElement.dataset.view = view;
  currentNavigation = { view, id };
  const nextView = view === "solutions" ? "problems" : "solutions";
  const nextViewLabel = nextView === "solutions" ? "solution" : "problem";
  viewToggle.textContent = `${nextViewLabel[0].toUpperCase()}${nextViewLabel.slice(1)} view`;
  viewToggle.setAttribute("aria-label", `Switch to ${nextViewLabel} view`);
  window.dispatchEvent(
    new CustomEvent("worldview:navigate", { detail: { view, id } })
  );
  updateNavigationControls();
}

function clearNavigationHistory() {
  navigationHistory.length = 0;
  historyIndex = -1;
  currentNavigation = { view: appElement.dataset.view, id: null };
  updateNavigationControls();
}

function navigateHistory(direction) {
  const nextIndex = historyIndex + direction;
  if (nextIndex < 0 || nextIndex >= navigationHistory.length) return;

  historyIndex = nextIndex;
  const entry = navigationHistory[historyIndex];
  navigateToView(entry.view, entry.id, { recordHistory: false });
}

viewToggle.addEventListener("click", () => {
  navigateToView(
    appElement.dataset.view === "solutions" ? "problems" : "solutions"
  );
});

backButton.addEventListener("click", () => navigateHistory(-1));
forwardButton.addEventListener("click", () => navigateHistory(1));
document.getElementById("sidePaneClose").addEventListener("click", () => {
  clearNavigationHistory();
  navigateToView(appElement.dataset.view);
  viewToggle.focus();
});

window.WorldviewView = Object.freeze({
  navigate: navigateToView,
  clearHistory: clearNavigationHistory,
  get currentNavigation() {
    return currentNavigation;
  },
  get activeView() {
    return appElement.dataset.view;
  },
});
