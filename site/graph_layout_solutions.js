function createSolutionGraphSimulation(nodes, links, width, height) {
  const goldenAngle = Math.PI * (3 - Math.sqrt(5));
  nodes.forEach((node, index) => {
    const radius = 30 * Math.sqrt(index);
    const angle = index * goldenAngle;
    node.x = width / 2 + radius * Math.cos(angle);
    node.y = height / 2 + radius * Math.sin(angle);
  });

  return d3
    .forceSimulation(nodes)
    .force(
      "link",
      d3
        .forceLink(links)
        .id((node) => node.id)
        .distance(300)
        .strength(0.28)
    )
    .force("charge", d3.forceManyBody().strength(-60))
    .force("collide", d3.forceCollide(155).strength(1).iterations(4))
    .force("center", d3.forceCenter(width / 2, height / 2))
    .alpha(0.7)
    .alphaDecay(0.045);
}
