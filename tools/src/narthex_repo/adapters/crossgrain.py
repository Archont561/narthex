"""The Crossgrain port as the CLI provides it: one subprocess per call."""

from __future__ import annotations

import subprocess
from pathlib import Path

from narthex import NarthexError
from narthex_repo.ports import ProjectDocs

#: The checkout the ``crossgrain`` executable has to run in: the repository root.
ROOT = Path(__file__).resolve().parents[4]


class SubprocessCrossgrain:
    """Run the ``crossgrain`` executable in the checkout and hand back what it said."""

    def project_docs(self, project: str) -> ProjectDocs:
        """One ``crossgrain project docs <project> --dry-run``, output and exit status together."""
        try:
            result = subprocess.run(
                ["crossgrain", "project", "docs", project, "--dry-run"],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
        except OSError as exc:
            raise NarthexError(f"Could not check Crossgrain docs for {project}: {exc}") from exc
        return ProjectDocs(output=result.stdout + result.stderr, returncode=result.returncode)
