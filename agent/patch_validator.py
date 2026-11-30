"""
Automated Patch Validation & Sanity Verification Engine
Validates generated configuration patches against syntax rules, Kubernetes resource sanity,
and Zero-Trust security constraints before GitOps submission.
Author: Shruti Bawase
"""

import re
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional
import logging

logger = logging.getLogger("PatchValidator")


@dataclass
class ValidationReport:
    is_valid: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    rules_checked: int = 0
    target_file: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "rules_checked": self.rules_checked,
            "target_file": self.target_file
        }


class PatchValidator:
    """
    Enforces rigorous pre-flight validation on automated remediation patches.
    """

    MAX_SAFE_MEMORY_MIB = 32768  # 32 GiB
    MIN_SAFE_MEMORY_MIB = 64     # 64 MiB
    MAX_SAFE_REPLICAS = 100

    def __init__(self):
        pass

    def parse_memory_to_mib(self, memory_str: str) -> Optional[int]:
        """
        Parses Kubernetes memory string (e.g. '512Mi', '2Gi', '1024M', '4G') to MiB integer.
        """
        memory_str = str(memory_str).strip()
        m = re.match(r"^(\d+)\s*(Mi|Gi|M|G|Ki)?$", memory_str, re.IGNORECASE)
        if not m:
            return None
        val = int(m.group(1))
        unit = (m.group(2) or "").upper()
        if unit == "GI" or unit == "G":
            return val * 1024
        elif unit == "MI" or unit == "M" or unit == "":
            return val
        elif unit == "KI":
            return val // 1024
        return val

    def validate_yaml_syntax(self, content: str) -> List[str]:
        errors = []
        lines = content.splitlines()
        for idx, line in enumerate(lines, 1):
            if "\t" in line:
                errors.append(f"Line {idx}: YAML disallows tab characters for indentation.")
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                if ":" in stripped:
                    key = stripped.split(":", 1)[0]
                    if not key.strip():
                        errors.append(f"Line {idx}: Empty YAML key.")
        return errors

    def validate_hcl_syntax(self, content: str) -> List[str]:
        errors = []
        open_braces = content.count("{")
        close_braces = content.count("}")
        if open_braces != close_braces:
            errors.append(f"HCL syntax error: Mismatched curly braces (open={open_braces}, close={close_braces}).")

        open_brackets = content.count("[")
        close_brackets = content.count("]")
        if open_brackets != close_brackets:
            errors.append(f"HCL syntax error: Mismatched brackets (open={open_brackets}, close={close_brackets}).")
        return errors

    def validate_patch(
        self,
        target_file: str,
        original_content: str,
        patched_content: str,
        key_path: Optional[str] = None,
        new_value: Optional[Any] = None
    ) -> ValidationReport:
        """
        Runs comprehensive validation suite against candidate patch.
        """
        errors: List[str] = []
        warnings: List[str] = []
        rules = 0

        # Rule 1: Non-empty content
        rules += 1
        if not patched_content.strip():
            errors.append("Patched content cannot be empty.")

        # Rule 2: Delta existence (patch must not be identical)
        rules += 1
        if original_content == patched_content:
            errors.append("Patch produced zero changes (candidate content matches original).")

        # Rule 3: File type syntax validation
        rules += 1
        if target_file.endswith(".yaml") or target_file.endswith(".yml"):
            yaml_errs = self.validate_yaml_syntax(patched_content)
            errors.extend(yaml_errs)
        elif target_file.endswith(".tf") or target_file.endswith(".hcl"):
            hcl_errs = self.validate_hcl_syntax(patched_content)
            errors.extend(hcl_errs)

        # Rule 4: Resource Sanity Checks (Memory limits)
        rules += 1
        if key_path and "memory" in key_path.lower() and new_value is not None:
            mib = self.parse_memory_to_mib(str(new_value))
            if mib is None:
                errors.append(f"Invalid Kubernetes memory specification: '{new_value}'.")
            else:
                if mib < self.MIN_SAFE_MEMORY_MIB:
                    errors.append(f"Memory allocation ({new_value} = {mib}MiB) is dangerously low (<{self.MIN_SAFE_MEMORY_MIB}MiB).")
                elif mib > self.MAX_SAFE_MEMORY_MIB:
                    warnings.append(f"High memory allocation ({new_value} = {mib}MiB) exceeds single-pod standard quota ({self.MAX_SAFE_MEMORY_MIB}MiB).")

        # Rule 5: Replica scaling sanity
        rules += 1
        if key_path and ("replica" in key_path.lower() or "replicacount" in key_path.lower()) and new_value is not None:
            try:
                rep_count = int(new_value)
                if rep_count <= 0:
                    errors.append(f"Replica count must be > 0. Proposed: {rep_count}.")
                elif rep_count > self.MAX_SAFE_REPLICAS:
                    warnings.append(f"Replica count {rep_count} exceeds recommended threshold ({self.MAX_SAFE_REPLICAS}).")
            except ValueError:
                errors.append(f"Replica count must be a valid integer, received: '{new_value}'.")

        # Rule 6: Security regression guard (no privileged flags injected)
        rules += 1
        if "privileged: true" in patched_content and "privileged: true" not in original_content:
            errors.append("Security violation: Automated patch attempted to inject 'privileged: true' container mode.")
        if "hostNetwork: true" in patched_content and "hostNetwork: true" not in original_content:
            errors.append("Security violation: Automated patch attempted to inject 'hostNetwork: true'.")

        is_valid = len(errors) == 0
        return ValidationReport(
            is_valid=is_valid,
            errors=errors,
            warnings=warnings,
            rules_checked=rules,
            target_file=target_file
        )
