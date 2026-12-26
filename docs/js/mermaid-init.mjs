// SPDX-License-Identifier: MPL-2.0
// Draws the ```mermaid blocks of the docs site as diagrams (GitHub draws them itself). mermaid.js comes from
// the jsDelivr CDN, pinned to major version 11; without it the blocks stay readable as text.
import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";

for (const code of document.querySelectorAll("pre > code.language-mermaid")) {
  const div = document.createElement("div");
  div.className = "mermaid";
  div.textContent = code.textContent;
  code.parentElement.replaceWith(div);
}
mermaid.initialize({ startOnLoad: false, theme: "neutral", securityLevel: "strict" });
await mermaid.run();
