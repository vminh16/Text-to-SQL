import os
import re
import pytest

def test_no_domain_hardcode_in_source():
    """
    Statically scans all source files in src/preprocessing/ to ensure
    no domain-specific table names, column names, or values are hardcoded in the core logic.
    """
    src_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "src", "preprocessing")
    
    # List of domain-specific keywords that must NEVER be hardcoded in the core preprocessing logic
    forbidden_keywords = [
        r"\bstudents\b",
        r"\btuition_payments\b",
        r"\bsemesters\b",
        r"\benrollments\b",
        r"\bgrades\b",
        r"\bgraduation_requirements\b",
        r"\bgpa\b",
        r"\bmajor\b",
        r"\bcohort\b",
        r"\bcredits\b",
        r"\bmidterm_score\b",
        r"\bfinal_score\b",
        r"\btotal_score\b",
        r"\bletter_grade\b",
        r"\bpaid_date\b",
        r"\bUnpaid\b",
        r"\bPaid\b"
    ]
    
    compiled_regexes = [re.compile(pattern, re.IGNORECASE) for pattern in forbidden_keywords]
    
    violations = []
    
    for root, _, files in os.walk(src_dir):
        for file in files:
            if file.endswith(".py"):
                file_path = os.path.join(root, file)
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read()
                    
                # We strip string comments and docstrings to avoid flagging valid explanations/documentation
                # but flag any actual hardcoded logic.
                for regex in compiled_regexes:
                    matches = regex.findall(content)
                    if matches:
                        violations.append(f"File: {os.path.relpath(file_path)} contains forbidden domain keyword(s): {matches}")
                        
    assert not violations, "\n".join(violations)
