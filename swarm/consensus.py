"""
Quorum Consensus & Security Veto Protocol
Prevents unilateral autonomous remediation by requiring multi-agent quorum voting
with mandatory SecurityAuditor veto enforcement before staging any GitOps PR.
Author: Shruti Bawase
"""

from datetime import datetime, timezone
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Any, List, Optional


class VoteDecision(str, Enum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    VETO = "VETO"
    ABSTAIN = "ABSTAIN"


@dataclass
class AgentVote:
    voter_id: str
    role_name: str
    decision: VoteDecision
    rationale: str
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class ConsensusOutcome:
    proposal_id: str
    approved: bool
    vetoed: bool
    veto_reason: Optional[str]
    approvals: int
    rejections: int
    quorum_required: int
    votes: List[AgentVote] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "proposal_id": self.proposal_id,
            "approved": self.approved,
            "vetoed": self.vetoed,
            "veto_reason": self.veto_reason,
            "approvals": self.approvals,
            "rejections": self.rejections,
            "quorum_required": self.quorum_required,
            "votes": [
                {
                    "voter_id": v.voter_id,
                    "role": v.role_name,
                    "decision": v.decision.value,
                    "rationale": v.rationale,
                    "timestamp": v.timestamp
                }
                for v in self.votes
            ]
        }


class SwarmConsensusEngine:
    """
    Collects cryptographic/logical agent votes on a candidate remediation patch
    and resolves quorum decisions with mandatory security veto protection.
    """

    VETO_ROLES = {"SecurityAuditor"}

    def __init__(self, quorum_required: int = 3):
        self.quorum_required = quorum_required
        self._proposals: Dict[str, Dict[str, AgentVote]] = {}

    def open_proposal(self, proposal_id: str) -> None:
        if proposal_id not in self._proposals:
            self._proposals[proposal_id] = {}

    def cast_vote(
        self,
        proposal_id: str,
        voter_id: str,
        role_name: str,
        decision: VoteDecision,
        rationale: str
    ) -> AgentVote:
        if proposal_id not in self._proposals:
            self.open_proposal(proposal_id)

        if decision == VoteDecision.VETO and role_name not in self.VETO_ROLES:
            raise PermissionError(
                f"Role '{role_name}' does not hold security veto authority; use VoteDecision.REJECT."
            )

        vote = AgentVote(
            voter_id=voter_id,
            role_name=role_name,
            decision=decision,
            rationale=rationale
        )
        self._proposals[proposal_id][voter_id] = vote
        return vote

    def evaluate(self, proposal_id: str) -> ConsensusOutcome:
        if proposal_id not in self._proposals:
            raise KeyError(f"Unknown consensus proposal '{proposal_id}'.")

        votes = list(self._proposals[proposal_id].values())
        approvals = sum(1 for v in votes if v.decision == VoteDecision.APPROVE)
        rejections = sum(1 for v in votes if v.decision in (VoteDecision.REJECT, VoteDecision.VETO))

        veto_votes = [v for v in votes if v.decision == VoteDecision.VETO]
        vetoed = len(veto_votes) > 0
        veto_reason = veto_votes[0].rationale if vetoed else None

        approved = (not vetoed) and (approvals >= self.quorum_required)

        return ConsensusOutcome(
            proposal_id=proposal_id,
            approved=approved,
            vetoed=vetoed,
            veto_reason=veto_reason,
            approvals=approvals,
            rejections=rejections,
            quorum_required=self.quorum_required,
            votes=votes
        )
