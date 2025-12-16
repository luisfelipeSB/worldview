function mixOklch(colors) {
  const toOklch = culori.converter("oklch");
  const oklchs = colors
    .map((c) => {
      const parsed = culori.parse(c);
      return parsed ? toOklch(parsed) : null;
    })
    .filter((c) => c && Number.isFinite(c.l) && Number.isFinite(c.c));

  if (oklchs.length === 0) return "#888";

  let l = 0, c = 0, wSum = 0, x = 0, y = 0;
  for (const col of oklchs) {
    const w = Math.max(0.01, col.c);
    l += col.l * w;
    c += col.c * w;
    const hRad = ((col.h || 0) * Math.PI) / 180;
    x += Math.cos(hRad) * w;
    y += Math.sin(hRad) * w;
    wSum += w;
  }

  const h = (Math.atan2(y, x) * 180) / Math.PI;
  return culori.formatHex({ mode: "oklch", l: l / wSum, c: c / wSum, h: (h + 360) % 360 });
}

function computeColors(nodes, roots, inbound) {
  const palette = d3.schemeTableau10;
  const rootColorById = new Map(roots.map((r, i) => [r, palette[i % palette.length]]));
  const isRoot = new Set(roots);
  
  let prev = new Map(nodes.map((n) => [n.id, isRoot.has(n.id) ? rootColorById.get(n.id) : "#666"]));

  for (let it = 0; it < 24; it++) {
    const next = new Map(prev);
    for (const n of nodes) {
      if (!isRoot.has(n.id)) {
        const refs = (inbound[n.id] || []).filter((id) => id !== n.id);
        next.set(n.id, refs.length ? mixOklch(refs.map((id) => prev.get(id))) : "#666");
      }
    }
    prev = next;
  }

  for (const n of nodes) {
    n.color = prev.get(n.id) || "#666";
    n.rootColor = rootColorById.get(n.assignedRoot) || "#666";
  }
}
