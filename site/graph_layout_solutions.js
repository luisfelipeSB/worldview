function createSolutionGraphSimulation(nodes, links, width, height) {
  nodes.forEach((node) => {
    node.x = width / 2 + node.position.x;
    node.y = height / 2 + node.position.y;
  });

  return d3
    .forceSimulation(nodes)
    .force(
      "link",
      d3
        .forceLink(links)
        .id((node) => node.id)
        .distance(240)
        .strength(0.28)
    )
    .force("charge", d3.forceManyBody().strength(-60))
    .force("collide", d3.forceCollide(120).strength(1).iterations(4))
    .force("center", d3.forceCenter(width / 2, height / 2))
    .alpha(0.7)
    .alphaDecay(0.045);
}
