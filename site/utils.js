function debounce(fn, ms) {
  let t;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), ms);
  };
}

function createNodeDrag(simulation) {
  const dragDistance = 5;
  let activeDrags = 0;
  return d3.drag()
    .clickDistance(dragDistance)
    .on("start", function (event, node) {
      const element = this;
      const pointer = (e) => e.sourceEvent.changedTouches
        ? Array.from(e.sourceEvent.changedTouches).find((touch) => touch.identifier === e.identifier)
        : e.sourceEvent;
      const start = pointer(event);
      const startX = start.clientX, startY = start.clientY;
      let dragging = false;
      event.on("drag", (e) => {
        if (!dragging) {
          const current = pointer(e);
          if (Math.hypot(current.clientX - startX, current.clientY - startY) <= dragDistance) return;
          dragging = true;
          element.classList.add("dragging");
          if (activeDrags++ === 0) simulation.alphaTarget(0.2).restart();
        }
        node.fx = e.x;
        node.fy = e.y;
      }).on("end", () => {
        if (dragging) {
          element.classList.remove("dragging");
          if (--activeDrags === 0) simulation.alphaTarget(0);
        }
      });
    });
}

function wrapText(textSelection, width) {
  textSelection.each(function () {
    const text = d3.select(this);
    const words = (text.text() || "").split(/\s+/).filter(Boolean);

    text.text(null);

    let line = [];
    let lineNumber = 0;
    const lineHeight = 1.15;
    const x = text.attr("x");
    const y = text.attr("y");

    let tspan = text
      .append("tspan")
      .attr("x", x)
      .attr("y", y)
      .attr("dy", "0em");

    for (const word of words) {
      line.push(word);
      tspan.text(line.join(" "));

      if (tspan.node().getComputedTextLength() > width && line.length > 1) {
        line.pop();
        tspan.text(line.join(" "));
        line = [word];

        tspan = text
          .append("tspan")
          .attr("x", x)
          .attr("y", y)
          .attr("dy", `${++lineNumber * lineHeight}em`)
          .text(word);
      }
    }
  });
}

function renderMarkdown(md) {
  try {
    return marked.parse(md);
  } catch {
    const pre = document.createElement("pre");
    pre.textContent = md;
    return pre.outerHTML;
  }
}

function linkifyReferences(containerEl) {
  if (!containerEl) return;
  
  const walker = document.createTreeWalker(containerEl, NodeFilter.SHOW_TEXT);
  const textNodes = [];
  for (let cur = walker.nextNode(); cur; cur = walker.nextNode()) textNodes.push(cur);

  const re = /\[\[([^\]]+?)\]\]/g;
  for (const textNode of textNodes) {
    const parentEl = textNode.parentElement;
    if (!parentEl || parentEl.closest("pre, code, a")) continue;

    const raw = textNode.nodeValue || "";
    re.lastIndex = 0;
    if (!re.test(raw)) continue;

    const frag = document.createDocumentFragment();
    let last = 0;
    re.lastIndex = 0;
    for (let m = re.exec(raw); m; m = re.exec(raw)) {
      if (last < m.index) frag.appendChild(document.createTextNode(raw.slice(last, m.index)));
      
      const label = m[1].trim();
      const a = document.createElement("a");
      a.className = "wikilink";
      a.href = "#";
      a.textContent = label;
      a.setAttribute("data-note-id", label.toLowerCase().endsWith(".md") ? label.slice(0, -3) : label);
      frag.appendChild(a);
      
      last = m.index + m[0].length;
    }

    if (last < raw.length) frag.appendChild(document.createTextNode(raw.slice(last)));
    textNode.replaceWith(frag);
  }
}

function isEventOnNode(sourceEvent) {
  try {
    return sourceEvent?.target?.closest?.(".node") ? true : false;
  } catch {
    return false;
  }
}
