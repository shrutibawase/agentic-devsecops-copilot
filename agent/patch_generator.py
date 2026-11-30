"""
Declarative Configuration Patch Generator
Synthesizes AST/structure-preserving patches for Helm values.yaml,
Kubernetes manifests, and Terraform HCL configurations.
Author: Shruti Bawase
"""

import re
from dataclasses import dataclass
from typing import Dict, Any, List, Optional, Tuple
import logging

logger = logging.getLogger("PatchGenerator")


@dataclass
class PatchResult:
    target_file: str
    key_path: str
    old_value: Optional[str]
    new_value: str
    original_content: str
    patched_content: str
    success: bool
    description: str


class PatchGenerator:
    """
    Safely mutates declarative YAML and HCL configuration files while
    strictly preserving whitespace, indentation, comments, and structure.
    """

    def __init__(self):
        pass

    def patch_yaml_key_path(self, yaml_content: str, key_path: str, new_value: Any) -> Tuple[str, Optional[str], bool]:
        """
        Navigates nested YAML keys (e.g. 'resources.limits.memory') by tracking
        indentation blocks, preserving comments and formatting.
        Returns: (patched_content, old_value, success)
        """
        keys = key_path.split(".")
        lines = yaml_content.splitlines(keepends=True)
        if not lines:
            return yaml_content, None, False

        target_depth = len(keys)
        current_key_idx = 0
        expected_indent_stack = [-1]  # tracks indentation level for each key in path
        old_val = None
        replaced = False
        new_lines = []

        line_idx = 0
        while line_idx < len(lines):
            line = lines[line_idx]
            stripped = line.strip()

            # Skip blank lines and full comment lines for key matching
            if not stripped or stripped.startswith("#"):
                new_lines.append(line)
                line_idx += 1
                continue

            # Calculate indentation (count leading spaces)
            indent = len(line) - len(line.lstrip(" "))

            # If current line's indent is less than or equal to previous block indent, pop stack
            while len(expected_indent_stack) > 1 and indent <= expected_indent_stack[-1]:
                expected_indent_stack.pop()
                if current_key_idx > len(expected_indent_stack) - 1:
                    current_key_idx = len(expected_indent_stack) - 1

            target_key = keys[current_key_idx]

            # Check if this line defines the target key
            # Matches: key: or key: value
            match = re.match(r"^(\s*)" + re.escape(target_key) + r":(\s*)(.*)$", line)

            if match and indent > expected_indent_stack[-1]:
                prefix_spaces = match.group(1)
                after_colon_spaces = match.group(2) or " "
                rest_of_line = match.group(3)

                if current_key_idx == target_depth - 1:
                    # Final target key found!
                    # Separate any trailing comment
                    comment_part = ""
                    val_part = rest_of_line.strip()
                    if "#" in rest_of_line:
                        parts = rest_of_line.split("#", 1)
                        val_part = parts[0].strip()
                        comment_part = f"  #{parts[1]}"

                    old_val = val_part
                    formatted_new_val = str(new_value)
                    # Preserve quotes if old value had quotes
                    if (val_part.startswith('"') and val_part.endswith('"')) or (val_part.startswith("'") and val_part.endswith("'")):
                        quote = val_part[0]
                        formatted_new_val = f"{quote}{new_value}{quote}"

                    new_line = f"{prefix_spaces}{target_key}:{after_colon_spaces}{formatted_new_val}{comment_part}\n"
                    # Preserve original newline style
                    if not line.endswith("\r\n") and not line.endswith("\n"):
                        new_line = new_line.rstrip("\r\n")
                    elif line.endswith("\r\n"):
                        new_line = new_line.rstrip("\r\n") + "\r\n"

                    new_lines.append(new_line)
                    replaced = True
                    line_idx += 1
                    # Append remainder of file unchanged
                    new_lines.extend(lines[line_idx:])
                    break
                else:
                    # Intermediate key matched, descend deeper
                    expected_indent_stack.append(indent)
                    current_key_idx += 1
                    new_lines.append(line)
                    line_idx += 1
                    continue

            new_lines.append(line)
            line_idx += 1

        if replaced:
            return "".join(new_lines), old_val, True
        return yaml_content, None, False

    def patch_hcl_attribute(self, hcl_content: str, attribute: str, new_value: Any) -> Tuple[str, Optional[str], bool]:
        """
        Modifies a Terraform HCL attribute assignment while preserving whitespace and comments.
        E.g.: 'public_network_access_enabled = true' -> 'public_network_access_enabled = false'
        """
        pattern = re.compile(
            r"^(\s*)" + re.escape(attribute) + r"(\s*=\s*)([^\n#]+)(\s*(?:#.*)?)$",
            re.MULTILINE
        )

        match = pattern.search(hcl_content)
        if not match:
            return hcl_content, None, False

        indent = match.group(1)
        equals_space = match.group(2)
        old_val = match.group(3).strip()
        comment = match.group(4) or ""

        # Format new value appropriately for HCL (lowercase booleans)
        if isinstance(new_value, bool):
            val_str = "true" if new_value else "false"
        elif isinstance(new_value, str) and not (new_value.startswith('"') or new_value.startswith("[") or new_value.isdigit()):
            val_str = f'"{new_value}"'
        else:
            val_str = str(new_value)

        replacement = f"{indent}{attribute}{equals_space}{val_str}{comment}"
        patched_content = pattern.sub(replacement, hcl_content, count=1)

        return patched_content, old_val, True

    def create_patch(self, target_file: str, current_content: str, key_path: str, new_value: Any) -> PatchResult:
        """
        Dispatcher that selects YAML or HCL patching based on file extension.
        """
        old_val = None
        success = False
        patched = current_content

        if target_file.endswith(".yaml") or target_file.endswith(".yml"):
            patched, old_val, success = self.patch_yaml_key_path(current_content, key_path, new_value)
            desc = f"Updated Helm/YAML parameter '{key_path}' from '{old_val}' to '{new_value}' in {target_file}"
        elif target_file.endswith(".tf") or target_file.endswith(".hcl"):
            patched, old_val, success = self.patch_hcl_attribute(current_content, key_path, new_value)
            desc = f"Updated Terraform HCL attribute '{key_path}' from '{old_val}' to '{new_value}' in {target_file}"
        else:
            desc = f"Unsupported file format for automated patching: {target_file}"

        return PatchResult(
            target_file=target_file,
            key_path=key_path,
            old_value=old_val,
            new_value=str(new_value),
            original_content=current_content,
            patched_content=patched,
            success=success,
            description=desc
        )
