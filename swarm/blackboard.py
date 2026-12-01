"""
Shared Blackboard State Machine
Thread-safe distributed state store with Optimistic Concurrency Control (CAS versioning),
incident phase transitions, and immutable change history snapshots.
Author: Shruti Bawase
"""

import threading
import copy
from datetime import datetime, timezone
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Any, List, Optional, Callable


class IncidentPhase(str, Enum):
    DETECTED = "DETECTED"
    INVESTIGATING = "INVESTIGATING"
    DIAGNOSED = "DIAGNOSED"
    SECURITY_REVIEW = "SECURITY_REVIEW"
    CONSENSUS_APPROVED = "CONSENSUS_APPROVED"
    CONSENSUS_REJECTED = "CONSENSUS_REJECTED"
    PR_STAGED = "PR_STAGED"
    RESOLVED = "RESOLVED"


class ConcurrencyConflictError(Exception):
    """Raised when a Compare-And-Swap (CAS) write fails due to stale version."""


@dataclass
class BlackboardEntry:
    key: str
    value: Any
    version: int
    updated_by: str
    updated_at: str


@dataclass
class StateTransitionRecord:
    incident_id: str
    from_phase: Optional[IncidentPhase]
    to_phase: IncidentPhase
    actor: str
    timestamp: str
    fencing_token: Optional[int] = None


class SwarmBlackboard:
    """
    Central shared memory blackboard for multi-agent SRE coordination.
    Enforces Compare-And-Swap (CAS) updates to prevent split-brain writes.
    """

    VALID_TRANSITIONS = {
        IncidentPhase.DETECTED: {IncidentPhase.INVESTIGATING},
        IncidentPhase.INVESTIGATING: {IncidentPhase.DIAGNOSED, IncidentPhase.CONSENSUS_REJECTED},
        IncidentPhase.DIAGNOSED: {IncidentPhase.SECURITY_REVIEW},
        IncidentPhase.SECURITY_REVIEW: {IncidentPhase.CONSENSUS_APPROVED, IncidentPhase.CONSENSUS_REJECTED},
        IncidentPhase.CONSENSUS_APPROVED: {IncidentPhase.PR_STAGED},
        IncidentPhase.PR_STAGED: {IncidentPhase.RESOLVED},
        IncidentPhase.CONSENSUS_REJECTED: {IncidentPhase.INVESTIGATING, IncidentPhase.RESOLVED},
        IncidentPhase.RESOLVED: set(),
    }

    def __init__(self):
        self._lock = threading.RLock()
        self._store: Dict[str, BlackboardEntry] = {}
        self._phases: Dict[str, IncidentPhase] = {}
        self._history: List[StateTransitionRecord] = []
        self._watchers: Dict[str, List[Callable[[str, Any, int], None]]] = {}

    def write(
        self,
        key: str,
        value: Any,
        actor: str,
        expected_version: Optional[int] = None
    ) -> int:
        """
        Writes a key to the blackboard. If expected_version is provided,
        enforces strict Compare-And-Swap (CAS) semantics.
        Returns the new version number.
        """
        with self._lock:
            current = self._store.get(key)
            current_ver = current.version if current else 0

            if expected_version is not None and current_ver != expected_version:
                raise ConcurrencyConflictError(
                    f"CAS conflict on key '{key}': expected version {expected_version}, "
                    f"actual version {current_ver} (written by {current.updated_by if current else 'none'})."
                )

            new_ver = current_ver + 1
            now_iso = datetime.now(timezone.utc).isoformat()
            stored_val = copy.deepcopy(value)
            self._store[key] = BlackboardEntry(
                key=key,
                value=stored_val,
                version=new_ver,
                updated_by=actor,
                updated_at=now_iso
            )

            callbacks = list(self._watchers.get(key, [])) + list(self._watchers.get("*", []))

        for cb in callbacks:
            cb(key, copy.deepcopy(value), new_ver)

        return new_ver

    def read(self, key: str) -> Optional[BlackboardEntry]:
        with self._lock:
            entry = self._store.get(key)
            return copy.deepcopy(entry) if entry else None

    def get_value(self, key: str, default: Any = None) -> Any:
        entry = self.read(key)
        return entry.value if entry is not None else default

    def subscribe(self, key: str, callback: Callable[[str, Any, int], None]) -> None:
        with self._lock:
            self._watchers.setdefault(key, []).append(callback)

    def init_incident(self, incident_id: str, actor: str) -> IncidentPhase:
        with self._lock:
            if incident_id in self._phases:
                return self._phases[incident_id]
            self._phases[incident_id] = IncidentPhase.DETECTED
            self._history.append(StateTransitionRecord(
                incident_id=incident_id,
                from_phase=None,
                to_phase=IncidentPhase.DETECTED,
                actor=actor,
                timestamp=datetime.now(timezone.utc).isoformat()
            ))
            return IncidentPhase.DETECTED

    def transition_phase(
        self,
        incident_id: str,
        target_phase: IncidentPhase,
        actor: str,
        fencing_token: Optional[int] = None
    ) -> IncidentPhase:
        """
        Transitions an incident through its deterministic state machine.
        """
        with self._lock:
            current_phase = self._phases.get(incident_id)
            if current_phase is None:
                raise ValueError(f"Unknown incident '{incident_id}' on blackboard.")

            allowed = self.VALID_TRANSITIONS.get(current_phase, set())
            if target_phase not in allowed:
                raise ValueError(
                    f"Invalid phase transition for '{incident_id}': "
                    f"{current_phase.value} -> {target_phase.value}."
                )

            self._phases[incident_id] = target_phase
            self._history.append(StateTransitionRecord(
                incident_id=incident_id,
                from_phase=current_phase,
                to_phase=target_phase,
                actor=actor,
                timestamp=datetime.now(timezone.utc).isoformat(),
                fencing_token=fencing_token
            ))
            return target_phase

    def get_phase(self, incident_id: str) -> Optional[IncidentPhase]:
        with self._lock:
            return self._phases.get(incident_id)

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "keys": {
                    k: {
                        "version": v.version,
                        "updated_by": v.updated_by,
                        "updated_at": v.updated_at,
                        "value": copy.deepcopy(v.value)
                    }
                    for k, v in self._store.items()
                },
                "phases": {k: v.value for k, v in self._phases.items()},
                "transition_count": len(self._history)
            }
