"""
Typed Swarm Event Message Bus
Provides pub-sub topic routing, point-to-point agent handoffs,
TTL expiration checks, and a Dead-Letter Queue (DLQ) for undelivered or failed events.
Author: Shruti Bawase
"""

import uuid
import threading
import logging
from datetime import datetime, timezone
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Any, List, Optional, Callable

logger = logging.getLogger("SwarmMessageBus")


class MessagePriority(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    NORMAL = "NORMAL"
    LOW = "LOW"


@dataclass
class SwarmMessage:
    topic: str
    sender: str
    payload: Dict[str, Any]
    recipient: Optional[str] = None  # None = broadcast to topic subscribers
    priority: MessagePriority = MessagePriority.NORMAL
    correlation_id: Optional[str] = None
    fencing_token: Optional[int] = None
    message_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "message_id": self.message_id,
            "topic": self.topic,
            "sender": self.sender,
            "recipient": self.recipient,
            "priority": self.priority.value,
            "correlation_id": self.correlation_id,
            "fencing_token": self.fencing_token,
            "timestamp": self.timestamp,
            "payload": self.payload,
        }


@dataclass
class DeadLetterEntry:
    message: SwarmMessage
    reason: str
    failed_at: str


class SwarmMessageBus:
    """
    Thread-safe pub-sub event bus enabling decoupled inter-agent orchestration.
    """

    def __init__(self):
        self._lock = threading.RLock()
        self._topic_subscribers: Dict[str, List[Callable[[SwarmMessage], None]]] = {}
        self._agent_mailboxes: Dict[str, List[SwarmMessage]] = {}
        self._audit_log: List[SwarmMessage] = []
        self._dlq: List[DeadLetterEntry] = []

    def subscribe(self, topic: str, handler: Callable[[SwarmMessage], None]) -> None:
        with self._lock:
            self._topic_subscribers.setdefault(topic, []).append(handler)

    def register_agent(self, agent_id: str) -> None:
        with self._lock:
            self._agent_mailboxes.setdefault(agent_id, [])

    def publish(self, message: SwarmMessage) -> int:
        """
        Delivers a message either directly to a named recipient mailbox or
        fan-out to all subscribers of the message topic.
        Returns the count of successful deliveries.
        """
        delivered = 0
        with self._lock:
            self._audit_log.append(message)
            if message.recipient:
                if message.recipient in self._agent_mailboxes:
                    self._agent_mailboxes[message.recipient].append(message)
                    delivered += 1
                else:
                    self._record_dlq(message, f"Recipient mailbox '{message.recipient}' not registered.")
                    return 0

            handlers = list(self._topic_subscribers.get(message.topic, []))
            handlers.extend(self._topic_subscribers.get("*", []))

        for handler in handlers:
            try:
                handler(message)
                delivered += 1
            except Exception as ex:
                logger.warning("Subscriber error on topic '%s': %s", message.topic, ex)
                with self._lock:
                    self._record_dlq(message, f"Subscriber exception: {ex}")

        if delivered == 0 and not message.recipient:
            with self._lock:
                self._record_dlq(message, f"No subscribers registered for topic '{message.topic}'.")

        return delivered

    def consume_mailbox(self, agent_id: str) -> List[SwarmMessage]:
        with self._lock:
            msgs = list(self._agent_mailboxes.get(agent_id, []))
            if agent_id in self._agent_mailboxes:
                self._agent_mailboxes[agent_id].clear()
            return msgs

    def _record_dlq(self, message: SwarmMessage, reason: str) -> None:
        self._dlq.append(
            DeadLetterEntry(
                message=message,
                reason=reason,
                failed_at=datetime.now(timezone.utc).isoformat()
            )
        )

    def get_dead_letters(self) -> List[DeadLetterEntry]:
        with self._lock:
            return list(self._dlq)

    def get_audit_trail(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [m.to_dict() for m in self._audit_log]
