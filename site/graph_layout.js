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

  const rootDists = new Map(roots.map((r) => [r, bfs(r)]));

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

  const rootAngleById = new Map(roots.map((r, i) => [r, (2 * Math.PI * i) / nRoots]));
  const groups = new Map(), orphans = [];

  for (const n of nodes) {
    const b = best.get(n.id);
    if (!b?.root || !Number.isFinite(b.dist)) {
      orphans.push(n);
    } else {
      const key = `${b.root}::${b.dist}`;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(n);
    }
  }

  const positionNode = (n, angle, radius, assignedRoot, dist) => {
    n.tx = centerX + radius * Math.cos(angle);
    n.ty = centerY + radius * Math.sin(angle);
    n.assignedRoot = assignedRoot;
    n.dist = dist;
  };

  for (const [key, list] of groups.entries()) {
    list.sort((a, b) => a.id.localeCompare(b.id));
    const [rootId, distStr] = key.split("::");
    const dist = Number(distStr);
    const rootAngle = rootAngleById.get(rootId) ?? 0;
    const span = sectorWidth * 0.9, start = rootAngle - span / 2;
    list.forEach((n, idx) => {
      const angle = start + (span * (idx + 0.5)) / list.length;
      const radius = innerRadius + dist * layerSpacing;
      positionNode(n, angle, radius, rootId, dist);
    });
  }

  roots.forEach((r) => {
    const n = nodeById.get(r);
    if (n) positionNode(n, rootAngleById.get(r) ?? 0, innerRadius, r, 0);
  });

  orphans.sort((a, b) => a.id.localeCompare(b.id));
  const orphanRadius = innerRadius + layerSpacing * 3;
  orphans.forEach((n, idx) => {
    const angle = (2 * Math.PI * (idx + 0.5)) / Math.max(1, orphans.length);
    positionNode(n, angle, orphanRadius, null, Infinity);
  });

  for (const n of nodes) {
    if (!Number.isFinite(n.tx)) n.tx = centerX;
    if (!Number.isFinite(n.ty)) n.ty = centerY;
  }

  return { centerX, centerY, innerRadius };
}
