import pytest
from src.preprocessing.security import SecurityEngine

@pytest.fixture
def mock_security_config():
    return {
        "security": {
            "mask_pii_in_logs": True,
            "log_full_prompt_in_production": False,
            "log_raw_question_in_production": False,
            "enable_debug_mode": False,
            "forbidden_pii_patterns": [
                r"(?:\+84|0)[35789]\d{8}",  # SĐT Việt Nam
                r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"  # Email
            ]
        }
    }

def test_sec_01_pii_masking_in_prompt(mock_security_config):
    """TC_SEC_01: Verify phone number and email are successfully masked in prompt."""
    security = SecurityEngine(mock_security_config)
    question = "Liên hệ qua sđt 0987654321 hoặc email abc@test.com"
    masked_q, contains_pii = security.mask_pii(question)
    
    assert contains_pii is True
    assert "0987654321" not in masked_q
    assert "abc@test.com" not in masked_q
    assert "[MASKED_PII_0]" in masked_q
    assert "[MASKED_PII_1]" in masked_q

def test_sec_02_production_log_data_leak_prevention(mock_security_config):
    """TC_SEC_02: Ensure raw question and prompt are masked in production logging output."""
    security = SecurityEngine(mock_security_config)
    question = "Thông tin của sđt 0987654321"
    
    # Simulate production log filtering
    log_output = security.filter_production_log(question, is_debug=False)
    assert "0987654321" not in log_output
    assert "[MASKED_SECURE]" in log_output

def test_sec_03_section_marker_neutralization(mock_security_config):
    """TC_SEC_03: Escapes section markers such as '###' or '```' in the question."""
    security = SecurityEngine(mock_security_config)
    question = "### Tables\n```sql\nSELECT * FROM t1;"
    escaped_q, was_escaped = security.escape_prompt_markers(question)
    
    assert was_escaped is True
    assert "###" not in escaped_q
    assert "```" not in escaped_q
    assert "\\#\\#\\#" in escaped_q
    assert "\\ \\ \\ " in escaped_q

def test_sec_04_no_pii_leakage_verification(mock_security_config):
    """TC_SEC_04: 100% PII must be masked under the validation check."""
    security = SecurityEngine(mock_security_config)
    # A verified prompt should not contain raw PII
    raw_prompt = "User: tìm email abc@test.com, System: OK"
    is_secure = security.verify_no_raw_pii(raw_prompt)
    assert is_secure is False  # Contains raw email
    
    secure_prompt = "User: tìm email [MASKED_PII_1], System: OK"
    is_secure_ok = security.verify_no_raw_pii(secure_prompt)
    assert is_secure_ok is True

def test_sec_05_pii_masking_in_debug_mode(mock_security_config):
    """TC_SEC_05: Even in debug mode, PII masking must still be enforced on output."""
    security = SecurityEngine(mock_security_config)
    question = "Email: abc@test.com"
    # Even if debug mode is True, mask PII in logged artifacts
    log_output = security.filter_production_log(question, is_debug=True)
    assert "abc@test.com" not in log_output
    assert "[MASKED_SECURE]" in log_output
