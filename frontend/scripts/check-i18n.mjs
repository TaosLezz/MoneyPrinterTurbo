/**
 * Interface languages check (`pnpm check:i18n`).
 * Fails when
 *  1. a Vietnamese string literal or JSX text stands outside a messages file, or
 *  2. the `vi` and `en` tables of a `defineMessages` call differ in keys or `{placeholders}`.
 * The search for rule 1 goes by Vietnamese letters, so a word without any ("Xem") is not seen.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import ts from "typescript";

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const VIETNAMESE = /[ăâđêôơưàảãáạằẳẵắặầẩẫấậèẻẽéẹềểễếệìỉĩíịòỏõóọồổỗốộờởỡớợùủũúụừửữứựỳỷỹýỵ]/i;

/** Whole folders that are not checked for rule 1. */
const EXCEPT_FOLDERS = [
  ["src/app/design-system/", "internal showcase of the design system, not a screen of the app"],
];

/** Single texts that stay Vietnamese: [file, start of the text, reason]. */
const EXCEPT_TEXTS = [
  ["src/components/layout/topbar.tsx", "Tiếng Việt", "a language is named in itself"],
  ["src/features/voices/names.ts", "Xin chào", "sentence read aloud by a Vietnamese voice"],
  ["src/features/voices/names.ts", "Nữ", "value sent by a voice provider"],
  ["src/features/scripts/generate-panel.tsx", "Viết lại kịch bản", "instruction for the writer of a Vietnamese script"],
  ["src/features/trends/video-detail.tsx", "Tổng hợp", "genre value known to the server"],
];

/** Files whose Vietnamese carries its English next to it (`label` / `en`, enforced by the type). */
const BILINGUAL = [["src/components/layout/nav.ts", "navigation data with `en` and `hintEn` fields"]];

const isMessagesFile = (file) => /(^|\/)messages[^/]*\.ts$/.test(file);
const isTest = (file) => /(^|\/)__tests__\/|\.test\.tsx?$|\.d\.ts$/.test(file);
/** `export const metadata = { title }` of the route files: rendered on the server, in Vietnamese. */
const isRouteMetadata = (file, node) => {
  if (!/^src\/app\/(.*\/)?(page|layout|not-found)\.tsx$/.test(file)) return false;
  for (let at = node.parent; at; at = at.parent) {
    if (ts.isVariableDeclaration(at)) return at.name.getText() === "metadata";
  }
  return false;
};

const problems = [];
const report = (source, node, text) => {
  const { line } = source.getLineAndCharacterOfPosition(node.getStart(source));
  problems.push(`${source.fileName}:${line + 1}: ${text}`);
};

const files = fs
  .readdirSync(path.join(ROOT, "src"), { recursive: true })
  .map((name) => `src/${String(name).split(path.sep).join("/")}`)
  .filter((file) => /\.tsx?$/.test(file) && !isTest(file))
  .sort();

const propertyName = (property) => property.name?.getText().replace(/^["']|["']$/g, "") ?? "";
const placeholders = (node) => [...(node.getText().match(/(?<!\$)\{\w+\}/g) ?? [])].sort().join(" ");

function table(object) {
  const out = new Map();
  for (const property of object.properties) {
    if (ts.isPropertyAssignment(property)) out.set(propertyName(property), property.initializer);
    else out.set(property.getText(), property);
  }
  return out;
}

function compareTables(source, call) {
  const catalogue = call.arguments[0];
  if (!catalogue || !ts.isObjectLiteralExpression(catalogue)) return;
  const languages = table(catalogue);
  const vi = languages.get("vi");
  const en = languages.get("en");
  if (!vi || !en || !ts.isObjectLiteralExpression(vi) || !ts.isObjectLiteralExpression(en)) return;
  const a = table(vi);
  const b = table(en);
  for (const [key, value] of a) {
    const other = b.get(key);
    if (!other) report(source, value, `"${key}" has no English text`);
    else if (placeholders(value) !== placeholders(other)) {
      report(source, other, `"${key}" has placeholders [${placeholders(value)}] in vi and [${placeholders(other)}] in en`);
    }
  }
  for (const [key, value] of b) {
    if (!a.has(key)) report(source, value, `"${key}" has no Vietnamese text`);
  }
}

for (const file of files) {
  const source = ts.createSourceFile(file, fs.readFileSync(path.join(ROOT, file), "utf8"), ts.ScriptTarget.Latest, true);
  const texts =
    !isMessagesFile(file) &&
    !EXCEPT_FOLDERS.some(([folder]) => file.startsWith(folder)) &&
    !BILINGUAL.some(([name]) => name === file);
  const visit = (node) => {
    if (ts.isCallExpression(node) && node.expression.getText() === "defineMessages") {
      compareTables(source, node);
      return;
    }
    const isText =
      ts.isStringLiteralLike(node) ||
      ts.isJsxText(node) ||
      node.kind === ts.SyntaxKind.TemplateHead ||
      node.kind === ts.SyntaxKind.TemplateMiddle ||
      node.kind === ts.SyntaxKind.TemplateTail;
    if (texts && isText) {
      const text = node.text.normalize("NFC").trim();
      const excused =
        isRouteMetadata(file, node) || EXCEPT_TEXTS.some(([name, start]) => name === file && text.startsWith(start));
      if (VIETNAMESE.test(text) && !excused) report(source, node, `Vietnamese text outside messages: ${text}`);
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
}

if (problems.length > 0) {
  console.error(problems.join("\n"));
  console.error(`\ncheck-i18n: ${problems.length} problem(s).`);
  process.exit(1);
}
console.log(`check-i18n: ${files.length} files, no problems.`);
