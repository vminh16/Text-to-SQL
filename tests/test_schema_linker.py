import pytest
from src.preprocessing.schema_linker import SchemaLinker
from src.preprocessing.models import LinkedSchema, GroundedValue, PreprocessingIssue

@pytest.fixture
def mock_schema_metadata():
    return {
        "db_id": "test_db",
        "schema_version": "1.0",
        "schema_hash": "abc123hash",
        "tables": [
            {
                "table_name": "t1",
                "description": "Information about table 1",
                "columns": [
                    {"name": "id", "type": "integer", "is_primary_key": True},
                    {"name": "name", "type": "string"}
                ]
            },
            {
                "table_name": "t2",
                "description": "Information about table 2",
                "columns": [
                    {"name": "id", "type": "integer", "is_primary_key": True},
                    {"name": "t1_id", "type": "integer"}
                ]
            },
            {
                "table_name": "t_bridge",
                "description": "Bridge table connecting t1 and t2",
                "columns": [
                    {"name": "t1_id", "type": "integer"},
                    {"name": "t2_id", "type": "integer"}
                ]
            }
        ],
        "foreign_keys": [
            {"from_table": "t2", "from_column": "t1_id", "to_table": "t1", "to_column": "id"},
            {"from_table": "t_bridge", "from_column": "t1_id", "to_table": "t1", "to_column": "id"},
            {"from_table": "t_bridge", "from_column": "t2_id", "to_table": "t2", "to_column": "id"}
        ]
    }

def test_sch_01_lexical_scorer_verification(mock_schema_metadata):
    """TC_SCH_01: Verify lexical scoring and score normalization to [0,1]."""
    linker = SchemaLinker(mock_schema_metadata)
    linked_schema, errors, warnings = linker.link("thông tin table t1", [])
    assert isinstance(linked_schema, LinkedSchema)
    assert "t1" in linked_schema.selected_tables
    assert 0.0 <= linked_schema.confidence <= 1.0

def test_sch_02_weights_auto_normalization(mock_schema_metadata):
    """TC_SCH_02: Check that weights sum to != 1.0 is normalized with warning."""
    domain_config = {
        "schema_linking": {
            "weights": {
                "lexical": 0.5,
                "char_ngram": 0.5,
                "rule": 0.5,
                "relation": 0.5
            }
        }
    }
    linker = SchemaLinker(mock_schema_metadata, domain_config)
    linked_schema, errors, warnings = linker.link("query", [])
    assert any(w.code == "WARN_SCH_WEIGHTS_NORMALIZED" for w in warnings)

def test_sch_03_join_path_and_bridge_table_preservation(mock_schema_metadata):
    """TC_SCH_03: Verify that PK/FK and bridge tables are preserved even with low scores."""
    linker = SchemaLinker(mock_schema_metadata)
    # Selected t1 and t2, they are connected via t_bridge.
    # Bridge table t_bridge must be kept.
    linked_schema, errors, warnings = linker.link("t1 và t2", [])
    assert "t_bridge" in linked_schema.selected_tables
    assert "t_bridge" in linked_schema.bridge_tables

def test_sch_04_missing_foreign_keys_warning(mock_schema_metadata):
    """TC_SCH_04: Missing FK definition at root triggers missing FK warning."""
    bad_schema = dict(mock_schema_metadata)
    bad_schema["foreign_keys"] = []
    linker = SchemaLinker(bad_schema)
    linked_schema, errors, warnings = linker.link("t1 và t2", [])
    assert any(w.code == "WARN_SCH_MISSING_FOREIGN_KEYS" for w in warnings)

def test_sch_05_safe_expanded_schema_fallback(mock_schema_metadata):
    """TC_SCH_05: Safe expanded schema fallback used when confidence < 0.15."""
    domain_config = {
        "schema_linking": {
            "threshold_linking": 0.15,
            "fallback_allowlist": ["t1"]
        }
    }
    linker = SchemaLinker(mock_schema_metadata, domain_config)
    # query completely unrelated to the tables
    linked_schema, errors, warnings = linker.link("hoàn toàn không liên quan", [])
    assert linked_schema.fallback_used is True
    assert any(w.code == "WARN_SCH_SAFE_FALLBACK_USED" for w in warnings)
