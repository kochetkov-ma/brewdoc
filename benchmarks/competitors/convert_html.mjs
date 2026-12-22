// Convert one saved page with Defuddle: node convert_html.mjs PACKAGE_DIR PAGE.html [URL]
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

const [folder, page, url] = process.argv.slice(2);
// "defuddle/node" exists only as an ES module, so require() cannot load it.
const { Defuddle } = await import(pathToFileURL(`${folder}/node_modules/defuddle/dist/node.js`));
const { parseHTML } = createRequire(`${folder}/package.json`)("linkedom");
const { document } = parseHTML(readFileSync(page, "utf-8"));
const result = await Defuddle(document, url, { markdown: true, useAsync: false });
process.stdout.write(result.content || "");
