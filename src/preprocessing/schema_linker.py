from typing import Optional, List, Tuple
from src.preprocessing.models import LinkedSchema, GroundedValue, PreprocessingIssue

class SchemaLinker:
    """
    Computes lexical similarity, n-gram lexical overlap, rule-based matching, and relational boosts
    to prune the schema while strictly preserving necessary join keys and bridge tables.
    """
    def __init__(self, schema_metadata: dict, domain_config: Optional[dict] = None):
        self.schema_metadata = schema_metadata
        self.domain_config = domain_config or {}

    def link(self, question: str, grounded_values: List[GroundedValue]) -> Tuple[LinkedSchema, List[PreprocessingIssue], List[PreprocessingIssue]]:
        """
        Performs the link and pruning operation on the schema.
        Returns:
            A tuple of (linked_schema, list_of_errors, list_of_warnings).
        """
        raise NotImplementedError("SchemaLinker.link is not yet implemented.")
