"""
Unified Git Diff Formatter and Patch Synthesizer
Generates canonical GNU unified diff patches, computes change metrics,
and validates patch applicability.
Author: Shruti Bawase
"""

import difflib
import hashlib
from dataclasses import dataclass
from typing import Dict, Any, List, Optional
import logging

logger = logging.getLogger("DiffEngine")


@dataclass
class DiffSummary:
    file_path: str
    additions: int
    deletions: int
    hunks: int
    raw_diff: str
    before_sha256: str
    after_sha256: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "file_path": self.file_path,
            "additions": self.additions,
            "deletions": self.deletions,
            "hunks": self.hunks,
            "raw_diff": self.raw_diff,
            "before_sha256": self.before_sha256,
            "after_sha256": self.after_sha256
        }


class DiffEngine:
    """
    Synthesizes standard git-compatible unified diffs and analyzes line deltas.
    """

    def __init__(self):
        pass

    def compute_sha256(self, content: str) -> str:
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def generate_unified_diff(
        self,
        file_path: str,
        original_content: str,
        modified_content: str,
        context_lines: int = 3
    ) -> DiffSummary:
        """
        Produces a standard unified git diff format:
        --- a/<path>
        +++ b/<path>
        @@ -line,col +line,col @@
        """
        orig_lines = original_content.splitlines(keepends=True)
        mod_lines = modified_content.splitlines(keepends=True)

        norm_path = file_path.replace("\\", "/").lstrip("/")
        from_file = f"a/{norm_path}"
        to_file = f"b/{norm_path}"

        diff_iterator = difflib.unified_diff(
            orig_lines,
            mod_lines,
            fromfile=from_file,
            tofile=to_file,
            n=context_lines
        )

        diff_lines = list(diff_iterator)
        raw_diff = "".join(diff_lines)

        additions = 0
        deletions = 0
        hunks = 0

        for line in diff_lines:
            if line.startswith("@@"):
                hunks += 1
            elif line.startswith("+") and not line.startswith("+++"):
                additions += 1
            elif line.startswith("-") and not line.startswith("---"):
                deletions += 1

        return DiffSummary(
            file_path=norm_path,
            additions=additions,
            deletions=deletions,
            hunks=hunks,
            raw_diff=raw_diff,
            before_sha256=self.compute_sha256(original_content),
            after_sha256=self.compute_sha256(modified_content)
        )

    def format_markdown_diff(self, diff_summary: DiffSummary) -> str:
        """
        Wraps the raw diff in a GitHub-flavored Markdown diff codeblock
        with summary metadata.
        """
        lines = [
            f"### Automated Remediation Diff: `{diff_summary.file_path}`",
            f"- **Changes**: +{diff_summary.additions} / -{diff_summary.deletions} across {diff_summary.hunks} hunk(s)",
            f"- **Target SHA-256**: `{diff_summary.after_sha256[:12]}`",
            "",
            "```diff",
            diff_summary.raw_diff.strip(),
            "```"
        ]
        return "\n".join(lines)
