"""
Raft-Inspired Leader Election & Fencing Token Manager
Prevents split-brain autonomous remediations by electing a single Incident Commander
per cluster shard with monotonic fencing tokens and lease TTL heartbeats.
Author: Shruti Bawase
"""

import time
import threading
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional


class ElectionState(str, Enum):
    FOLLOWER = "FOLLOWER"
    CANDIDATE = "CANDIDATE"
    LEADER = "LEADER"


class FencingTokenError(Exception):
    """Raised when a stale leader attempts an action with an expired fencing token."""


@dataclass
class ClusterNode:
    node_id: str
    priority: int = 100
    healthy: bool = True
    state: ElectionState = ElectionState.FOLLOWER
    last_heartbeat: float = 0.0


@dataclass
class LeaderLease:
    leader_id: str
    term: int
    fencing_token: int
    acquired_at: float
    ttl_seconds: float

    def is_expired(self, now: Optional[float] = None) -> bool:
        current = now if now is not None else time.monotonic()
        return (current - self.acquired_at) > self.ttl_seconds


class LeaderElectionManager:
    """
    Coordinates deterministic leader election across swarm coordinator nodes.
    Guarantees monotonic fencing tokens to reject stale writes after network partitions.
    """

    def __init__(self, lease_ttl_seconds: float = 15.0):
        self._lock = threading.RLock()
        self.lease_ttl_seconds = lease_ttl_seconds
        self._nodes: Dict[str, ClusterNode] = {}
        self._current_term: int = 0
        self._fencing_counter: int = 0
        self._active_lease: Optional[LeaderLease] = None

    def register_node(self, node_id: str, priority: int = 100) -> ClusterNode:
        with self._lock:
            node = ClusterNode(
                node_id=node_id,
                priority=priority,
                healthy=True,
                state=ElectionState.FOLLOWER,
                last_heartbeat=time.monotonic()
            )
            self._nodes[node_id] = node
            return node

    def mark_node_health(self, node_id: str, healthy: bool) -> None:
        with self._lock:
            if node_id not in self._nodes:
                raise KeyError(f"Node '{node_id}' is not registered.")
            self._nodes[node_id].healthy = healthy
            if not healthy and self._active_lease and self._active_lease.leader_id == node_id:
                self._nodes[node_id].state = ElectionState.FOLLOWER
                self._active_lease = None

    def elect_leader(self, now: Optional[float] = None) -> Optional[LeaderLease]:
        """
        Runs quorum-verified leader election among healthy registered nodes.
        Deterministic tie-breaker selects highest priority, then lowest node_id.
        """
        current = now if now is not None else time.monotonic()
        with self._lock:
            healthy_nodes = [n for n in self._nodes.values() if n.healthy]
            quorum_needed = (len(self._nodes) // 2) + 1 if self._nodes else 1

            if len(healthy_nodes) < quorum_needed:
                self._active_lease = None
                for n in self._nodes.values():
                    n.state = ElectionState.FOLLOWER
                return None

            # Keep active leader if lease is still valid and node is healthy
            if (
                self._active_lease
                and not self._active_lease.is_expired(current)
                and self._nodes[self._active_lease.leader_id].healthy
            ):
                return self._active_lease

            # Elect new leader
            healthy_nodes.sort(key=lambda n: (-n.priority, n.node_id))
            winner = healthy_nodes[0]

            self._current_term += 1
            self._fencing_counter += 1

            for n in self._nodes.values():
                n.state = ElectionState.LEADER if n.node_id == winner.node_id else ElectionState.FOLLOWER

            self._active_lease = LeaderLease(
                leader_id=winner.node_id,
                term=self._current_term,
                fencing_token=self._fencing_counter,
                acquired_at=current,
                ttl_seconds=self.lease_ttl_seconds
            )
            return self._active_lease

    def renew_lease(self, leader_id: str, fencing_token: int, now: Optional[float] = None) -> LeaderLease:
        current = now if now is not None else time.monotonic()
        with self._lock:
            self.validate_fencing_token(leader_id, fencing_token, current)
            self._active_lease.acquired_at = current
            self._nodes[leader_id].last_heartbeat = current
            return self._active_lease

    def validate_fencing_token(self, actor_id: str, fencing_token: int, now: Optional[float] = None) -> None:
        current = now if now is not None else time.monotonic()
        with self._lock:
            if self._active_lease is None:
                raise FencingTokenError("No active leader lease exists.")
            if self._active_lease.is_expired(current):
                raise FencingTokenError(
                    f"Leader lease for '{self._active_lease.leader_id}' expired."
                )
            if self._active_lease.leader_id != actor_id:
                raise FencingTokenError(
                    f"Actor '{actor_id}' is not the active leader ('{self._active_lease.leader_id}')."
                )
            if fencing_token != self._active_lease.fencing_token:
                raise FencingTokenError(
                    f"Stale fencing token {fencing_token}; active token is {self._active_lease.fencing_token}."
                )

    def get_active_leader(self) -> Optional[LeaderLease]:
        with self._lock:
            return self._active_lease

    def list_nodes(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [
                {
                    "node_id": n.node_id,
                    "priority": n.priority,
                    "healthy": n.healthy,
                    "state": n.state.value
                }
                for n in self._nodes.values()
            ]
