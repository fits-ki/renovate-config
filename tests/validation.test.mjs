import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const validator = process.env.RENOVATE_VALIDATOR;
assert.ok(validator, "Run inside the pinned Renovate npm exec environment");
const check = fileURLToPath(new URL("../scripts/validate-preset.mjs", import.meta.url));
const baseline = JSON.parse(
  readFileSync(new URL("../default.json", import.meta.url), "utf8"),
);

function validate(config) {
  const directory = mkdtempSync(join(tmpdir(), "renovate-preset-test-"));
  const file = join(directory, "default.json");
  try {
    writeFileSync(file, typeof config === "string" ? config : JSON.stringify(config));
    const result = spawnSync(process.execPath, [check, validator, file], {
      encoding: "utf8",
      timeout: 60_000,
    });
    assert.ifError(result.error);
    assert.equal(result.signal, null, result.stderr);
    return result;
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
}

test("the real baseline and its recursive built-in presets are valid", () => {
  const result = validate(baseline);
  assert.equal(result.status, 0, result.stdout + result.stderr);
  assert.match(result.stdout, /Resolved repository preset is valid/);
});

test("global-only options cannot hide in the repository preset", () => {
  const result = validate({ ...baseline, allowedCommands: ["echo"] });
  assert.equal(result.status, 1, result.stdout + result.stderr);
  assert.match(result.stdout + result.stderr, /global option/);
});

test("an additional missing preset fails even with all original extends retained", () => {
  const missing = "config:reviewProbeDefinitelyMissingPreset";
  const result = validate({
    ...baseline,
    extends: [...baseline.extends, missing],
  });
  assert.equal(result.status, 1, result.stdout + result.stderr);
  assert.match(result.stdout + result.stderr, /reviewProbeDefinitelyMissingPreset/);
});

test("top-level automerge cannot be enabled", () => {
  const result = validate({
    ...baseline,
    automerge: true,
  });
  assert.equal(result.status, 1, result.stdout + result.stderr);
  assert.match(result.stderr, /top-level automerge must remain false/);
});

test("0.x minor guard cannot precede automerge rules", () => {
  const zeroX = baseline.packageRules.find(
    (r) => r.matchCurrentVersion === "/^0\\./" && r.matchUpdateTypes?.includes("minor"),
  );
  const rest = baseline.packageRules.filter((r) => r !== zeroX);
  const result = validate({
    ...baseline,
    packageRules: [zeroX, ...rest],
  });
  assert.equal(result.status, 1, result.stdout + result.stderr);
  assert.match(result.stderr, /0\.x minor updates must appear after all automerge rules/);
});

test("major rule must keep automerge false and dashboard approval true", () => {
  const result = validate({
    ...baseline,
    packageRules: baseline.packageRules.map((r) =>
      r.matchUpdateTypes?.includes("major") ? { ...r, automerge: true } : r,
    ),
  });
  assert.equal(result.status, 1, result.stdout + result.stderr);
  assert.match(result.stderr, /major updates must require dashboard approval and keep automerge false/);
});

test("Sperrliste rules cannot precede automerge rules", () => {
  const docker = baseline.packageRules.find(
    (r) => r.matchManagers?.includes("dockerfile") && r.matchManagers?.includes("docker-compose"),
  );
  const rest = baseline.packageRules.filter((r) => r !== docker);
  const result = validate({
    ...baseline,
    packageRules: [docker, ...rest],
  });
  assert.equal(result.status, 1, result.stdout + result.stderr);
  assert.match(result.stderr, /dockerfile\/docker-compose Sperrliste must appear after all automerge rules/);
});

test("invalid JSON fails closed", () => {
  const result = validate("{invalid");
  assert.equal(result.status, 1, result.stdout + result.stderr);
  assert.match(result.stderr, /Preset validation failed/);
});

test("a non-object preset fails closed", () => {
  const result = validate("[]");
  assert.equal(result.status, 1, result.stdout + result.stderr);
  assert.match(result.stderr, /preset must be a JSON object/);
});
