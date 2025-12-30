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
  const nodeById = new Map(nodes.map(n => [n.id, n]));
  
  const colorById = new Map();
  
  // Step 1: Root nodes get their palette colors
  for (const rootId of roots) {
    colorById.set(rootId, rootColorById.get(rootId));
  }
  
  // Step 2: Identify subtree root nodes
  const subtreeRoots = new Set();
  for (const n of nodes) {
    if (n.subtreeRoot && n.subtreeRoot !== n.id && !isRoot.has(n.subtreeRoot)) {
      subtreeRoots.add(n.subtreeRoot);
    }
  }
  
  // Shade subtree root nodes
  const subtreeRootList = Array.from(subtreeRoots).sort();
  for (const sr of subtreeRootList) {
    const node = nodeById.get(sr);
    const mainRootId = node?.assignedRoot;
    const baseColor = rootColorById.get(mainRootId) || "#666";
    
    // Create a shade of the parent root's color
    const i = subtreeRootList.indexOf(sr);
    const parsed = culori.parse(baseColor);
    const oklch = culori.converter("oklch")(parsed);
    const lightnessAdjust = (i % 3 - 1) * 0.12;
    const newL = Math.max(0.2, Math.min(0.95, oklch.l + lightnessAdjust));
    const shadedColor = culori.formatHex({ mode: "oklch", l: newL, c: oklch.c, h: oklch.h });
    
    colorById.set(sr, shadedColor);
  }
  
  // Step 3: All other nodes get colors mixed from their direct parents
  // Process in multiple passes to handle nodes whose parents haven't been colored yet
  let changedInPass = true;
  let passes = 0;
  const maxPasses = nodes.length; // Safety limit
  
  while (changedInPass && passes < maxPasses) {
    changedInPass = false;
    passes++;
    
    for (const n of nodes) {
      // Skip if already colored
      if (colorById.has(n.id)) {
        continue;
      }
      
      // Get direct parents
      const parentIds = (inbound[n.id] || []).filter(id => id !== n.id);
      
      if (parentIds.length === 0) {
        colorById.set(n.id, "#666");
        changedInPass = true;
      } else {
        // Only set color if all parents are already colored
        const allParentsColored = parentIds.every(id => colorById.has(id));
        if (allParentsColored) {
          const parentColors = parentIds.map(id => colorById.get(id) || "#666");
          const mixedColor = mixOklch(parentColors);
          colorById.set(n.id, mixedColor);
          changedInPass = true;
        }
      }
    }
  }
  
  // Final fallback passes: color any remaining nodes (e.g., those in cycles)
  // by mixing whatever parent colors are available. Repeat until no changes.
  let fallbackChanged = true;
  let fallbackPasses = 0;
  const maxFallbackPasses = nodes.length;
  
  while (fallbackChanged && fallbackPasses < maxFallbackPasses) {
    fallbackChanged = false;
    fallbackPasses++;
    
    for (const n of nodes) {
      if (colorById.has(n.id)) {
        continue;
      }
      
      const parentIds = (inbound[n.id] || []).filter(id => id !== n.id);
      const coloredParents = parentIds.filter(id => colorById.has(id));
      
      if (coloredParents.length > 0) {
        const parentColors = coloredParents.map(id => colorById.get(id));
        const mixedColor = mixOklch(parentColors);
        colorById.set(n.id, mixedColor);
        fallbackChanged = true;
      }
    }
  }
  
  // Final safety pass: color any truly uncolored nodes as grey
  for (const n of nodes) {
    if (!colorById.has(n.id)) {
      colorById.set(n.id, "#666");
    }
  }
  
  // Assign computed colors to nodes
  for (const n of nodes) {
    n.color = colorById.get(n.id) || "#666";
    n.rootColor = rootColorById.get(n.assignedRoot) || "#666";
  }
}
