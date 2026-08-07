import { readFile, writeFile } from "node:fs/promises";

const json = await readFile("public/data/analysis.json", "utf8");
const data = JSON.parse(json);
await writeFile(
  "public/data/analysis-data.js",
  `window.FED_DATA=${JSON.stringify(data)};\n`,
  "utf8",
);

console.log(`Embedded ${data.statements.length} statements for direct local opening.`);
