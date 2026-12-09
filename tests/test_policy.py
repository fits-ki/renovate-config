"""Baseline-invariant tests for default.json (stdlib only, no network).

Asserts the Option B baseline contract: unlimited schedule/concurrency,
autopilot automerge for safe non-0.x updates, GitHub Actions, lockfile
maintenance, and vulnerability alerts on develop, while keeping top-level
automerge=false and enforcing manual dashboard approval for 0.x minors,
Sperrliste packages/Dockerfiles, and major upgrades.
"""
import json
import os
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT = os.path.join(REPO, "default.json")

with open(DEFAULT, "r", encoding="utf-8") as fh:
    CFG = json.load(fh)


def walk(node):
    """Yield every (key, value) pair in the config tree."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield key, value
            yield from walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from walk(item)


class TestBaseline(unittest.TestCase):
    def test_base_branch_and_schedule(self):
        self.assertEqual(CFG["baseBranchPatterns"], ["develop"])
        self.assertEqual(CFG["timezone"], "Europe/Berlin")
        self.assertEqual(CFG["schedule"], ["at any time"])
        self.assertIs(CFG["updateNotScheduled"], True)

    def test_age_limits_and_dashboard(self):
        self.assertEqual(CFG["minimumReleaseAge"], "3 days")
        self.assertEqual(CFG["internalChecksFilter"], "strict")
        self.assertIs(CFG["dependencyDashboard"], True)
        self.assertEqual(CFG["prHourlyLimit"], 0)
        self.assertEqual(CFG["prConcurrentLimit"], 0)
        self.assertEqual(CFG["branchConcurrentLimit"], 0)

    def test_update_hygiene_knobs(self):
        self.assertIs(CFG["ignoreUnstable"], True)
        self.assertIs(CFG["ignoreScripts"], True)
        self.assertIs(CFG["ignorePlugins"], True)
        self.assertIs(CFG["ignoreTests"], False)
        self.assertIs(CFG["pinDigests"], True)
        self.assertEqual(CFG["semanticCommits"], "enabled")
        self.assertIs(CFG["osvVulnerabilityAlerts"], True)
        self.assertIn("group:react", CFG["extends"])
        self.assertIn(":separateMultipleMajorReleases", CFG["extends"])
        self.assertIn("config:recommended", CFG["extends"])
        self.assertIs(CFG["lockFileMaintenance"]["enabled"], True)
        self.assertEqual(CFG["lockFileMaintenance"]["schedule"], ["* 0-6 * * 2"])

    def test_ci_infra_rule_preserved(self):
        rules = [r for r in CFG["packageRules"]
                 if r.get("groupName") == "CI and infrastructure"]
        self.assertEqual(len(rules), 1)
        rule = rules[0]
        self.assertEqual(rule["matchBaseBranches"], ["develop"])
        self.assertEqual(rule["matchManagers"], ["github-actions"])
        self.assertEqual(rule["matchUpdateTypes"],
                         ["minor", "patch", "pin", "pinDigest", "digest"])
        self.assertEqual(rule["matchJsonata"], [
            "$not(enabled = false) and $not(isVulnerabilityAlert = true)"])
        self.assertIs(rule["dependencyDashboardApproval"], False)
        self.assertIs(rule["automerge"], True)

    def test_automerge_policy(self):
        self.assertIs(CFG["automerge"], False)
        self.assertIs(CFG["platformAutomerge"], True)
        self.assertEqual(CFG["automergeType"], "pr")
        self.assertEqual(CFG["automergeStrategy"], "squash")

        automerge_rules = [r for r in CFG["packageRules"] if r.get("automerge") is True]
        self.assertEqual(len(automerge_rules), 2)

        non_major = next(r for r in automerge_rules if r.get("groupName") == "non-major dependencies")
        self.assertEqual(non_major["matchBaseBranches"], ["develop"])
        self.assertEqual(
            non_major["matchUpdateTypes"],
            ["patch", "minor", "pin", "pinDigest", "digest", "bump", "replacement"],
        )
        self.assertEqual(non_major["matchCurrentVersion"], "!/^0\\./")
        self.assertEqual(non_major["matchJsonata"], ["$not(isVulnerabilityAlert = true)"])
        self.assertIs(non_major["dependencyDashboardApproval"], False)

        ci_infra = next(r for r in automerge_rules if r.get("groupName") == "CI and infrastructure")
        self.assertEqual(ci_infra["matchBaseBranches"], ["develop"])
        self.assertEqual(ci_infra["matchManagers"], ["github-actions"])
        self.assertIs(ci_infra["dependencyDashboardApproval"], False)

    def test_zero_x_sperrliste_and_major_manual_approval_after_automerge(self):
        rules = CFG["packageRules"]
        last_am_idx = max(i for i, r in enumerate(rules) if r.get("automerge") is True)

        zero_x_rules = [
            r for r in rules
            if r.get("matchCurrentVersion") == "/^0\\./"
            and r.get("matchUpdateTypes") == ["minor"]
        ]
        self.assertEqual(len(zero_x_rules), 1)
        self.assertIs(zero_x_rules[0]["dependencyDashboardApproval"], True)
        self.assertIs(zero_x_rules[0]["automerge"], False)
        self.assertGreater(rules.index(zero_x_rules[0]), last_am_idx)

        docker_rules = [
            r for r in rules
            if r.get("matchManagers") == ["dockerfile", "docker-compose"] and "automerge" in r
        ]
        self.assertEqual(len(docker_rules), 1)
        self.assertIs(docker_rules[0]["dependencyDashboardApproval"], True)
        self.assertIs(docker_rules[0]["automerge"], False)
        self.assertGreater(rules.index(docker_rules[0]), last_am_idx)

        sperrliste_rules = [r for r in rules if "typescript" in r.get("matchPackageNames", [])]
        self.assertEqual(len(sperrliste_rules), 1)
        for pkg in (
            "typescript",
            "vite",
            "symfony/yaml",
            "bnomei/kirby-mcp",
            "concurrently",
            "php",
            "shivammathur/setup-php",
            "spatie/laravel-activitylog",
            "bezhanSalleh/filament-logger",
            "openapi-typescript",
        ):
            self.assertIn(pkg, sperrliste_rules[0]["matchPackageNames"])
        self.assertIs(sperrliste_rules[0]["dependencyDashboardApproval"], True)
        self.assertIs(sperrliste_rules[0]["automerge"], False)
        self.assertGreater(rules.index(sperrliste_rules[0]), last_am_idx)

        majors = [r for r in rules if "major" in r.get("matchUpdateTypes", [])]
        self.assertEqual(len(majors), 1)
        self.assertIs(majors[0].get("dependencyDashboardApproval"), True)
        self.assertIs(majors[0].get("automerge"), False)
        self.assertEqual(rules[-1], majors[0], "major rule must be last to override all earlier rules")
        self.assertGreater(rules.index(majors[0]), last_am_idx)


class TestDashboardGuards(unittest.TestCase):
    """Top-level fallback stays approval-gated while lockfile maintenance is automated."""

    def test_global_approval_and_no_config_migration(self):
        self.assertIs(CFG["dependencyDashboard"], True)
        self.assertIs(CFG["dependencyDashboardApproval"], True)
        self.assertIs(CFG["configMigration"], False)

    def test_lock_file_maintenance_autopilot(self):
        lfm = CFG["lockFileMaintenance"]
        self.assertIs(lfm["enabled"], True)
        self.assertEqual(lfm["schedule"], ["* 0-6 * * 2"])
        self.assertIs(lfm["dependencyDashboardApproval"], False)
        self.assertIs(lfm["automerge"], True)


class TestSecurityExceptions(unittest.TestCase):
    def test_vulnerability_alerts_autopilot_ungated(self):
        va = CFG["vulnerabilityAlerts"]
        self.assertIs(va["enabled"], True)
        self.assertEqual(va["schedule"], ["at any time"])
        self.assertIs(va["updateNotScheduled"], True)
        self.assertIsNone(va["minimumReleaseAge"])
        self.assertIsNone(va["groupName"])
        self.assertIs(va["dependencyDashboardApproval"], False)
        self.assertEqual(va["prConcurrentLimit"], 0)
        self.assertEqual(va["prHourlyLimit"], 0)
        self.assertEqual(va["branchConcurrentLimit"], 0)
        self.assertIs(va["automerge"], True)
        self.assertEqual(va["labels"], ["dependencies", "security"])

    def test_package_rules_automerge_excludes_vulnerability_alerts(self):
        for rule in CFG["packageRules"]:
            if rule.get("automerge") is True:
                jsonata = rule.get("matchJsonata") or []
                self.assertTrue(
                    any("$not(isVulnerabilityAlert = true)" in expr for expr in jsonata),
                    f"automerge rule {rule.get('description')!r} must exclude vulnerability alerts",
                )


class TestValidationWorkflow(unittest.TestCase):
    def test_ci_runs_the_real_validator_and_its_regressions(self):
        path = os.path.join(REPO, ".github", "workflows", "checks.yml")
        with open(path, "r", encoding="utf-8") as fh:
            workflow = fh.read()
        self.assertIn("node --test tests/validation.test.mjs", workflow)
        self.assertIn(
            'node scripts/validate-preset.mjs "$RENOVATE_VALIDATOR" default.json',
            workflow)
        self.assertIn("export RENOVATE_VALIDATOR", workflow)
        self.assertIn("--ignore-scripts", workflow)
        self.assertRegex(workflow, r"--package=renovate@\d+\.\d+\.\d+")


if __name__ == "__main__":
    unittest.main()
