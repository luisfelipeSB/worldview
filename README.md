# Worldview
A worldview open to anyone who would like to contribute to a collective understanding of the challenges and opportunities of modern complex societies. See https://luisfelipesb.github.io/proxima/.

- `pages` : Contains the markdown notes defining problems, solutions, and relationships between them. Problems influence other problems, and are addressed by solutions, each of which consists of a set of components. Primarily written with [Logseq](https://logseq.com/).
- `scripts` : Contains the script that parses the markdown notes, and generates the data structure used by the site to render the problem graph. Runs automatically on pushes to main thanks to `.github/workflows/deploy-pages.yml`.
- `site` : Contains the site files. Served by GitHub Pages.