"""Pydantic schemas matching docs/API_CONTRACT.md exactly."""
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

LanguageCode = Literal["en", "hi", "bn", "as", "te"]
LanguageChoice = Literal["auto", "en", "hi", "bn", "as", "te"]

ErrorType = Literal[
    "spelling", "grammar", "punctuation", "sentence_structure",
    "repeated_word", "formatting", "numerical_consistency",
    "cross_language", "meaning_risk",
]
Severity = Literal["low", "medium", "high", "critical"]
VerificationStatus = Literal[
    "APPROVED", "REJECTED", "HUMAN_REVIEW_REQUIRED", "NOT_VERIFIED"
]


class SourceLocation(BaseModel):
    kind: Literal["paragraph", "table_cell", "pdf_page"]
    paragraph_id: Optional[int] = None
    table_index: Optional[int] = None
    row_index: Optional[int] = None
    cell_index: Optional[int] = None
    cell_paragraph_index: Optional[int] = None
    page_number: Optional[int] = None
    label: str = ""


class Finding(BaseModel):
    error_id: str
    document_index: int = 0
    paragraph_id: int
    original_text: str
    suggested_text: str
    error_type: ErrorType
    explanation: str = ""
    language: str = "en"
    severity: Severity = "medium"
    start_offset: int = 0
    end_offset: int = 0
    source_agent: Literal["proofreading", "consistency", "verification"]
    verification_status: VerificationStatus = "NOT_VERIFIED"
    verification_reason: str = ""
    user_status: Literal["pending", "accepted", "rejected"] = "pending"
    source_location: Optional[SourceLocation] = None
    protected_information: List[str] = Field(default_factory=list)
    manual_resolution: Optional[dict] = None


class DiscrepancyValue(BaseModel):
    document_index: int
    filename: str
    language: str
    value: str
    passage: str
    paragraph_id: int


class Discrepancy(BaseModel):
    discrepancy_id: str
    kind: Literal[
        "amount", "date", "percentage", "age_limit", "identifier",
        "missing_information", "contradiction",
    ]
    severity: Severity = "high"
    explanation: str = ""
    values: List[DiscrepancyValue] = Field(default_factory=list)


class MeaningItem(BaseModel):
    error_id: str
    original_sentence: str
    proposed_correction: str
    decision: Literal["APPROVED", "REJECTED", "HUMAN_REVIEW_REQUIRED"]
    reason: str = ""
    protected_information: List[str] = Field(default_factory=list)
    manual_resolution: Optional[dict] = None


class ProofreadingItem(BaseModel):
    """One correction as returned by the LLM (validated before use)."""
    paragraph_id: int
    original_text: str
    suggested_text: str
    error_type: str = "grammar"
    explanation: str = ""
    language: str = "en"
    severity: str = "medium"
    start_offset: int = 0
    end_offset: int = 0


class UploadTextRequest(BaseModel):
    text: str
    filename: Optional[str] = None
    mode: str = "single"
    language: str = "auto"


class AnalyzeRequest(BaseModel):
    document_id: str


class AcceptRejectRequest(BaseModel):
    error_id: Optional[str] = None
    error_ids: Optional[List[str]] = None


class ResolveRequest(BaseModel):
    error_id: str
    decision: Literal["accept", "reject"]
    note: Optional[str] = None


class TestUnsafeRequest(BaseModel):
    original_sentence: str
    proposed_correction: str


class UploadFileInfo(BaseModel):
    """One file in the upload response."""
    filename: str
    size: int
    content_type: str = ""
    detected_language: str = "en"      # auto-detected dominant script
    detected_languages: List[str] = Field(default_factory=list)
    language: str = "en"               # effective language
    paragraph_count: int = 0
    word_count: int = 0
    status: str = "uploaded"


class ComparisonEntry(BaseModel):
    document_index: int
    filename: str
    language: str
    paragraph_id: int
    text: str
    similarity: Optional[float] = None


class MatchedSection(BaseModel):
    section_id: str
    status: Literal["matched", "missing", "additional"]
    similarity: float = 0.0
    alignment_status: str = "matched"
    missing_document_indexes: List[int] = Field(default_factory=list)
    entries: List[ComparisonEntry] = Field(default_factory=list)


class ComparisonResult(BaseModel):
    """Dedicated comparison-page payload in GET results.

    reference_index is the user's chosen reference (-1 = none);
    anchor_document_index is the grouping anchor actually used.
    Neither is assumed to be the correct version."""
    reference_index: int = -1
    anchor_document_index: int = 0
    method: str = ""
    matched_sections: List[MatchedSection] = Field(default_factory=list)
