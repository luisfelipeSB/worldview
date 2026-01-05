function computeLayout(nodes, links, roots, width, height, outbound) {
  const nRoots = Math.max(1, roots.length);
  const centerX = width / 2, centerY = height / 2;
  const innerRadius = 140, layerSpacing = 210;
  const sectorWidth = (2 * Math.PI) / nRoots;
  const nodeById = new Map(nodes.map((n) => [n.id, n]));
  const best = new Map();

  function bfs(rootId) {
    const dist = new Map([[rootId, 0]]);
    const q = [rootId];
    for (let qi = 0; qi < q.length; qi++) {
      const cur = q[qi], d0 = dist.get(cur);
      for (const n of outbound[cur] || []) {
        if (!dist.has(n)) {
          dist.set(n, d0 + 1);
          q.push(n);
        }
      }
    }
    return dist;
  }

  // BFS from each root to find distances
  const rootDists = new Map(roots.map((r) => [r, bfs(r)]));

  // For each node, find the closest root and distance
  for (const n of nodes) {
    let bestRoot = null, bestDist = Infinity;
    for (const r of roots) {
      const d = rootDists.get(r)?.get(n.id);
      if (typeof d === "number" && d < bestDist) {
        bestDist = d;
        bestRoot = r;
      }
    }
    best.set(n.id, { root: bestRoot, dist: bestRoot ? bestDist : Infinity });
  }

  // Build hierarchical ancestor paths: use precomputed paths from graph data
  const ancestorPathByNode = new Map();
  for (const n of nodes) {
    const path = n.ancestorPath || [n.id];
    ancestorPathByNode.set(n.id, path);
  }

  // Group nodes by their ancestor path (for sectorization at all levels)
  const groupsByPath = new Map();
  for (const n of nodes) {
    const path = ancestorPathByNode.get(n.id);
    if (!path) continue;
    
    const pathKey = path.join("::");
    if (!groupsByPath.has(pathKey)) {
      groupsByPath.set(pathKey, { path, nodes: [] });
    }
    groupsByPath.get(pathKey).nodes.push(n);
  }

  // Compute hierarchical sector assignments based on ancestor paths
  const sectorByPath = new Map();

  function assignSectors(parentPathStr, parentDepth, parentSector, parentWidth) {
    const childPaths = Array.from(groupsByPath.keys()).filter(pathKey => {
      const pathParts = pathKey.split("::");
      return pathParts.length === parentDepth + 2 &&
             pathParts.slice(0, parentDepth + 1).join("::") === parentPathStr;
    });

    if (childPaths.length === 0) return;

    const nChildren = childPaths.length;
    const childWidth = parentWidth / nChildren;
    const startAngle = parentSector - parentWidth / 2;

    childPaths.sort().forEach((pathKey, idx) => {
      const childStart = startAngle + (idx * childWidth);
      const childCenter = childStart + childWidth / 2;
      sectorByPath.set(pathKey, { start: childStart, center: childCenter, width: childWidth });

      // Recursively assign sectors to children
      assignSectors(pathKey, parentDepth + 1, childCenter, childWidth);
    });
  }

  // Start with root sectors
  roots.forEach((root, idx) => {
    const rootStart = (2 * Math.PI * idx) / nRoots;
    const rootCenter = rootStart + sectorWidth / 2;
    sectorByPath.set(root, { start: rootStart, center: rootCenter, width: sectorWidth });
  });

  // Assign sectors recursively for all hierarchy levels
  roots.forEach(root => {
    assignSectors(root, 0, sectorByPath.get(root).center, sectorWidth);
  });

  const groups = new Map(), orphans = [], centerNodes = [];

  for (const n of nodes) {
    // Special handling for README node
    if (n.id === "README") {
      centerNodes.push(n);
      continue;
    }

    const b = best.get(n.id);
    if (!b?.root || !Number.isFinite(b.dist)) {
      orphans.push(n);
    } else {
      const pathKey = ancestorPathByNode.get(n.id)?.join("::") || b.root;
      const key = `${pathKey}::${b.dist}`;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(n);
    }
  }

  const positionNode = (n, angle, radius, assignedRoot, subtreeRoot, dist) => {
    n.tx = centerX + radius * Math.cos(angle);
    n.ty = centerY + radius * Math.sin(angle);
    n.assignedRoot = assignedRoot;
    n.subtreeRoot = subtreeRoot;
    n.dist = dist;
  };

  for (const [key, list] of groups.entries()) {
    list.sort((a, b) => a.id.localeCompare(b.id));
    const parts = key.split("::");
    const dist = Number(parts[parts.length - 1]);
    const pathKey = parts.slice(0, -1).join("::");
    
    const sector = sectorByPath.get(pathKey);
    if (!sector) continue;

    const sectorAngle = sector.center;
    const sectorSpan = sector.width * 0.9;
    const sectorStart = sectorAngle - sectorSpan / 2;

    list.forEach((n, idx) => {
      const angle = sectorStart + (sectorSpan * (idx + 0.5)) / list.length;
      const radius = innerRadius + dist * layerSpacing;
      const root = best.get(n.id).root;
      const subtreeRoot = ancestorPathByNode.get(n.id)?.[1] || root;
      positionNode(n, angle, radius, root, subtreeRoot, dist);
    });
  }

  // Position roots
  roots.forEach((r) => {
    const n = nodeById.get(r);
    if (n) {
      const sector = sectorByPath.get(r);
      positionNode(n, sector.center, innerRadius, r, r, 0);
    }
  });

  // Position README at center
  centerNodes.forEach((n) => {
    n.tx = centerX;
    n.ty = centerY;
    n.assignedRoot = null;
    n.subtreeRoot = null;
    n.dist = 0;
  });

  // Position orphans
  orphans.sort((a, b) => a.id.localeCompare(b.id));
  const orphanRadius = innerRadius + layerSpacing * 3;
  orphans.forEach((n, idx) => {
    const angle = (2 * Math.PI * (idx + 0.5)) / Math.max(1, orphans.length);
    positionNode(n, angle, orphanRadius, null, null, Infinity);
  });

  for (const n of nodes) {
    if (!Number.isFinite(n.tx)) n.tx = centerX;
    if (!Number.isFinite(n.ty)) n.ty = centerY;
  }

  return { centerX, centerY, innerRadius };
}
