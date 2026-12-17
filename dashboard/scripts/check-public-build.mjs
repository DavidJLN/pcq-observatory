// Vérifie, après `vite build`, que le site construit (dist/) ne contient rien de la console
// d'exploitation : ni sa page, ni son code. Lancé par `npm run build`, donc en local, en CI
// et avant chaque publication sur GitHub Pages.
//
// La console pilote Dagster, qui n'a pas d'authentification : elle ne doit jamais être
// publiée. Vite ne construit que index.html par défaut ; ce garde-fou échoue si un jour une
// option de construction ou un import l'y fait entrer.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

// fileURLToPath plutôt que `.pathname` : sous Windows, ce dernier donnerait « /C:/… ».
const DIST = fileURLToPath(new URL("../dist/", import.meta.url));

// Des marques que seul le code de la console contient.
const MARKERS = ["launchRun", "/dagster/graphql", "Console d'exploitation"];

function files(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) =>
    entry.isDirectory() ? files(join(dir, entry.name)) : [join(dir, entry.name)],
  );
}

const problems = [];
if (existsSync(join(DIST, "console.html"))) {
  problems.push("dist/console.html existe");
}
for (const file of files(DIST).filter((f) => /\.(html|js|css)$/.test(f))) {
  const text = readFileSync(file, "utf-8");
  for (const marker of MARKERS.filter((m) => text.includes(m))) {
    problems.push(`${file} contient « ${marker} »`);
  }
}

if (problems.length > 0) {
  console.error("La console d'exploitation est entrée dans le site publié :");
  for (const problem of problems) console.error(`- ${problem}`);
  process.exit(1);
}
console.log("Site construit sans la console d'exploitation.");
