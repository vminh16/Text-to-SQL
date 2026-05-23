from typing import Optional, List, Tuple
from src.preprocessing.models import SerializedPrompt, LinkedSchema, GroundedValue, PreprocessingIssue

class RichSchemaSerializer:
    """
    Serializes a pruned schema and safe grounded values into a deterministic relevance-first prompt.
    Applies strict escaping of markdown markers and handles deterministic budget truncation.
    """
    def __init__(self, schema_metadata: dict, domain_config: Optional[dict] = None):
        self.schema_metadata = schema_metadata
        self.domain_config = domain_config or {}

    def serialize(self, linked_schema: LinkedSchema, grounded_values: List[GroundedValue], masked_question: str) -> Tuple[SerializedPrompt, List[PreprocessingIssue], List[PreprocessingIssue]]:
        """
        Assembles, escapes, and truncates the final Rich Schema prompt.
        Returns:
            A tuple of (serialized_prompt, list_of_errors, list_of_warnings).
        """
        raise NotImplementedError("RichSchemaSerializer.serialize is not yet implemented.")
