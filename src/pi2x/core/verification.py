"""Independent verification evidence ledger."""
from dataclasses import dataclass, field
from enum import StrEnum


class EvidenceState(StrEnum):
 PASS="PASS"; FAIL="FAIL"; BLOCKED="BLOCKED"; NOT_RUN="NOT_RUN"; NOT_VERIFIED="NOT_VERIFIED"
@dataclass(slots=True)
class VerificationRecord:
 requirement_id:str
 criterion:str
 state:EvidenceState=EvidenceState.NOT_VERIFIED
 evidence:list[str]=field(default_factory=list)
 notes:str=""
class VerificationLedger:
 def __init__(self): self.records=[]
 def add(self,record):
  if any(x.requirement_id==record.requirement_id for x in self.records): raise ValueError("Duplicate requirement ID")
  self.records.append(record)
 def record(self,requirement_id,state,evidence,notes=""):
  item=next((x for x in self.records if x.requirement_id==requirement_id),None)
  if item is None: raise KeyError(requirement_id)
  item.state=EvidenceState(state)
  if evidence: item.evidence.append(evidence)
  item.notes=notes
 def summary(self):
  counts={s.value:sum(x.state==s for x in self.records) for s in EvidenceState}
  return {"total":len(self.records),"counts":counts,"release_status":"READY" if self.records and all(x.state==EvidenceState.PASS for x in self.records) else "NOT_VERIFIED"}
