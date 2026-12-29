import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    // Build and dev-server outputs: `.next-<port>`, `.next-build`, and the like.
    ".next*/**",
    "out/**",
    "playwright-report/**",
    "test-results/**",
    "build/**",
    "next-env.d.ts",
  ]),
]);

export default eslintConfig;
