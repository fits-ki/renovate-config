"""Baseline-invariant tests for default.json (stdlib only, no network).

Asserts the retained baseline knobs, the security-update exceptions and
that NO rule anywhere re-enables automerge -- a top-level false alone
would be a false green if a packageRule turned automation back on.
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
        self.assertEqual(CFG["schedule"], ["* 0-7 * * 1"])
        self.assertIs(CFG["updateNotScheduled"], False)

    def test_age_limits_and_dashboard(self):
        self.assertEqual(CFG["minimumReleaseAge"], "3 days")
        self.assertEqual(CFG["internalChecksFilter"], "strict")
        self.assertIs(CFG["dependencyDashboard"], True)
        self.assertEqual(CFG["prHourlyLimit"], 1)
        self.assertEqual(CFG["prConcurrentLimit"], 2)
        self.assertEqual(CFG["branchConcurrentLimit"], 2)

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
        self.assertEqual(rule["matchManagers"],
                         ["github-actions", "dockerfile", "docker-compose"])
        self.assertEqual(rule["matchUpdateTypes"],
                         ["minor", "patch", "pin", "pinDigest", "digest"])
        self.assertEqual(rule["matchJsonata"], [
            "$not(enabled = false) and $not(dependencyDashboardApproval = true) "
            "and $not(isVulnerabilityAlert = true)"])
        self.assertNotIn("automerge", rule,
                         "infra rule inherits top-level automerge=false")

    def test_automerge_policy(self):
        self.assertIs(CFG["automerge"], False)
        self.assertIs(CFG["platformAutomerge"], True)
        self.assertEqual(CFG["automergeType"], "pr")
        self.assertEqual(CFG["automergeStrategy"], "squash")

        automerge_rules = [r for r in CFG["packageRules"] if r.get("automerge") is True]
        self.assertEqual(len(automerge_rules), 1)
        am = automerge_rules[0]
        self.assertEqual(am["matchBaseBranches"], ["develop"])
        self.assertEqual(am["matchUpdateTypes"], ["patch", "minor"])
        self.assertEqual(am["matchCurrentVersion"], "!/^0\\./")
        self.assertEqual(am["matchJsonata"], ["$not(isVulnerabilityAlert = true)"])
        self.assertIs(am["dependencyDashboardApproval"], False)
        self.assertEqual(am["groupName"], "non-major dependencies")

    def test_major_and_sperrliste_manual_approval_no_automerge(self):
        rules = CFG["packageRules"]
        am_idx = next(i for i, r in enumerate(rules) if r.get("automerge") is True)

        majors = [r for r in rules if "major" in r.get("matchUpdateTypes", [])]
        self.assertTrue(majors, "major rule missing")
        for rule in majors:
            self.assertIs(rule.get("dependencyDashboardApproval"), True)
            self.assertIs(rule.get("automerge"), False)
            self.assertGreater(rules.index(rule), am_idx, "major rule must override automerge")

        docker_rules = [r for r in rules if r.get("matchManagers") == ["dockerfile", "docker-compose"] and "automerge" in r]
        self.assertEqual(len(docker_rules), 1)
        self.assertIs(docker_rules[0]["dependencyDashboardApproval"], True)
        self.assertIs(docker_rules[0]["automerge"], False)
        self.assertGreater(rules.index(docker_rules[0]), am_idx)

        sperrliste_rules = [r for r in rules if "typescript" in r.get("matchPackageNames", [])]
        self.assertEqual(len(sperrliste_rules), 1)
        for pkg in ("typescript", "vite", "symfony/yaml", "bnomei/kirby-mcp", "concurrently", "php"):
            self.assertIn(pkg, sperrliste_rules[0]["matchPackageNames"])
        self.assertIs(sperrliste_rules[0]["dependencyDashboardApproval"], True)
        self.assertIs(sperrliste_rules[0]["automerge"], False)
        self.assertGreater(rules.index(sperrliste_rules[0]), am_idx)


class TestDashboardGuards(unittest.TestCase):
    """Non-patch/minor updates, lockfiles, security, majors and Sperrliste stay approval-gated."""

    def test_global_approval_and_no_config_migration(self):
        self.assertIs(CFG["dependencyDashboard"], True)
        self.assertIs(CFG["dependencyDashboardApproval"], True)
        self.assertIs(CFG["configMigration"], False)

    def test_lock_file_maintenance_needs_approval(self):
        lfm = CFG["lockFileMaintenance"]
        self.assertIs(lfm["dependencyDashboardApproval"], True)
        self.assertIs(lfm["automerge"], False)


class TestSecurityExceptions(unittest.TestCase):
    def test_vulnerability_alerts_need_approval_but_bypass_other_gates(self):
        va = CFG["vulnerabilityAlerts"]
        self.assertIs(va["enabled"], True)
        self.assertEqual(va["schedule"], ["at any time"])
        self.assertIs(va["updateNotScheduled"], True)
        self.assertIsNone(va["minimumReleaseAge"])
        self.assertIsNone(va["groupName"])
        self.assertIs(va["dependencyDashboardApproval"], True)
        self.assertEqual(va["prConcurrentLimit"], 0)
        self.assertEqual(va["prHourlyLimit"], 0)
        self.assertEqual(va["branchConcurrentLimit"], 0)
        self.assertIs(va["automerge"], False)
        self.assertEqual(va["labels"], ["dependencies", "security"])

    def test_no_rule_silently_enables_automerge_for_security(self):
        for rule in CFG["packageRules"]:
            if rule.get("automerge") is True:
                self.assertEqual(
                    rule.get("matchJsonata"),
                    ["$not(isVulnerabilityAlert = true)"],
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
