const GRAPH_URL = "data/graph.json";
const THEME_STORAGE_KEY = "worldview-theme";

const svg = d3.select("#graph");
const appEl = document.getElementById("app");
const graphPane = document.getElementById("graphPane");
const sidePaneEl = document.getElementById("sidePane");
const sidePaneResizerEl = document.getElementById("sidePaneResizer");
const themeToggleEl = document.getElementById("themeToggle");

const noteTitleEl = document.getElementById("noteTitle");
const noteContentEl = document.getElementById("noteContent");
const parentReferencesEl = document.getElementById("parentReferences");
const navigationControlsEl = document.getElementById("navigationControls");
const backButtonEl = document.getElementById("backButton");
const forwardButtonEl = document.getElementById("forwardButton");

const entityFilterEl = document.getElementById("entityFilter");
const entityFilterBodyEl = document.getElementById("entityFilterBody");

const searchInput = document.getElementById("searchInput");
const searchResultsEl = document.getElementById("searchResults");

function applyTheme(theme) {
  const isDark = theme === "dark";
  document.documentElement.dataset.theme = theme;
  themeToggleEl.textContent = isDark ? "☀️" : "🌙";
  themeToggleEl.setAttribute("aria-label", `Switch to ${isDark ? "light" : "dark"} mode`);
  themeToggleEl.setAttribute("aria-pressed", String(isDark));
}

function initThemeToggle() {
  const savedTheme = localStorage.getItem(THEME_STORAGE_KEY);
  const initialTheme =
    savedTheme === "light" || savedTheme === "dark"
      ? savedTheme
      : window.matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark"
        : "light";

  applyTheme(initialTheme);

  themeToggleEl.addEventListener("click", () => {
    const nextTheme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    applyTheme(nextTheme);
    localStorage.setItem(THEME_STORAGE_KEY, nextTheme);
  });
}

function getSidePaneWidthLimits() {
  return {
    min: Math.min(260, window.innerWidth / 2),
    max: window.innerWidth * 0.75,
  };
}

function updateSidePaneResizerAria(width = sidePaneEl.getBoundingClientRect().width) {
  const { min, max } = getSidePaneWidthLimits();
  const value = Math.round(Math.max(min, Math.min(max, width)));
  sidePaneResizerEl.setAttribute("aria-valuemin", String(Math.round(min)));
  sidePaneResizerEl.setAttribute("aria-valuemax", String(Math.round(max)));
  sidePaneResizerEl.setAttribute("aria-valuenow", String(value));
}

function setSidePaneWidth(width) {
  const { min, max } = getSidePaneWidthLimits();
  const clampedWidth = Math.round(Math.max(min, Math.min(max, width)));
  sidePaneEl.style.setProperty("--side-pane-width", `${clampedWidth}px`);
  updateSidePaneResizerAria(clampedWidth);
}

function initSidePaneResizer() {
  let activePointerId = null;
  updateSidePaneResizerAria();
  window.addEventListener("resize", () => updateSidePaneResizerAria());

  const stopResizing = (event) => {
    if (event.pointerId !== activePointerId) return;
    activePointerId = null;
    appEl.classList.remove("resizing-pane");
    sidePaneResizerEl.classList.remove("resizing");
  };

  sidePaneResizerEl.addEventListener("pointerdown", (event) => {
    if (!event.isPrimary || event.button !== 0) return;
    activePointerId = event.pointerId;
    sidePaneResizerEl.setPointerCapture(event.pointerId);
    appEl.classList.add("resizing-pane");
    sidePaneResizerEl.classList.add("resizing");
    setSidePaneWidth(event.clientX);
    event.preventDefault();
  });

  sidePaneResizerEl.addEventListener("pointermove", (event) => {
    if (event.pointerId === activePointerId) setSidePaneWidth(event.clientX);
  });
  sidePaneResizerEl.addEventListener("pointerup", stopResizing);
  sidePaneResizerEl.addEventListener("pointercancel", stopResizing);
  sidePaneResizerEl.addEventListener("lostpointercapture", stopResizing);

  sidePaneResizerEl.addEventListener("keydown", (event) => {
    const currentWidth = sidePaneEl.getBoundingClientRect().width;
    const step = event.shiftKey ? 40 : 10;
    const nextWidth = {
      ArrowLeft: currentWidth - step,
      ArrowRight: currentWidth + step,
      Home: getSidePaneWidthLimits().min,
      End: getSidePaneWidthLimits().max,
    }[event.key];

    if (nextWidth === undefined) return;
    event.preventDefault();
    setSidePaneWidth(nextWidth);
  });
}

initThemeToggle();
initSidePaneResizer();

async function main() {
  const res = await fetch(GRAPH_URL, { cache: "no-store" });
  if (!res.ok) throw new Error(`Failed to load ${GRAPH_URL}`);
  const graph = await res.json();

  const nodes = graph.nodes.map((n) => ({ ...n }));
  const links = graph.links.map((l) => ({ ...l }));
  const roots = graph.roots || [];
  const solutions = graph.solutions || [];
  const components = graph.components || [];

  const entityTree = graph.entityTree || [];

  const inbound = graph.inbound || {};
  const outbound = graph.outbound || {};

  const nodeById = new Map(nodes.map((n) => [n.id, n]));
  const solutionById = new Map(solutions.map((s) => [s.id, s]));
  const componentById = new Map(components.map((c) => [c.id, c]));

  // Map for looking up any node/solution/component by ID
  const allById = new Map([...nodeById, ...solutionById, ...componentById]);

  function setSvgSize() {
    const rect = graphPane.getBoundingClientRect();
    svg.attr("viewBox", `0 0 ${rect.width} ${rect.height}`);
    return { width: rect.width, height: rect.height };
  }

  let { width, height } = setSvgSize();

  computeLayout(nodes, links, roots, width, height, outbound);

  for (const n of nodes) {
    n.x = n.tx;
    n.y = n.ty;
    // Pin README node to the center
    if (n.id === "README") {
      n.fx = n.tx;
      n.fy = n.ty;
    }
  }

  const g = svg.append("g");

  const zoom = d3
    .zoom()
    .scaleExtent([0.08, 10])
    .on("start", (event) => {
      const se = event.sourceEvent;
      if (!se) return;
      if (se.type === "wheel") return;
      if (isEventOnNode(se)) return;
      svg.classed("panning", true);
    })
    .on("zoom", (event) => {
      g.attr("transform", event.transform);
    })
    .on("end", () => {
      svg.classed("panning", false);
    });

  svg.call(zoom);

  const defs = svg.append("defs");
  defs
    .append("marker")
    .attr("id", "arrow")
    .attr("viewBox", "0 -5 10 10")
    .attr("refX", 0)
    .attr("refY", 0)
    .attr("markerWidth", 7)
    .attr("markerHeight", 7)
    .attr("orient", "auto")
    .append("path")
    .attr("d", "M0,-5L10,0L0,5")
    .attr("fill", "context-stroke")
    .attr("stroke", "none");

  const linkSel = g
    .append("g")
    .attr("class", "links")
    .selectAll("line")
    .data(links)
    .join("line")
    .attr("class", "link")
    .attr("marker-end", "url(#arrow)");

  const nodeSel = g
    .append("g")
    .attr("class", "nodes")
    .selectAll("g")
    .data(nodes)
    .join("g")
    .attr("class", "node");

  const affectedEntitiesById = new Map(
    nodes.map((n) => [n.id, new Set(n.affectedEntities || [])])
  );

  const selectedEntities = new Set();
  const checkboxByEntity = new Map();
  const childrenByEntity = new Map();

  let selectedNeighborhoodIds = null;
  let isFilteringBySolutionOrComponent = false;

  function nodeMatchesSelectedEntities(nodeId) {
    const set = affectedEntitiesById.get(nodeId);
    if (!set || set.size === 0) return false;
    for (const e of selectedEntities) {
      if (set.has(e)) return true;
    }
    return false;
  }

  function updateFilterEffects() {
    // Handle solution/component filtering
    if (isFilteringBySolutionOrComponent) {
      nodeSel.classed("filter-dim", (d) => {
        if (!selectedNeighborhoodIds) return true; // Dim all if no neighborhood (component case)
        return !selectedNeighborhoodIds.has(d.id); // Dim if not in the addressed set (solution case)
      });

      linkSel.classed("filter-dim", (l) => {
        if (!selectedNeighborhoodIds) return true; // Dim all if no neighborhood (component case)
        const s = l.source.id || l.source;
        const t = l.target.id || l.target;
        return !(selectedNeighborhoodIds.has(s) || selectedNeighborhoodIds.has(t));
      });
      return;
    }

    // Handle entity-based filtering
    if (selectedEntities.size === 0) {
      nodeSel.classed("filter-dim", false);
      linkSel.classed("filter-dim", false);
      return;
    }

    nodeSel.classed("filter-dim", (d) => {
      if (selectedNeighborhoodIds && selectedNeighborhoodIds.has(d.id)) return false;
      return !nodeMatchesSelectedEntities(d.id);
    });

    linkSel.classed("filter-dim", (l) => {
      const s = l.source.id || l.source;
      const t = l.target.id || l.target;
      if (selectedNeighborhoodIds && (selectedNeighborhoodIds.has(s) || selectedNeighborhoodIds.has(t))) {
        return false;
      }
      return !(nodeMatchesSelectedEntities(s) || nodeMatchesSelectedEntities(t));
    });
  }

  function getChildEntities(parentName) {
    return childrenByEntity.get(parentName) || [];
  }

  function setChildrenChecked(parentName, checked) {
    const children = getChildEntities(parentName);
    for (const childName of children) {
      const childCheckbox = checkboxByEntity.get(childName);
      if (childCheckbox) {
        childCheckbox.checked = checked;
        setChildrenChecked(childName, checked);
      }
    }
  }

  function updateParentCheckboxes(childName) {
    for (const [parentName, children] of childrenByEntity.entries()) {
      if (children.includes(childName)) {
        const parentCheckbox = checkboxByEntity.get(parentName);
        if (parentCheckbox) {
          const allChildrenChecked = children.every((child) => checkboxByEntity.get(child)?.checked);
          parentCheckbox.checked = allChildrenChecked;
          if (parentName !== childName) updateParentCheckboxes(parentName);
        }
      }
    }
  }

  function onEntityCheckboxChange(changedName) {
    const checkbox = checkboxByEntity.get(changedName);
    if (!checkbox) return;

    if (checkbox.checked) {
      selectedEntities.add(changedName);
      setChildrenChecked(changedName, true);
    } else {
      selectedEntities.delete(changedName);
      setChildrenChecked(changedName, false);
    }

    updateParentCheckboxes(changedName);
    updateFilterEffects();
  }

  function renderEntityName(name, depth = 0) {
    const row = document.createElement("div");
    row.className = "entityItem";
    row.style.marginLeft = `${depth * 16}px`;
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.addEventListener("click", (e) => e.stopPropagation());
    cb.addEventListener("change", () => onEntityCheckboxChange(name));
    checkboxByEntity.set(name, cb);
    const label = document.createElement("span");
    label.className = "entityLabel";
    label.textContent = name;
    row.appendChild(cb);
    row.appendChild(label);
    return row;
  }

  function renderEntityTree(node, depth = 0) {
    const elements = [];
    if (node?.name) {
      elements.push(renderEntityName(node.name, depth));
      if (node.children && node.children.length > 0) {
        const childNames = node.children.map((child) => child.name).filter(Boolean);
        if (childNames.length > 0) {
          childrenByEntity.set(node.name, childNames);
        }
      }
    }
    (node?.children || []).forEach((child) => {
      elements.push(...renderEntityTree(child, depth + 1));
    });
    return elements;
  }

  function initEntityFilterUI() {
    if (!entityFilterEl || !entityFilterBodyEl) return;
    if (!entityTree?.length) {
      entityFilterBodyEl.textContent = "No entities loaded (missing entityTree in data/graph.json). Re-run scripts/build_graph.py.";
      return;
    }
    entityFilterBodyEl.innerHTML = "";
    checkboxByEntity.clear();
    entityTree.forEach((rootNode) => {
      renderEntityTree(rootNode).forEach((el) => entityFilterBodyEl.appendChild(el));
    });
  }

  const getSizeMultiplier = (d) => {
    if (d.id === "README") return 1.5;
    const pathLen = d.ancestorPath?.length || 0;
    if (pathLen === 1) return 1.125;
    if (pathLen === 2) return 1.35;
    if (pathLen === 3) return 1.125;
    return 1;
  };

  const diamondPath = (size) => {
    return `M 0 ${-size} L ${size} 0 L 0 ${size} L ${-size} 0 Z`;
  };

  nodeSel.each(function (d) {
    const multiplier = getSizeMultiplier(d);
    const baseSize = roots.includes(d.id) ? 14 : 9;
    const size = baseSize * multiplier;

    if (d.id === "README") {
      // Diamond shape for README
      d3.select(this)
        .append("path")
        .attr("d", diamondPath(size))
        .attr("fill", (node) => node.color)
        .style("stroke", "black")
        .style("stroke-width", 2);
    } else {
      // Circle for all other nodes
      d3.select(this)
        .append("circle")
        .attr("r", size)
        .attr("fill", (node) => node.color);
    }

    // Add outer circles for each addressing solution
    if (d.addressingSolutionIds && d.addressingSolutionIds.length > 0) {
      const addressingRadius = size + 5;
      d.addressingSolutionIds.forEach((solId, index) => {
        const solution = solutionById.get(solId);
        if (solution) {
          d3.select(this)
            .append("circle")
            .attr("r", addressingRadius)
            .attr("fill", "none")
            .style("stroke", solution.color)
            .style("stroke-width", 3);
        }
      });
    }
  });

  const label = nodeSel
    .append("text")
    .attr("text-anchor", "middle")
    .attr("x", 0)
    .attr("y", (d) => {
      const multiplier = getSizeMultiplier(d);
      return (roots.includes(d.id) ? 20 : 18) * multiplier;
    })
    .attr("font-weight", (d) => {
      const pathLen = d.ancestorPath?.length || 0;
      return (pathLen >= 1 && pathLen <= 3) || d.id === "README" ? "bold" : "normal";
    })
    .text((d) => d.title);

  wrapText(label, 105);
  nodeSel.append("title").text((d) => d.title);

  const getNodeEl = (e) => e.sourceEvent?.target?.closest?.(".node");
  const drag = d3.drag()
    .on("start", (event, d) => {
      if (!event.active) sim.alphaTarget(0.2).restart();
      d.fx = d.x;
      d.fy = d.y;
      getNodeEl(event)?.classList.add("dragging");
    })
    .on("drag", (event, d) => {
      d.fx = event.x;
      d.fy = event.y;
    })
    .on("end", (event, d) => {
      if (!event.active) sim.alphaTarget(0);
      getNodeEl(event)?.classList.remove("dragging");
    });

  nodeSel.call(drag);

  const rootSet = new Set(roots);
  for (const n of nodes) {
    if (rootSet.has(n.id)) {
      n.fx = n.tx;
      n.fy = n.ty;
    }
  }

  const sim = d3
    .forceSimulation(nodes)
    .force(
      "link",
      d3
        .forceLink(links)
        .id((d) => d.id)
        .distance(120)
        .strength(0.16)
    )
    .force("charge", d3.forceManyBody().strength(-165))
    .force(
      "collide",
      d3
        .forceCollide()
        .radius((d) => {
          const multiplier = getSizeMultiplier(d);
          const baseRadius = roots.includes(d.id) ? 44 : 34;
          return baseRadius * multiplier;
        })
        .iterations(3)
    )
    .force("x", d3.forceX((d) => d.tx).strength(0.18))
    .force("y", d3.forceY((d) => d.ty).strength(0.18))
    .alpha(0.7)
    .alphaDecay(0.045)
    .on("tick", ticked);

  // Stop the simulation after 4 seconds to improve performance
  setTimeout(() => sim.alphaDecay(0.99), 4000);
  
  function ticked() {
    const getLineCoords = (d, isStart) => {
      const s = nodeById.get(d.source.id || d.source);
      const t = nodeById.get(d.target.id || d.target);
      const dx = t.x - s.x, dy = t.y - s.y;
      const dist = Math.hypot(dx, dy) || 1;
      const startNode = isStart ? s : t;
      const baseRad = rootSet.has(startNode.id) ? 14 : 9;
      const rad = baseRad * getSizeMultiplier(startNode);
      const offset = isStart ? rad : rad + 7;
      const mult = (dx / dist) * offset;
      return [isStart ? s.x + mult : t.x - mult, isStart ? s.y + (dy / dist) * offset : t.y - (dy / dist) * offset];
    };

    linkSel
      .attr("x1", (d) => getLineCoords(d, true)[0])
      .attr("y1", (d) => getLineCoords(d, true)[1])
      .attr("x2", (d) => getLineCoords(d, false)[0])
      .attr("y2", (d) => getLineCoords(d, false)[1]);

    nodeSel.attr("transform", (d) => `translate(${d.x},${d.y})`);
  }

  initEntityFilterUI();
  updateFilterEffects();

  let selectedId = null;

  const navigationHistory = [];
  let currentHistoryIndex = -1;
  let isNavigating = false;

  function updateNavigationButtons() {
    const canGoBack = currentHistoryIndex > 0;
    const canGoForward = currentHistoryIndex < navigationHistory.length - 1;
    const hasHistory = navigationHistory.length > 0;

    backButtonEl.disabled = !canGoBack;
    forwardButtonEl.disabled = !canGoForward;

    if (hasHistory) {
      navigationControlsEl.classList.add("visible");
    } else {
      navigationControlsEl.classList.remove("visible");
    }
  }

  function addToHistory(id) {
    if (isNavigating) return;
    if (navigationHistory[currentHistoryIndex] === id) return;

    if (currentHistoryIndex < navigationHistory.length - 1) {
      navigationHistory.splice(currentHistoryIndex + 1);
    }

    navigationHistory.push(id);
    currentHistoryIndex = navigationHistory.length - 1;
    updateNavigationButtons();
  }

  function navigateBack() {
    if (window.WorldviewView.activeView !== "problems") return;
    if (currentHistoryIndex > 0) {
      currentHistoryIndex--;
      isNavigating = true;
      selectNode(navigationHistory[currentHistoryIndex], { zoomTo: true });
      isNavigating = false;
      updateNavigationButtons();
    }
  }

  function navigateForward() {
    if (window.WorldviewView.activeView !== "problems") return;
    if (currentHistoryIndex < navigationHistory.length - 1) {
      currentHistoryIndex++;
      isNavigating = true;
      selectNode(navigationHistory[currentHistoryIndex], { zoomTo: true });
      isNavigating = false;
      updateNavigationButtons();
    }
  }

  function clearSelection() {
    selectedId = null;
    selectedNeighborhoodIds = null;
    isFilteringBySolutionOrComponent = false;
    nodeSel.classed("selected", false).classed("neighbor", false).classed("dim", false);
    linkSel.classed("active", false).classed("dim", false);
    linkSel.attr("marker-end", "url(#arrow)");
    noteTitleEl.textContent = "Select a node";
    parentReferencesEl.innerHTML = "";
    parentReferencesEl.classList.remove("visible");
    noteContentEl.innerHTML = "";
    appEl.classList.remove("pane-open");

    navigationHistory.length = 0;
    currentHistoryIndex = -1;
    updateNavigationButtons();

    updateFilterEffects();
  }

  function selectNode(id, { zoomTo = true } = {}) {
    const item = allById.get(id);
    if (!item) return;

    selectedId = id;

    const isGraphNode = nodeById.has(id);

    if (isGraphNode) {
      const node = nodeById.get(id);
      const inboundSet = new Set(inbound[id] || []);
      const outboundSet = new Set(outbound[id] || []);

      const neighborSet = new Set([id, ...inboundSet, ...outboundSet]);
      selectedNeighborhoodIds = neighborSet;

      nodeSel
        .classed("selected", (d) => d.id === id)
        .classed("neighbor", (d) => d.id !== id && neighborSet.has(d.id))
        .classed("dim", (d) => !neighborSet.has(d.id));

      linkSel
        .classed("active", (l) => {
          const s = l.source.id || l.source;
          const t = l.target.id || l.target;
          return (s === id && outboundSet.has(t)) || (t === id && inboundSet.has(s));
        })
        .classed("dim", (l) => {
          const s = l.source.id || l.source;
          const t = l.target.id || l.target;
          return !(
            (s === id && outboundSet.has(t)) ||
            (t === id && inboundSet.has(s))
          );
        });
    } else {
      selectedNeighborhoodIds = null;
      nodeSel.classed("selected", false).classed("neighbor", false).classed("dim", false);
      linkSel.classed("active", false).classed("dim", false);

      // Handle filtering for solutions and components
      const solution = solutionById.get(id);
      if (solution && solution.addresses) {
        selectedNeighborhoodIds = new Set(solution.addresses);
        isFilteringBySolutionOrComponent = true;
        zoomTo = true; // Will zoom out for solutions
      } else {
        selectedNeighborhoodIds = new Set();
        isFilteringBySolutionOrComponent = true;
        zoomTo = false; // Don't zoom for components
      }
    }

    noteTitleEl.textContent = item.title;

    // Note content references section
    let referencesHtml = "";
    if (isGraphNode) {
      if (item.addressedByHtml) {
        referencesHtml += item.addressedByHtml;
      }
      if (item.parentReferencesHtml) {
        referencesHtml += item.parentReferencesHtml;
      }
    }

    if (referencesHtml) {
      parentReferencesEl.innerHTML = referencesHtml;
      linkifyReferences(parentReferencesEl);
      parentReferencesEl.classList.add("visible");
    } else {
      parentReferencesEl.innerHTML = "";
      parentReferencesEl.classList.remove("visible");
    }

    noteContentEl.innerHTML = renderMarkdown(item.content);
    linkifyReferences(noteContentEl);
    appEl.classList.add("pane-open");

    updateFilterEffects();

    addToHistory(id);

    if (zoomTo && isGraphNode) {
      const node = nodeById.get(id);
      const rect = graphPane.getBoundingClientRect();
      const k = 1.8;
      const isPortrait = window.matchMedia("(orientation: portrait)").matches;
      const paneOpen = appEl.classList.contains("pane-open");

      let centerX = rect.width / 2;
      let centerY = rect.height / 2;

      if (paneOpen) {
        if (isPortrait) {
          // Vertical orientation: center node at 1/4 from top (above the bottom pane)
          centerY = rect.height / 4;
        } else {
          // Horizontal orientation: center node at 3/4 from left (to the right of the side pane)
          centerX = (rect.width * 3) / 4;
        }
      }

      const tx = centerX - node.x * k;
      const ty = centerY - node.y * k;
      svg
        .transition()
        .duration(550)
        .call(zoom.transform, d3.zoomIdentity.translate(tx, ty).scale(k));
    }

    // Zoom out for solutions to show the whole graph
    if (zoomTo && !isGraphNode && solutionById.has(id)) {
      const rect = graphPane.getBoundingClientRect();
      const k = 0.25;
      const tx = rect.width / 2;
      const ty = rect.height / 2;
      svg
        .transition()
        .duration(550)
        .call(zoom.transform, d3.zoomIdentity.translate(tx, ty).scale(k));
    }
  }

  nodeSel.on("click", (event, d) => {
    event.stopPropagation();
    selectNode(d.id);
  });

  backButtonEl.addEventListener("click", navigateBack);
  forwardButtonEl.addEventListener("click", navigateForward);

  const handleWikilinkClick = (event) => {
    const a = event.target && event.target.closest ? event.target.closest("a.wikilink") : null;
    if (!a) return;
    event.preventDefault();
    event.stopPropagation();
    const targetId = a.getAttribute("data-note-id");
    if (!targetId) return;
    if (solutionById.has(targetId) || componentById.has(targetId)) {
      window.WorldviewView.navigate("solutions", targetId);
    } else {
      window.WorldviewView.navigate("problems", targetId);
    }
  };

  parentReferencesEl.addEventListener("click", handleWikilinkClick);
  noteContentEl.addEventListener("click", handleWikilinkClick);

  svg.on("click", () => {
    clearSelection();
  });

  const fuse = new Fuse(nodes, {
    keys: ["title"],
    includeScore: true,
    threshold: 0.38,
    ignoreLocation: true,
    minMatchCharLength: 2,
  });

  function setSearchResults(results) {
    searchResultsEl.innerHTML = "";
    results.slice(0, 20).forEach((r) => {
      const btn = document.createElement("button");
      btn.className = "searchResult";
      btn.type = "button";
      btn.textContent = r.item.title;
      btn.addEventListener("click", () => {
        searchResultsEl.innerHTML = "";
        updateClearButton();
        window.WorldviewView.navigate("problems", r.item.id);
      });
      searchResultsEl.appendChild(btn);
    });
  }

  const onSearch = debounce(() => {
    const q = (searchInput.value || "").trim();
    if (!q) {
      searchResultsEl.innerHTML = "";
      return;
    }
    setSearchResults(fuse.search(q));
  }, 80);

  const clearSearchBtn = document.getElementById('clearSearch');
  const updateClearButton = () => (clearSearchBtn.style.display = searchInput.value ? 'flex' : 'none');

  searchInput.addEventListener("input", () => {
    onSearch();
    updateClearButton();
  });
  clearSearchBtn.addEventListener('click', () => {
    searchInput.value = '';
    searchResultsEl.innerHTML = '';
    updateClearButton();
  });
  updateClearButton();

  window.addEventListener("worldview:navigate", (event) => {
    if (event.detail.view !== "problems") return;
    if (event.detail.id) selectNode(event.detail.id);
    else clearSelection();
  });
  const currentNavigation = window.WorldviewView.currentNavigation;
  if (currentNavigation.view === "problems" && currentNavigation.id) {
    selectNode(currentNavigation.id);
  }

  window.addEventListener("resize", debounce(() => {
    ({ width, height } = setSvgSize());
    computeLayout(nodes, links, roots, width, height, outbound);
    sim.force("x", d3.forceX((d) => d.tx).strength(0.22))
      .force("y", d3.forceY((d) => d.ty).strength(0.22));
    nodes.filter((n) => rootSet.has(n.id)).forEach((n) => {
      n.fx = n.tx;
      n.fy = n.ty;
    });
    sim.alpha(0.25).restart();
  }, 150));
}

main().catch((e) => {
  noteTitleEl.textContent = "Error";
  noteContentEl.textContent = String(e);
});
