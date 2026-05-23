import pytest
from src.preprocessing.normalizer import VietnameseNormalizer
from src.preprocessing.models import NormalizedQuestion

def test_norm_01_unicode_nfc():
    """TC_NORM_01: Unicode decomposed characters normalized to NFC."""
    # "Hoạt động" decomposed unicode
    decomposed = "Hoa\u0323t đo\u0302\u0323ng"
    normalizer = VietnameseNormalizer()
    res = normalizer.normalize(decomposed)
    assert isinstance(res, NormalizedQuestion)
    assert res.normalized_text == "Hoạt động"

def test_norm_02_mathematical_operators():
    """TC_NORM_02: Operators like >, <=, &, / are preserved."""
    question = "cột_A > 100 & cột_B <= 200 / cột_C"
    normalizer = VietnameseNormalizer()
    res = normalizer.normalize(question)
    assert ">" in res.normalized_text
    assert "<=" in res.normalized_text
    assert "&" in res.normalized_text
    assert "/" in res.normalized_text

def test_norm_03_whitespace_draining():
    """TC_NORM_03: Excess tabs, newlines, and double spaces drained."""
    question = "  câu   hỏi\tnhập  \n  liệu   "
    normalizer = VietnameseNormalizer()
    res = normalizer.normalize(question)
    assert res.normalized_text == "câu hỏi nhập liệu"

def test_norm_04_domain_abbreviation_match():
    """TC_NORM_04: Replaces neutral domain abbreviations from configs."""
    domain_config = {
        "abbreviations": {
            "qty": "quantity"
        }
    }
    question = "tổng qty của các mặt hàng"
    normalizer = VietnameseNormalizer(domain_config)
    res = normalizer.normalize(question)
    assert "quantity" in res.normalized_text
    assert "qty" not in res.normalized_text

def test_norm_05_abbreviation_ambiguity_warning():
    """TC_NORM_05: Detects ambiguous abbreviations and adds warnings without replacing."""
    domain_config = {
        "abbreviations": {
            "t": ["table_a", "table_b"]
        }
    }
    question = "thông tin t"
    normalizer = VietnameseNormalizer(domain_config)
    res = normalizer.normalize(question)
    assert "t" in res.normalized_text
    assert any("ambiguous" in w.lower() for w in res.warnings)
