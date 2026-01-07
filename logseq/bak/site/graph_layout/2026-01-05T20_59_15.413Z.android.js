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

  // Build subtree structure: for each root, identify its direct children (subtree roots)
  const subtreesByRoot = new Map(); // root -> [subtree root ids]
  const parentSubtreeRoot = new Map(); // node id -> subtree root id (for hierarchical positioning)

  for (const root of roots) {
    const directChildren = outbound[root] || [];
    subtreesByRoot.set(root, directChildren);
    
    // Mark direct children as subtree roots
    for (const child of directChildren) {
      parentSubtreeRoot.set(child, child);
    }
  }

  // For non-root, non-direct-child nodes, find their subtree root by traversing up the hierarchy
  for (const n of nodes) {
    if (parentSubtreeRoot.has(n.id)) continue; // Already a subtree root
    
    const nodeRoot = best.get(n.id)?.root;
    if (!nodeRoot) continue; // Orphan node
    
    // BFS backwards to find which direct child of the root this node belongs to
    const visited = new Set([n.id]);
    const queue = [n.id];
    let subtreeRoot = null;

    while (queue.length > 0) {
      const current = queue.shift();
      
      // Check if this node is a direct child of the main root
      if ((outbound[nodeRoot] || []).includes(current)) {
        subtreeRoot = current;
        break;
      }
      
      // Add parent nodes to queue (follow inbound links)
      const inbound_links = links.filter(l => l.target === current).map(l => l.source);
      for (const parent of inbound_links) {
        if (!visited.has(parent) && best.get(parent)?.root === nodeRoot) {
          visited.add(parent);
          queue.push(parent);
        }
      }
    }

    if (subtreeRoot) {
      parentSubtreeRoot.set(n.id, subtreeRoot);
    }
  }

  const rootAngleById = new Map(roots.map((r, i) => [r, (2 * Math.PI * i) / nRoots]));
  
  // Create subsector assignments for each root's subtrees
  const subtreeAnglesByRoot = new Map(); // root -> Map(subtreeRoot -> angle)
  for (const root of roots) {
    const subtrees = subtreesByRoot.get(root) || [];
    const nSubtrees = Math.max(1, subtrees.length);
    const rootAngle = rootAngleById.get(root) ?? 0;
    const subsectorWidth = sectorWidth / nSubtrees;
    
    const angleMap = new Map();
    subtrees.forEach((subtree, idx) => {
      const angle = rootAngle - sectorWidth / 2 + (idx + 0.5) * subsectorWidth;
      angleMap.set(subtree, angle);
    });
    
    // Root itself gets centered in its sector
    angleMap.set(root, rootAngle);
    subtreeAnglesByRoot.set(root, angleMap);
  }

  const groups = new Map(), orphans = [], centerNodes = [];

  for (const n of nodes) {
    // Special handling for README node - place it at the center
    if (n.id === "README") {
      centerNodes.push(n);
      continue;
    }

    const b = best.get(n.id);
    if (!b?.root || !Number.isFinite(b.dist)) {
      orphans.push(n);
    } else {
      const subtreeRoot = parentSubtreeRoot.get(n.id) || b.root;
      const key = `${b.root}::${subtreeRoot}::${b.dist}`;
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
    const [rootId, subtreeRootId, distStr] = key.split("::");
    const dist = Number(distStr);
    const subtreeAngles = subtreeAnglesByRoot.get(rootId) || new Map();
    const subtreeAngle = subtreeAngles.get(subtreeRootId) ?? rootAngleById.get(rootId) ?? 0;
    
    // Get the subsector width for this subtree
    const subtrees = subtreesByRoot.get(rootId) || [];
    const nSubtrees = Math.max(1, subtrees.length);
    const subsectorWidth = sectorWidth / nSubtrees;
    const span = subsectorWidth * 0.9;
    const start = subtreeAngle - span / 2;
    
    list.forEach((n, idx) => {
      const angle = start + (span * (idx + 0.5)) / list.length;
      const radius = innerRadius + dist * layerSpacing;
      positionNode(n, angle, radius, rootId, subtreeRootId, dist);
    });
  }

  roots.forEach((r) => {
    const n = nodeById.get(r);
    if (n) positionNode(n, rootAngleById.get(r) ?? 0, innerRadius, r, r, 0);
  });

  // Position README at the center
  centerNodes.forEach((n) => {
    n.tx = centerX;
    n.ty = centerY;
    n.assignedRoot = null;
    n.subtreeRoot = null;
    n.dist = 0;
  });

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
