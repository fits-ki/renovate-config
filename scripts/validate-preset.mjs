import { spawnSync } from "node:child_process";
import { readFileSync, realpathSync } from "node:fs";
import { dirname, join } from "node:path";
import { pathToFileURL } from "node:url";

function requireSafeAutomerge(config) {
  if (config.automerge !== false) {
    throw new Error("top-level automerge must remain false after preset resolution");
  }
  const rules = Array.isArray(config.packageRules) ? config.packageRules : [];
  const guards = [
    {
      label: "0.x minor updates",
      predicate: (r) =>
        r.matchCurrentVersion === "/^0\\./" &&
        Array.isArray(r.matchUpdateTypes) &&
        r.matchUpdateTypes.includes("minor"),
    },
    {
      label: "dockerfile/docker-compose Sperrliste",
      predicate: (r) =>
        Array.isArray(r.matchManagers) &&
        r.matchManagers.includes("dockerfile") &&
        r.matchManagers.includes("docker-compose"),
    },
    {
      label: "blocked packages Sperrliste",
      predicate: (r) =>
        Array.isArray(r.matchPackageNames) &&
        r.matchPackageNames.includes("typescript"),
    },
    {
      label: "major updates",
      predicate: (r) => Array.isArray(r.matchUpdateTypes) && r.matchUpdateTypes.includes("major"),
    },
  ];

  const guardIndices = guards.map(({ label, predicate }) => {
    const index = rules.findLastIndex(predicate);
    const rule = index === -1 ? null : rules[index];
    if (!rule || rule.automerge !== false || rule.dependencyDashboardApproval !== true) {
      throw new Error(`${label} must require dashboard approval and keep automerge false`);
    }
    return { label, index };
  });

  const lastAutomergeIndex = rules.findLastIndex((r) => r.automerge === true);
  for (const { label, index } of guardIndices) {
    if (index <= lastAutomergeIndex) {
      throw new Error(`${label} must appear after all automerge rules`);
    }
  }
}

try {
  const [executable, file] = process.argv.slice(2);
  if (!executable || !file || process.argv.length !== 4) {
    throw new Error("Usage: node scripts/validate-preset.mjs <validator-executable> <config-file>");
  }
  const validator = realpathSync(executable);
  const raw = JSON.parse(readFileSync(file, "utf8"));
  if (raw === null || Array.isArray(raw) || typeof raw !== "object") {
    throw new Error("The preset must be a JSON object");
  }

  const result = spawnSync(
    process.execPath,
    [validator, "--strict", "--no-global", file],
    { stdio: "inherit", timeout: 60_000 },
  );
  if (result.error) throw result.error;
  if (result.status !== 0) {
    throw new Error("Strict repository configuration validation failed");
  }

  // Use the resolver from the same pinned npm package, not another installation.
  const load = (file) => import(pathToFileURL(join(dirname(validator), file)).href);
  const [{ init }, { resolveConfigPresets }, { massageConfig }, { validateConfig }] =
    await Promise.all([
      load("logger/index.js"),
      load("config/presets/index.js"),
      load("config/massage.js"),
      load("config/validation.js"),
    ]);
  await init();
  const { config } = await resolveConfigPresets(massageConfig(raw));
  const { errors, warnings } = await validateConfig("repo", config);
  if (errors.length || warnings.length) {
    throw new Error(
      [...errors, ...warnings].map(({ message }) => message).join("\n"),
    );
  }
  requireSafeAutomerge(config);
  console.log("Resolved repository preset is valid; automerge policy verified");
} catch (error) {
  console.error(`Preset validation failed: ${error.validationError ?? error.message}`);
  process.exitCode = 1;
}
