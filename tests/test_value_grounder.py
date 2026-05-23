import pytest
from src.preprocessing.value_grounder import ValueGrounder
from src.preprocessing.models import GroundedValue, PreprocessingIssue

@pytest.fixture
def mock_schema_metadata():
    return {
        "db_id": "test_db",
        "schema_version": "1.0",
        "schema_hash": "abc123hash",
        "tables": [
            {
                "table_name": "t1",
                "description": "Table 1 description",
                "columns": [
                    {
                        "name": "c1",
                        "type": "string",
                        "is_categorical": True,
                        "safe_values": ["active", "suspended"],
                        "value_aliases": [
                            {"alias": "đang chạy", "value": "active", "operator": "="},
                            {"alias": "ngừng", "value": "suspended", "operator": "="}
                        ]
                    },
                    {
                        "name": "c_sensitive",
                        "type": "string",
                        "is_sensitive": True,
                        "safe_values": ["confidential_val"]
                    }
                ]
            }
        ]
    }

def test_val_01_exact_and_typed_matching(mock_schema_metadata):
    """TC_VAL_01: Match exact values and preserve types (numbers, string, boolean)."""
    grounder = ValueGrounder(mock_schema_metadata)
    # The grounder is initialized, call ground
    values, errors, warnings = grounder.ground("đang chạy")
    assert len(values) == 1
    assert isinstance(values[0], GroundedValue)
    assert values[0].grounded_value == "active"
    assert values[0].operator == "="

def test_val_02_pii_and_sensitive_shielding(mock_schema_metadata):
    """TC_VAL_02: Ensure sensitive columns are shielded and not grounded."""
    grounder = ValueGrounder(mock_schema_metadata)
    values, errors, warnings = grounder.ground("confidential_val")
    # Should not ground sensitive columns
    assert not any(v.column == "c_sensitive" for v in values)

def test_val_03_no_default_negation_mapping(mock_schema_metadata):
    """TC_VAL_03: Ensure negation is not implicitly inferred without negation_map."""
    grounder = ValueGrounder(mock_schema_metadata)
    # question containing negation words but no map exists
    values, errors, warnings = grounder.ground("không ngừng")
    # Check warning code is present or unhandled negation warning is added
    assert any(w.code == "WARN_VAL_UNSUPPORTED_NEGATION" for w in warnings)

def test_val_04_value_alias_ambiguity(mock_schema_metadata):
    """TC_VAL_04: High ambiguity in alias results in AMBIGUOUS_VALUE_ALIAS error."""
    # Modify schema to introduce duplicate aliases on different columns
    duplicate_schema = dict(mock_schema_metadata)
    duplicate_schema["tables"][0]["columns"].append({
        "name": "c2",
        "type": "string",
        "is_categorical": True,
        "safe_values": ["active"],
        "value_aliases": [
            {"alias": "đang chạy", "value": "active", "operator": "="}
        ]
    })
    grounder = ValueGrounder(duplicate_schema)
    values, errors, warnings = grounder.ground("đang chạy")
    assert any(e.code == "ERR_VAL_AMBIGUOUS" for e in errors)

def test_val_05_conflicting_values_detection(mock_schema_metadata):
    """TC_VAL_05: Conflicting logic maps raise CONFLICTING_GROUNDED_VALUES error."""
    grounder = ValueGrounder(mock_schema_metadata)
    # Trying to ground both 'active' and 'suspended' on same filter in conflicting way
    values, errors, warnings = grounder.ground("đang chạy ngừng")
    assert any(e.code == "ERR_VAL_CONFLICT" for e in errors)
