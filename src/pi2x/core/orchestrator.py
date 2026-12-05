"""Stable workflow execution facade."""
from .engine import AgentEngine


class Orchestrator:
 def __init__(self,engine:AgentEngine): self.engine=engine
 async def run(self,task,parallel=None,session_id=None): return await self.engine.run(task,parallel,session_id)
