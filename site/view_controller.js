const appElement = document.getElementById("app");
const viewToggle = document.getElementById("viewToggle");
let currentNavigation = { view: "solutions", id: null };
viewToggle.setAttribute("aria-label", "Switch to problem view");

function navigateToView(view, id = null) {
  if (view !== "solutions" && view !== "problems") {
    throw new Error(`Unknown graph view: ${view}`);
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
}

viewToggle.addEventListener("click", () => {
  navigateToView(
    appElement.dataset.view === "solutions" ? "problems" : "solutions"
  );
});

window.WorldviewView = Object.freeze({
  navigate: navigateToView,
  get currentNavigation() {
    return currentNavigation;
  },
  get activeView() {
    return appElement.dataset.view;
  },
});
