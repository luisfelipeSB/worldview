(function () {
  const SPLASH_STORAGE_KEY = "worldview-splash-seen";
  const FOREWORD_URL = "data/foreword.md";

  const rootEl = document.documentElement;
  const introEl = document.getElementById("splashIntro");
  const forewordEl = document.getElementById("splashForeword");
  const forewordContentEl = document.getElementById("forewordContent");
  const closeButtonEl = document.getElementById("splashClose");
  let forewordLoaded = false;

  function transition(update) {
    if (document.startViewTransition) document.startViewTransition(update);
    else update();
  }

  function showIntro() {
    forewordEl.hidden = true;
    introEl.hidden = false;
    document.getElementById("splash").scrollTop = 0;
  }

  function openSplash() {
    transition(() => {
      showIntro();
      rootEl.classList.add("splash-open");
      document.getElementById("startButton").focus();
    });
  }

  function closeSplash() {
    transition(() => rootEl.classList.remove("splash-open"));
    try {
      localStorage.setItem(SPLASH_STORAGE_KEY, "true");
    } catch {}
  }

  function back() {
    if (forewordEl.hidden) closeSplash();
    else transition(showIntro);
  }

  async function showForeword() {
    if (!forewordLoaded) {
      try {
        const response = await fetch(FOREWORD_URL);
        if (!response.ok) throw new Error(response.statusText);
        forewordContentEl.innerHTML = renderMarkdown(await response.text());
        forewordLoaded = true;
      } catch {
        forewordContentEl.textContent = "The foreword could not be loaded.";
      }
    }
    transition(() => {
      introEl.hidden = true;
      forewordEl.hidden = false;
      document.getElementById("splash").scrollTop = 0;
    });
  }

  closeButtonEl.addEventListener("click", back);
  document.getElementById("startButton").addEventListener("click", closeSplash);
  document.getElementById("forewordLink").addEventListener("click", (event) => {
    event.preventDefault();
    showForeword();
  });
  document.getElementById("infoButton").addEventListener("click", openSplash);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && rootEl.classList.contains("splash-open")) back();
  });
})();
