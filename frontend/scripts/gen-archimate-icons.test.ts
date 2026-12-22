// @vitest-environment node
import fs from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, it, vi } from "vitest";
import { readDrawioAsset } from "./drawio-asset.mjs";

it("returns no asset for directories and missing files only", () => {
  expect(readDrawioAsset(import.meta.dirname)).toBeNull();
  expect(readDrawioAsset(join(import.meta.dirname, "missing-viewer.js"))).toBeNull();
  expect(readDrawioAsset(join(import.meta.filename, "missing"))).toBeNull();
  expect(() => readDrawioAsset("invalid\0name")).toThrow(
    expect.objectContaining({ code: "ERR_INVALID_ARG_VALUE" }),
  );
});

it("treats ENOTDIR as a missing asset even on platforms that report ENOENT", () => {
  const open = vi.spyOn(fs, "openSync").mockImplementationOnce(() => {
    throw Object.assign(new Error("Not a directory"), { code: "ENOTDIR" });
  });
  try {
    expect(readDrawioAsset(join(import.meta.filename, "missing"))).toBeNull();
  } finally {
    open.mockRestore();
  }
});

it("serves the file it inspected even if its path is replaced before the read", () => {
  const dir = fs.mkdtempSync(join(tmpdir(), "drawio-"));
  const file = join(dir, "viewer.js");
  const read = fs.readFileSync;
  const spy = vi.spyOn(fs, "readFileSync");
  try {
    fs.writeFileSync(file, "original");
    spy.mockImplementationOnce((source) => {
      fs.renameSync(file, join(dir, "old.js"));
      fs.writeFileSync(file, "replacement");
      return read(source);
    });
    expect(readDrawioAsset(file)?.toString()).toBe("original");
  } finally {
    spy.mockRestore();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
