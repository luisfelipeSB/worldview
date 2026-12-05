# Worldview
Let's rebuild the world together. Where should we start?
Foreword.

# Worldview
A worldview open to anyone who would like to contribute to a collective understanding of the challenges and opportunities of modern complex societies. See https://luisfelipesb.github.io/worldview/.

- `pages` : Contains the markdown notes defining problems, solutions, and relationships between them. Problems influence other problems, and are addressed by solutions, each of which consists of a set of components.
  - Markdown files in `pages/problems` and `pages/solutions` are topic bundles and can contain multiple records. In `pages/problems`, use `##` headings for problem records. In `pages/solutions`, use `##` headings for solutions and `###` headings for their components. Record types are inferred from the folder and heading hierarchy; no type field or marker is needed. The remaining Markdown uses the same relationship sections and `[[Note title]]` links as individual notes.
  - Solution bundles group related solutions and include each solution's component records alongside it. Define each component once; links can connect it to records in other bundles.
  - The `problems` and `solutions` folders indicate record type, but bundle filenames and grouping do not assign problem domains. Graph placement continues to be inferred from distance to the configured roots.
- `scripts` : Contains the scripts that parse the markdown notes and generate separate problem and solution graph data. Both run automatically on pushes to main.
- `site` : Contains the site files. The solution relationship graph is the default view; use the view toggle to switch to the problem influence graph. Links in notes navigate between the views.
