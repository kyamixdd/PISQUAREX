"""Typed task state and task records."""
from dataclasses import dataclass, field
from enum import StrEnum


class TaskState(StrEnum):
 PENDING="pending"; RUNNING="running"; COMPLETED="completed"; BLOCKED="blocked"; FAILED="failed"
@dataclass(slots=True)
class TaskSpec:
 id:str
 agent:str
 description:str
 depends_on:list[str]=field(default_factory=list)
 files:list[str]=field(default_factory=list)
 requirement_ids:list[str]=field(default_factory=list)
