// Every link of the app must lead to a page that exists: hrefs in the frontend and the
// paths that the Python side sends (settings links, "open" links of jobs and messages).
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("..", import.meta.url));
const app = join(root, "src", "app");

function files(dir, accept) {
  return readdirSync(dir).flatMap((name) => {
    if (name === "node_modules" || name === "__tests__" || name === "__pycache__") return [];
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return files(path, accept);
    return accept(name) ? [path] : [];
  });
}

const routes = files(app, (name) => /^(page|route)\.tsx?$/.test(name)).map((path) => {
  const parts = relative(app, path).split(/[\\/]/).slice(0, -1).filter((part) => !/^\(.*\)$/.test(part));
  const pattern = parts.map((part) => (part.startsWith("[...") ? ".+" : part.startsWith("[") ? "[^/]+" : part.replace(/[.]/g, "\\.")));
  return new RegExp(`^/${pattern.join("/")}$`);
});

// href="…", href: "…", push("…"), replace("…"), redirect("…"), and return "…" of the small href helpers.
const inCode = /(?:href\s*[=:]\s*\{?\s*|(?:push|replace|redirect)\(\s*|\?\?\s*|return\s+)(["'`])(\/(?!\/|api\/)[^"'`\s]*)\1/g;
const inPython = /(?:href|settings|link|open|url)\w*["']?\s*[=:]\s*f?(["'])(\/(?!\/|api\/|studio\/)[^"'\s]*)\1/g;

function problems(path, pattern) {
  const text = readFileSync(path, "utf8");
  return [...text.matchAll(pattern)].flatMap((match) => {
    const target = match[2].replace(/\$\{[^}]*\}|\{[^}]*\}/g, "x").split(/[?#]/)[0].replace(/(.)\/$/, "$1");
    if (target === "" || routes.some((route) => route.test(target))) return [];
    const line = text.slice(0, match.index).split("\n").length;
    return [`${relative(join(root, ".."), path)}:${line}  ${match[2]}`];
  });
}

const found = [
  ...files(join(root, "src"), (name) => /\.tsx?$/.test(name) && !/\.test\.tsx?$/.test(name)).flatMap((path) => problems(path, inCode)),
  ...["app/studio", "app/controllers/studio"].flatMap((dir) =>
    files(join(root, "..", dir), (name) => name.endsWith(".py")).flatMap((path) => problems(path, inPython)),
  ),
];
if (found.length > 0) {
  console.error(`Links to pages that do not exist:\n${found.join("\n")}`);
  process.exit(1);
}
console.log(`All links lead to one of ${routes.length} routes.`);
