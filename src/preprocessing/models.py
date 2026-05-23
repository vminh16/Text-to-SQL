from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union

@dataclass
class PreprocessingRequest:
    request_id: str
    raw_question: Any
    schema_metadata: dict
    domain_config: Optional[dict] = None

@dataclass
class NormalizedQuestion:
    raw_text: str
    normalized_text: str
    matching_text: str
    detected_abbreviations: List[Dict[str, Any]] = field(default_factory=list)
    ambiguous_terms: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

@dataclass
class GroundedValue:
    table: str
    column: str
    operator: str
    original_span: str
    normalized_span: str
    grounded_value: Union[str, int, float, bool, list]
    confidence: float
    match_type: str  # EXACT, ALIAS, FUZZY, REGEX, RULE
    source: str      # METADATA_CONFIG, DOMAIN_CONFIG, OFFLINE_DICTIONARY
    is_ambiguous: bool = False
    warnings: List[str] = field(default_factory=list)

@dataclass
class LinkedSchema:
    db_id: str
    schema_hash: str
    selected_tables: List[str]
    selected_columns: Dict[str, List[str]]
    required_join_keys: List[str] = field(default_factory=list)
    bridge_tables: List[str] = field(default_factory=list)
    fallback_used: bool = False
    confidence: float = 0.0
    selection_reasons: Dict[str, Any] = field(default_factory=dict)
    missing_foreign_key_warnings: List[str] = field(default_factory=list)

@dataclass
class OmittedItem:
    item_type: str  # table, column, safe_value, description, alias
    table: str
    column: Optional[str]
    reason: str
    score: float
    stage: str      # PruningStage

@dataclass
class SerializedPrompt:
    prompt_format_version: str
    serialized_text: str
    token_estimate: int
    tokenizer_name: str
    token_estimation_method: str  # HEURISTIC, EXACT_TOKENIZER
    escaped_question: str
    masked_question: str
    is_truncated: bool = False
    truncation_steps: List[str] = field(default_factory=list)
    omitted_items: List[OmittedItem] = field(default_factory=list)

@dataclass
class PreprocessingIssue:
    code: str
    severity: str    # FATAL, WARNING
    module: str
    message: str
    recoverable: bool
    details: Dict[str, Any] = field(default_factory=dict)

@dataclass
class PreprocessingResult:
    request_id: str
    status: str
    schema_hash: Optional[str] = None
    config_version: str = "2.3"
    normalized_question: Optional[NormalizedQuestion] = None
    grounded_values: List[GroundedValue] = field(default_factory=list)
    linked_schema: Optional[LinkedSchema] = None
    serialized_prompt: Optional[SerializedPrompt] = None
    contains_pii: bool = False
    raw_question_visible: bool = False
    warnings: List[PreprocessingIssue] = field(default_factory=list)
    errors: List[PreprocessingIssue] = field(default_factory=list)
    timings_ms: Dict[str, float] = field(default_factory=dict)
