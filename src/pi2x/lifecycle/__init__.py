"""Dynamic agent workforce and lifecycle management."""
from .manager import (
    STATES,
    AgentLifecycleManager,
    DynamicAgentSource,
    LifecycleError,
)
from .roster import ROSTER, mur_id_for

__all__ = [
    "ROSTER",
    "STATES",
    "AgentLifecycleManager",
    "DynamicAgentSource",
    "LifecycleError",
    "mur_id_for",
]
