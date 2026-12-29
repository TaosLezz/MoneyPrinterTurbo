/** Lowercase, strip Vietnamese and other diacritics, map đ→d. Used for search matching. */
export function foldText(input: string): string {
  return input
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "d")
    .toLowerCase()
    .trim();
}

/** True when every word of the query appears in the haystack, ignoring diacritics. */
export function matchesQuery(haystack: string, query: string): boolean {
  const q = foldText(query);
  if (!q) return true;
  const h = foldText(haystack);
  return q.split(/\s+/).every((word) => h.includes(word));
}
