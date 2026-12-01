# Worldview
A worldview open to anyone who would like to contribute to a collective understanding of the challenges and opportunities of modern complex societies. See https://luisfelipesb.github.io/worldview/.

- `pages` : Contains the markdown notes defining problems, solutions, and relationships between them. Problems influence other problems, and are addressed by solutions, each of which consists of a set of components.
  - Topic bundles in `pages/problems` and `pages/solutions` can contain multiple records. Begin a bundle with `<!-- worldview:topic -->`, use `##` headings for record titles, and give each record one top-level `- Type: problem`, `- Type: solution`, or `- Type: component` field. The remaining Markdown uses the same relationship sections and `[[Note title]]` links as individual notes. The type field is removed from rendered content.
  - Solution bundles group related solutions and include each solution's component records alongside it. Define each component once; links can connect it to records in other bundles.
  - Bundle folders and filenames are for editing convenience only. Do not assign problem domains in the record; graph placement continues to be inferred from distance to the configured roots.
- `scripts` : Contains the script that parses the markdown notes, and generates the data structure used by the site to render the problem graph. Runs automatically on pushes to main.
- `site` : Contains the site files. Served by GitHub Pages.