"""Shared LangGraph state for one analysis run."""
import operator
from typing import Annotated, List, Optional, TypedDict


def _merge_dicts(left: dict, right: dict) -> dict:
    merged = dict(left or {})
    merged.update(right or {})
    return merged


class AnalysisState(TypedDict, total=False):
    document_id: Optional[str]
    mode: str
    language_override: str
    reference_index: int     # comparison reference; -1 = none chosen
    reference_index: int     # comparison reference; -1 = none chosen
    files: List[dict]            # stored file records (with paths)
    documents: List[dict]        # extracted documents
    chunks: List[dict]           # paragraph batches for the agents
    proofreading_findings: List[dict]
    consistency_findings: List[dict]
    discrepancies: List[dict]
    findings: List[dict]         # merged, verified findings
    meaning_protection: List[dict]
    alignment: dict
    rejected_feedback: List[dict]
    retry_count: int
    ai_available: bool
    ai_message: str
    # Reducers: parallel proofreading/consistency branches both write
    # these keys in the same step.
    agent_messages: Annotated[dict, _merge_dicts]
    skipped_agents: Annotated[List[str], operator.add]
    error: Optional[str]
