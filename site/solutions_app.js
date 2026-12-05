const SOLUTIONS_GRAPH_URL = "data/solutions_graph.json";

const solutionSvg = d3.select("#solutionGraph");
const solutionGraphPane = document.getElementById("graphPane");
const solutionAppEl = document.getElementById("app");
const solutionNoteTitleEl = document.getElementById("noteTitle");
const solutionNoteContentEl = document.getElementById("noteContent");
const solutionParentReferencesEl = document.getElementById("parentReferences");
const solutionNavigationControlsEl = document.getElementById("navigationControls");
const solutionBackButtonEl = document.getElementById("backButton");
const solutionForwardButtonEl = document.getElementById("forwardButton");

async function mainSolutions() {
  const response = await fetch(SOLUTIONS_GRAPH_URL, { cache: "no-store" });
  if (!response.ok) throw new Error(`Failed to load ${SOLUTIONS_GRAPH_URL}`);
  const graph = await response.json();

  const solutionSets = graph.solutionSets.map((set) => ({ ...set }));
  const links = graph.links.map((link) => ({ ...link }));
  const setById = new Map(solutionSets.map((set) => [set.id, set]));
  const proposalById = new Map(graph.proposals.map((proposal) => [proposal.id, proposal]));
  const recordById = new Map([...setById, ...proposalById]);

  let width = solutionGraphPane.clientWidth;
  let height = solutionGraphPane.clientHeight;
  solutionSvg.attr("viewBox", `0 0 ${width} ${height}`);

  const root = solutionSvg.append("g").attr("class", "solution-graph");
  const zoom = d3
    .zoom()
    .scaleExtent([0.05, 4])
    .filter((event) => {
      if (event.type === "wheel") return true;
      return !event.target.closest?.(".solution-node");
    })
    .on("zoom", (event) => root.attr("transform", event.transform));
  solutionSvg.call(zoom);

  const defs = solutionSvg.append("defs");
  defs
    .append("marker")
    .attr("id", "solution-arrow")
    .attr("viewBox", "0 -5 10 10")
    .attr("refX", 9)
    .attr("refY", 0)
    .attr("markerWidth", 7)
    .attr("markerHeight", 7)
    .attr("orient", "auto")
    .append("path")
    .attr("d", "M0,-5L10,0L0,5")
    .attr("fill", "context-stroke")
    .attr("stroke", "none");

  const linksByPair = new Map();
  for (const link of links) {
    const first = link.source < link.target ? link.source : link.target;
    const second = link.source < link.target ? link.target : link.source;
    const key = `${first}\0${second}`;
    if (!linksByPair.has(key)) linksByPair.set(key, []);
    linksByPair.get(key).push(link);
  }
  for (const pairLinks of linksByPair.values()) {
    pairLinks.sort((a, b) => a.type.localeCompare(b.type));
    pairLinks.forEach((link, index) => {
      const direction = link.source < link.target ? 1 : -1;
      link.curveOffset =
        (index - (pairLinks.length - 1) / 2) * 34 * direction;
    });
  }

  root
    .append("g")
    .attr("class", "solution-links")
    .selectAll("path")
    .data(links)
    .join("path")
    .attr("class", (link) => `solution-link ${link.type}`)
    .attr("marker-end", "url(#solution-arrow)")
    .append("title")
    .text((link) => `${link.type.replaceAll("_", " ")}: ${link.proposals.join(", ")}`);

  const linkPaths = root.selectAll(".solution-link");

  const nodeSelection = root
    .append("g")
    .attr("class", "solution-nodes")
    .selectAll("g")
    .data(solutionSets)
    .join("g")
    .attr("class", "solution-node");

  nodeSelection
    .append("rect")
    .attr("class", "solution-card")
    .attr("x", -70)
    .attr("y", -74)
    .attr("width", 140)
    .attr("height", 156)
    .attr("rx", 12);

  nodeSelection
    .append("rect")
    .attr("class", "solution-hit-area")
    .attr("x", -70)
    .attr("y", -74)
    .attr("width", 140)
    .attr("height", 156);

  nodeSelection
    .append("image")
    .attr("class", "solution-art")
    .attr("href", (set) => set.asset)
    .attr("x", -58)
    .attr("y", -65)
    .attr("width", 116)
    .attr("height", 110)
    .attr("preserveAspectRatio", "xMidYMid meet");

  const nodeLabels = nodeSelection
    .append("text")
    .attr("class", "solution-label")
    .attr("text-anchor", "middle")
    .attr("x", 0)
    .attr("y", 57)
    .text((set) => set.title);
  wrapText(nodeLabels, 124);
  nodeSelection.append("title").text((set) => set.title);

  const simulation = createSolutionGraphSimulation(
    solutionSets,
    links,
    width,
    height
  );

  let selectedId = null;
  let selectedSetId = null;
  const history = [];
  let historyIndex = -1;
  let isNavigating = false;

  function updateNavigationControls() {
    solutionBackButtonEl.disabled = historyIndex <= 0;
    solutionForwardButtonEl.disabled = historyIndex >= history.length - 1;
    solutionNavigationControlsEl.classList.toggle("visible", history.length > 0);
  }

  function addToHistory(id) {
    if (isNavigating) return;
    if (history[historyIndex] === id) return;
    history.splice(historyIndex + 1);
    history.push(id);
    historyIndex = history.length - 1;
    updateNavigationControls();
  }

  function clearSelection() {
    selectedId = null;
    selectedSetId = null;
    history.length = 0;
    historyIndex = -1;
    nodeSelection.classed("selected", false).classed("dim", false);
    linkPaths.classed("active", false).classed("dim", false);
    solutionNoteTitleEl.textContent = "Select a node";
    solutionNoteContentEl.innerHTML = "";
    solutionParentReferencesEl.innerHTML = "";
    solutionParentReferencesEl.classList.remove("visible");
    solutionAppEl.classList.remove("pane-open");
    updateNavigationControls();
    fitGraph();
  }

  function curvePath(link) {
    const source = link.source;
    const target = link.target;
    const dx = target.x - source.x;
    const dy = target.y - source.y;
    const distance = Math.hypot(dx, dy) || 1;
    const unitX = dx / distance;
    const unitY = dy / distance;
    const startX = source.x + unitX * 86;
    const startY = source.y + unitY * 86;
    const endX = target.x - unitX * 86;
    const endY = target.y - unitY * 86;
    const midpointX = (startX + endX) / 2;
    const midpointY = (startY + endY) / 2;
    const controlX = midpointX - unitY * link.curveOffset;
    const controlY = midpointY + unitX * link.curveOffset;
    return `M${startX},${startY} Q${controlX},${controlY} ${endX},${endY}`;
  }

  function fitGraph() {
    if (selectedId) return;
    const bounds = {
      minX: d3.min(solutionSets, (node) => node.x - 80),
      maxX: d3.max(solutionSets, (node) => node.x + 80),
      minY: d3.min(solutionSets, (node) => node.y - 90),
      maxY: d3.max(solutionSets, (node) => node.y + 90),
    };
    const graphWidth = Math.max(1, bounds.maxX - bounds.minX);
    const graphHeight = Math.max(1, bounds.maxY - bounds.minY);
    const scale = Math.max(
      0.05,
      Math.min(1.15, (width - 56) / graphWidth, (height - 72) / graphHeight)
    );
    const centerX = (bounds.minX + bounds.maxX) / 2;
    const centerY = (bounds.minY + bounds.maxY) / 2;
    const transform = d3.zoomIdentity
      .translate(width / 2 - centerX * scale, height / 2 - centerY * scale)
      .scale(scale);
    solutionSvg.transition().duration(450).call(zoom.transform, transform);
  }

  function zoomToSet(setId) {
    const node = setById.get(setId);
    if (!node) return;
    const k = 1.65;
    const centerX = width * (window.matchMedia("(orientation: portrait)").matches ? 0.5 : 0.75);
    const centerY = height * (window.matchMedia("(orientation: portrait)").matches ? 0.25 : 0.5);
    const transform = d3.zoomIdentity
      .translate(centerX - node.x * k, centerY - node.y * k)
      .scale(k);
    solutionSvg.transition().duration(550).call(zoom.transform, transform);
  }

  function selectRecord(id, { addHistoryEntry = true } = {}) {
    const record = recordById.get(id);
    if (!record) return;
    selectedId = id;
    selectedSetId = record.solutionSetId || record.id;

    nodeSelection
      .classed("selected", (set) => set.id === selectedSetId)
      .classed("dim", (set) => set.id !== selectedSetId);
    linkPaths
      .classed("active", (link) => {
        const sourceId = link.source.id || link.source;
        const targetId = link.target.id || link.target;
        return sourceId === selectedSetId || targetId === selectedSetId;
      })
      .classed("dim", (link) => {
        const sourceId = link.source.id || link.source;
        const targetId = link.target.id || link.target;
        return sourceId !== selectedSetId && targetId !== selectedSetId;
      });

    solutionNoteTitleEl.textContent = record.title;
    solutionParentReferencesEl.innerHTML = "";
    solutionParentReferencesEl.classList.remove("visible");
    solutionNoteContentEl.innerHTML = renderMarkdown(record.content);
    linkifyReferences(solutionNoteContentEl);
    solutionAppEl.classList.add("pane-open");
    if (addHistoryEntry) addToHistory(id);
    zoomToSet(selectedSetId);
  }

  nodeSelection
    .on("click", (event, set) => {
      event.stopPropagation();
      selectRecord(set.id);
    })
    .call(
      d3
        .drag()
        .on("start", (event, node) => {
          if (!event.active) simulation.alphaTarget(0.2).restart();
          node.fx = node.x;
          node.fy = node.y;
        })
        .on("drag", (event, node) => {
          node.fx = event.x;
          node.fy = event.y;
        })
        .on("end", (event, node) => {
          if (!event.active) simulation.alphaTarget(0);
          node.fx = null;
          node.fy = null;
        })
    );

  function updateGraph() {
    linkPaths.attr("d", curvePath);
    nodeSelection.attr("transform", (node) => `translate(${node.x},${node.y})`);
  }

  simulation.on("tick", updateGraph);
  simulation.stop().tick(200);
  updateGraph();
  fitGraph();

  function navigateBack() {
    if (historyIndex <= 0) return;
    historyIndex--;
    isNavigating = true;
    selectRecord(history[historyIndex], { addHistoryEntry: false });
    isNavigating = false;
    updateNavigationControls();
  }

  function navigateForward() {
    if (historyIndex >= history.length - 1) return;
    historyIndex++;
    isNavigating = true;
    selectRecord(history[historyIndex], { addHistoryEntry: false });
    isNavigating = false;
    updateNavigationControls();
  }

  solutionBackButtonEl.addEventListener("click", () => {
    if (window.WorldviewView.activeView === "solutions") navigateBack();
  });
  solutionForwardButtonEl.addEventListener("click", () => {
    if (window.WorldviewView.activeView === "solutions") navigateForward();
  });
  solutionSvg.on("click", (event) => {
    if (event.target === solutionSvg.node()) clearSelection();
  });

  const handleSolutionLinkClick = (event) => {
    const anchor = event.target.closest?.("a.wikilink");
    if (!anchor) return;
    event.preventDefault();
    event.stopPropagation();
    const targetId = anchor.getAttribute("data-note-id");
    if (!targetId) return;
    if (recordById.has(targetId)) {
      window.WorldviewView.navigate("solutions", targetId);
    } else {
      window.WorldviewView.navigate("problems", targetId);
    }
  };
  solutionNoteContentEl.addEventListener("click", handleSolutionLinkClick);
  solutionParentReferencesEl.addEventListener("click", handleSolutionLinkClick);

  window.addEventListener("worldview:navigate", (event) => {
    if (event.detail.view !== "solutions") return;
    if (event.detail.id) selectRecord(event.detail.id);
    else clearSelection();
  });
  const currentNavigation = window.WorldviewView.currentNavigation;
  if (currentNavigation.view === "solutions" && currentNavigation.id) {
    selectRecord(currentNavigation.id);
  }

  window.addEventListener(
    "resize",
    debounce(() => {
      width = solutionGraphPane.clientWidth;
      height = solutionGraphPane.clientHeight;
      solutionSvg.attr("viewBox", `0 0 ${width} ${height}`);
      simulation.force("center", d3.forceCenter(width / 2, height / 2));
      simulation.stop().alpha(0.25).tick(160);
      updateGraph();
      if (selectedSetId) zoomToSet(selectedSetId);
      else fitGraph();
    }, 150)
  );
}

mainSolutions().catch((error) => {
  console.error(error);
  if (window.WorldviewView.activeView === "solutions") {
    solutionNoteTitleEl.textContent = "Error";
    solutionNoteContentEl.textContent = String(error);
  }
});
