// `lint:biome` names the root config files one by one (npm does not expand a
// glob on Windows), so a new root `.ts` file would be skipped without a word.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const root = join(__dirname, "..");

describe("lint:biome", () => {
  it("lints every .ts file at the root of frontend/", () => {
    const pkg = JSON.parse(readFileSync(join(root, "package.json"), "utf8"));
    const args: string[] = pkg.scripts["lint:biome"].split(/\s+/);
    const rootTs = readdirSync(root).filter((f) => f.endsWith(".ts"));
    expect(rootTs.length).toBeGreaterThan(0);
    for (const file of rootTs) expect(args).toContain(file);
  });
});
