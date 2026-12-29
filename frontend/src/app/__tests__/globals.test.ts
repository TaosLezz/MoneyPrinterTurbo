import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const css = readFileSync(resolve(process.cwd(), "src/app/globals.css"), "utf8");

describe("globals.css tokens", () => {
  it("gives accent text its own token in both themes", () => {
    expect(css).toMatch(/--accent-text:\s*#a78bfa/);
    expect(css).toMatch(/--accent-text:\s*#6d28d9/);
    expect(css).toMatch(/\.text-accent\s*\{\s*color:\s*var\(--accent-text\)/);
  });

  it("keeps fills on the accent colour", () => {
    expect(css).toMatch(/--color-accent:\s*var\(--accent\)/);
  });

  it("sets 40 px touch targets for phones and coarse pointers", () => {
    expect(css).toMatch(/@media \(pointer: coarse\), \(max-width: 639px\)/);
    expect(css).toMatch(/min-height:\s*2\.5rem/);
  });
});
