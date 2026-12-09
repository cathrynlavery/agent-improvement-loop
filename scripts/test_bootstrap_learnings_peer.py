import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Optional

SCRIPT = Path(__file__).resolve().parent / "bootstrap_learnings_peer.sh"

FAKE_RSYNC = "#!/bin/bash\nexit 0\n"

FAKE_SSH = """#!/bin/bash
while [ "$#" -gt 0 ] && [ "$1" = "-o" ]; do
  shift 2
done
shift
cmd="$*"
case "$cmd" in
  *"bash -s"*)
    exec /bin/sh -c "$cmd" <<'PROBE'
printf '%s\\n' "$#" "${4-UNSET}" > "$HOME/remote-args.txt"
PROBE
    ;;
  *)
    exec /bin/sh -c "$cmd"
    ;;
esac
"""


def write_executable(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class BootstrapLearningsPeerTests(unittest.TestCase):
    def _run_bootstrap(self, legacy_source: Optional[str] = None):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        base = Path(td.name)
        home = base / "home"
        bin_dir = home / ".local/bin"
        loop_root = base / "loop"
        learnings_root = base / "learnings"
        bin_dir.mkdir(parents=True)
        loop_root.mkdir(parents=True)
        learnings_root.mkdir(parents=True)

        write_executable(bin_dir / "rsync", FAKE_RSYNC)
        write_executable(bin_dir / "ssh", FAKE_SSH)

        env = os.environ.copy()
        env["HOME"] = str(home)
        env["AGENT_IMPROVEMENT_ROOT"] = str(loop_root)
        env["AGENT_LEARNINGS_ROOT"] = str(learnings_root)
        if legacy_source is None:
            env.pop("AGENT_LEARNINGS_LEGACY_SOURCE", None)
        else:
            env["AGENT_LEARNINGS_LEGACY_SOURCE"] = legacy_source

        result = subprocess.run(
            ["bash", str(SCRIPT), "testhost", "testmachine", "writer", "20"],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        remote_args_file = home / "remote-args.txt"
        lines = (
            remote_args_file.read_text(encoding="utf-8").splitlines()
            if remote_args_file.exists()
            else []
        )
        return result, lines, learnings_root

    def test_unset_legacy_source_passes_empty_fourth_arg(self):
        result, lines, learnings_root = self._run_bootstrap(legacy_source=None)

        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(lines, ["4", ""])
        self.assertTrue(
            (learnings_root / "fleet/bootstrap-testmachine.complete").exists()
        )

    def test_legacy_source_with_space_is_preserved_as_single_fourth_arg(self):
        result, lines, _ = self._run_bootstrap(legacy_source="old store/learnings")

        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(lines, ["4", "old store/learnings"])


if __name__ == "__main__":
    unittest.main()
