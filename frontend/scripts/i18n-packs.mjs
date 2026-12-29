/**
 * Language packs (`pnpm i18n:packs`): `src/i18n/packs/<language>.json`, English text → translation.
 * Takes over the translations of the old interface (`webui/i18n`) where the English text is the
 * same, removes texts that the app no longer has, and lists what is missing.
 *
 *   node scripts/i18n-packs.mjs              update the packs and print the coverage
 *   node scripts/i18n-packs.mjs --check      change nothing; fail on wrong {placeholders} or stale texts
 *   node scripts/i18n-packs.mjs --todo de    print the English texts that have no German yet, as JSON
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import ts from "typescript";

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const PACKS = path.join(ROOT, "src", "i18n", "packs");
const OLD = path.join(ROOT, "..", "webui", "i18n");
const LANGUAGES = ["zh", "az", "ca", "de", "es", "fr", "id", "it", "ko", "pt", "ru", "tr"];

const texts = new Set();
const textOf = (node) => (ts.isStringLiteralLike(node) ? node.text : null);

function collect(file) {
  const source = ts.createSourceFile(file, fs.readFileSync(path.join(ROOT, file), "utf8"), ts.ScriptTarget.Latest, true);
  const visit = (node) => {
    if (ts.isPropertyAssignment(node)) {
      const name = node.name.getText(source);
      // The `en` table of defineMessages, and the `en`, `hintEn`, `lineEn` fields of navigation data.
      if (name === "en" && ts.isObjectLiteralExpression(node.initializer)) {
        for (const property of node.initializer.properties) {
          const text = ts.isPropertyAssignment(property) ? textOf(property.initializer) : null;
          if (text) texts.add(text);
        }
      } else if (["en", "hintEn", "lineEn"].includes(name)) {
        const text = textOf(node.initializer);
        if (text) texts.add(text);
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
}

fs.readdirSync(path.join(ROOT, "src"), { recursive: true })
  .map((name) => `src/${String(name).split(path.sep).join("/")}`)
  .filter((file) => /\.tsx?$/.test(file) && !/\.test\.|\.d\.ts$|__tests__/.test(file))
  .forEach(collect);

const read = (file) => (fs.existsSync(file) ? JSON.parse(fs.readFileSync(file, "utf8")) : {});
const slots = (text) => [...(text.match(/\{\w+\}/g) ?? [])].sort().join(" ");
const all = [...texts].sort();
const args = process.argv.slice(2);

if (args[0] === "--todo") {
  const pack = read(path.join(PACKS, `${args[1]}.json`));
  console.log(JSON.stringify(all.filter((text) => !pack[text]), null, 1));
  process.exit(0);
}

const check = args[0] === "--check";
const oldEnglish = read(path.join(OLD, "en.json")).Translation ?? {};
let wrong = 0;
for (const language of LANGUAGES) {
  const file = path.join(PACKS, `${language}.json`);
  const pack = read(file);
  const old = read(path.join(OLD, `${language}.json`)).Translation ?? {};
  const reuse = new Map(Object.entries(oldEnglish).map(([key, english]) => [english, old[key]]));
  const next = {};
  for (const english of all) {
    const translated = pack[english] || reuse.get(english);
    if (!translated) continue;
    if (slots(translated) !== slots(english)) {
      console.error(`${language}: wrong {placeholders}: ${english} → ${translated}`);
      wrong += 1;
      continue;
    }
    next[english] = translated;
  }
  const stale = Object.keys(pack).filter((english) => !texts.has(english));
  if (check && stale.length > 0) {
    console.error(`${language}: ${stale.length} texts the app no longer has. Run pnpm i18n:packs.`);
    wrong += 1;
  }
  if (!check) fs.writeFileSync(file, `${JSON.stringify(next, null, 1)}\n`);
  const count = Object.keys(check ? pack : next).length;
  console.log(`${language}  ${count} of ${all.length} (${Math.floor((100 * count) / all.length)} %)`);
}
process.exit(wrong > 0 ? 1 : 0);
