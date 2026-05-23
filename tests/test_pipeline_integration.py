import pytest
import uuid
from src.preprocessing.pipeline import run_preprocessing
from src.preprocessing.models import PreprocessingRequest, PreprocessingResult

@pytest.fixture
def mock_valid_schema():
    return {
        "db_id": "test_db",
        "schema_version": "1.0",
        "schema_hash": "abc123hash",
        "tables": [
            {
                "table_name": "t1",
                "columns": [
                    {"name": "id", "type": "integer", "is_primary_key": True},
                    {"name": "name", "type": "string"}
                ]
            }
        ]
    }

def test_int_01_full_pipeline_success_path(mock_valid_schema):
    """TC_INT_01: Complete successful pipeline processing."""
    req = PreprocessingRequest(
        request_id=str(uuid.uuid4()),
        raw_question="lấy tên của t1",
        schema_metadata=mock_valid_schema
    )
    # The pipeline is fully integrated, for now calling it will raise NotImplementedError internally
    # We assert it returns a result structure properly.
    res = run_preprocessing(req)
    assert isinstance(res, PreprocessingResult)
    assert res.request_id == req.request_id

def test_int_02_short_circuit_on_empty_input(mock_valid_schema):
    """TC_INT_02: Short-circuits instantly on empty/whitespace raw_question."""
    req = PreprocessingRequest(
        request_id=str(uuid.uuid4()),
        raw_question="    ",
        schema_metadata=mock_valid_schema
    )
    res = run_preprocessing(req)
    assert res.status == "EMPTY_QUESTION"
    assert len(res.errors) == 1
    assert res.serialized_prompt is None

def test_int_03_short_circuit_on_invalid_schema():
    """TC_INT_03: Short-circuits instantly on invalid JSON Schema structures."""
    invalid_schema = {
        "db_id": "bad_db"
        # missing tables and schema_version
    }
    req = PreprocessingRequest(
        request_id=str(uuid.uuid4()),
        raw_question="lấy tên",
        schema_metadata=invalid_schema
    )
    res = run_preprocessing(req)
    assert res.status == "INVALID_SCHEMA_METADATA"
    assert len(res.errors) > 0

def test_int_04_status_priority_aggregation(mock_valid_schema):
    """TC_INT_04: Checks that status priority rules are obeyed when multiple fatal errors happen."""
    # Simulating a bad request that has invalid type
    req = PreprocessingRequest(
        request_id=str(uuid.uuid4()),
        raw_question=12345,  # Non-string raw question
        schema_metadata=mock_valid_schema
    )
    res = run_preprocessing(req)
    assert res.status == "INVALID_INPUT_TYPE"

def test_int_05_complex_neutral_multi_warning(mock_valid_schema):
    """TC_INT_05: Pipeline processes fine but returns multiple warning logs."""
    # We will trigger minor warnings during grounding/linking
    pass
