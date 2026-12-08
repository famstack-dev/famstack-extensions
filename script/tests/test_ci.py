"""Tests for the CI title check, its workflow wiring and the contributor docs.

Run with `python -m unittest discover -s script/tests` (script/cibuild does).
They need no famstack checkout: they read the repo's files and run
script/check-title as a process, the way CI and a contributor do.
"""
import os
import re
import shutil
import tempfile
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECK = ROOT / "script" / "check-title"
SKILL = ROOT / ".claude" / "skills" / "commit-messages"
WORKFLOW = (ROOT / ".github" / "workflows" / "ci.yml").read_text()


def check(title):
    """Run script/check-title like CI: the title travels in PR_TITLE."""
    env = {**os.environ, "PR_TITLE": title}
    return subprocess.run([str(CHECK)], env=env, capture_output=True, text=True)


class WorkflowUsesFamstackMain(unittest.TestCase):
    def test_ac1_checks_out_famstack_main(self):
        self.assertRegex(WORKFLOW, r"FAMSTACK_REF:\s*main\b")
        self.assertNotIn("feature/0.5.0-beta.1", WORKFLOW)

    def test_ac1_existing_steps_remain(self):
        self.assertIn("script/cibuild", WORKFLOW)
        self.assertIn("repository: famstack-dev/famstack", WORKFLOW)


class TitleCheck(unittest.TestCase):
    def test_ac2_good_title_passes(self):
        self.assertEqual(check("feat(hue): call up a scene by room").returncode, 0)

    def test_ac2_bad_title_fails_and_prints_error(self):
        r = check("Added a scene.")
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERROR", r.stdout + r.stderr)

    def test_ac2_title_of_51_to_72_characters_passes_with_note(self):
        title = "feat(hue): call up a scene by room from a long phrase"
        self.assertTrue(51 <= len(title) <= 72, len(title))
        r = check(title)
        self.assertEqual(r.returncode, 0)
        self.assertIn("NOTE", r.stdout + r.stderr)

    def test_ac2_edge_title_over_72_characters_fails(self):
        r = check("feat(hue): call up a scene by room from a very long phrase " * 2)
        self.assertEqual(r.returncode, 1)

    def test_ac2_edge_squash_suffix_is_accepted(self):
        self.assertEqual(check("feat(hue): call up a scene by room (#12)").returncode, 0)

    def test_ac2_edge_project_name_fails(self):
        r = check("docs: describe famstack-extensions")
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERROR", r.stdout + r.stderr)

    def test_ac3_no_title_skips(self):
        env = {k: v for k, v in os.environ.items() if k != "PR_TITLE"}
        r = subprocess.run([str(CHECK)], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("skip", (r.stdout + r.stderr).lower())

    def test_ac3_edge_empty_title_skips(self):
        r = check("")
        self.assertEqual(r.returncode, 0)

    def test_ac3_workflow_runs_title_step_only_on_pull_requests(self):
        m = re.search(r"- name: [^\n]*title[^\n]*\n(\s+if: [^\n]+)", WORKFLOW, re.I)
        self.assertIsNotNone(m, "no title step with an if:")
        self.assertIn("pull_request", m.group(1))

    def test_ac2_workflow_passes_title_through_env_not_inline(self):
        self.assertIn("PR_TITLE: ${{ github.event.pull_request.title }}", WORKFLOW)
        self.assertNotRegex(WORKFLOW, r"run:[^\n]*\$\{\{\s*github\.event\.pull_request\.title")


class CibuildRunsExtensionsOnly(unittest.TestCase):
    """Run script/cibuild in a copy with stubs for uv and famstack's script/test."""

    def run_cibuild(self, folders):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        repo, famstack, bin_ = tmp / "repo", tmp / "famstack", tmp / "bin"
        (repo / "script").mkdir(parents=True)
        for name in ("cibuild", "check-manifests.py"):
            shutil.copy(ROOT / "script" / name, repo / "script" / name)
        log = tmp / "calls.log"
        stub = f'#!/usr/bin/env bash\necho "$0 $*" >> {log}\n'
        (repo / "script" / "test").write_text(stub)
        (famstack / "script").mkdir(parents=True)
        (famstack / "script" / "test").write_text(stub)
        bin_.mkdir()
        (bin_ / "uv").write_text("#!/usr/bin/env bash\nexit 0\n")
        for folder, manifest in folders:
            (repo / folder / "tests").mkdir(parents=True)
            if manifest:
                (repo / folder / "stacklet.toml").write_text("")
        (repo / "script" / "tests").mkdir()
        for f in (repo / "script").iterdir():
            if f.is_file():
                f.chmod(0o755)
        for f in (famstack / "script" / "test", bin_ / "uv"):
            f.chmod(0o755)
        env = {**os.environ, "FAMSTACK_REPO": str(famstack), "PATH": f"{bin_}:{os.environ['PATH']}"}
        r = subprocess.run([str(repo / "script" / "cibuild")], env=env, capture_output=True, text=True)
        calls = log.read_text().splitlines() if log.exists() else []
        return r, calls, repo

    def test_cibuild_runs_own_tests_and_only_extension_folders(self):
        r, calls, repo = self.run_cibuild([("hue", True), ("web", True)])
        self.assertEqual(r.returncode, 0, r.stderr)
        own = [c for c in calls if c.startswith("script/test") and " extension " not in c]
        self.assertEqual(len(own), 1)
        ext = [c.split(" ", 1)[1] for c in calls if " extension " in c]
        self.assertEqual(ext, [f"extension {repo}/hue -q", f"extension {repo}/web -q"])

    def test_cibuild_edge_skips_tests_folder_without_manifest(self):
        r, calls, repo = self.run_cibuild([("hue", True), ("notes", False)])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([c for c in calls if " extension " in c and "script" in c.split(" extension ")[1]], [])
        self.assertFalse(any("notes" in c for c in calls))

    def test_cibuild_edge_no_extensions_runs_no_extension_tests(self):
        r, calls, _ = self.run_cibuild([])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([c for c in calls if " extension " in c], [])


class SkillCopy(unittest.TestCase):
    def test_ac4_skill_files_present(self):
        self.assertTrue((SKILL / "SKILL.md").is_file())
        self.assertTrue((SKILL / "commit_messages.py").is_file())

    def test_ac4_skill_selftest_passes(self):
        r = subprocess.run(["python3", str(SKILL / "commit_messages.py"), "selftest"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_ac4_agents_md_points_to_skill(self):
        self.assertIn(".claude/skills/commit-messages", (ROOT / "AGENTS.md").read_text())


class Contributing(unittest.TestCase):
    def setUp(self):
        path = ROOT / "CONTRIBUTING.md"
        self.assertTrue(path.is_file(), "CONTRIBUTING.md missing")
        self.text = path.read_text()

    def test_ac5_covers_the_required_topics(self):
        t = self.text.lower()
        for needle in ("one folder", "docs/testing.md", "squash", "script/check-title",
                       "feat(hue)", "folder name"):
            self.assertIn(needle, t)

    def test_ac5_is_short(self):
        self.assertLess(len(self.text.splitlines()), 70)

    def test_ac5_has_no_em_dash(self):
        self.assertNotIn("—", self.text)

    def test_ac5_edge_linked_docs_exist(self):
        for link in re.findall(r"\]\((?!http)([^)#]+)\)", self.text):
            self.assertTrue((ROOT / link).exists(), link)


if __name__ == "__main__":
    unittest.main()
