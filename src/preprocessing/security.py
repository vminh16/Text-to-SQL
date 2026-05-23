import re
from typing import Optional, Tuple, List

class SecurityEngine:
    """
    Scans for PII (Personal Identifiable Information) and masks it before building prompts.
    Also handles detection of unescaped prompt injection payloads and production log shielding.
    Acts in a strictly domain-agnostic manner.
    """
    def __init__(self, domain_config: Optional[dict] = None):
        self.domain_config = domain_config or {}

    def mask_pii(self, text: str) -> Tuple[str, bool]:
        """
        Scans text for phone numbers, emails, and sensitive identifiers.
        Returns:
            A tuple of (masked_text, contains_pii).
        """
        contains_pii = False
        masked_text = text
        
        security_config = self.domain_config.get("security", {})
        patterns = security_config.get("forbidden_pii_patterns", [])
        
        # Default standard patterns if not supplied by config
        if not patterns:
            patterns = [
                r"\b(?:\+84|0)[35789]\d{8}\b",                         # SĐT VN
                r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"  # Email
            ]
            
        for i, pattern_str in enumerate(patterns):
            try:
                pattern = re.compile(pattern_str)
                matches = pattern.findall(masked_text)
                if matches:
                    contains_pii = True
                    for match in set(matches):
                        match_str = match if isinstance(match, str) else match[0]
                        masked_text = masked_text.replace(match_str, f"[MASKED_PII_{i}]")
            except Exception:
                # Silently ignore invalid regex patterns to remain robust
                pass
                
        return masked_text, contains_pii

    def escape_prompt_markers(self, text: str) -> Tuple[str, bool]:
        """
        Escapes dangerous section markers and markdown elements to prevent prompt injection.
        Returns:
            A tuple of (escaped_text, was_escaped).
        """
        escaped_text = text
        was_escaped = False
        
        # Markers to scan
        markers = {
            "###": "\\#\\#\\#",
            "```": "\\ \\ \\ ",
            "[SQL]": "(SQL)",
            "<SQL>": "(SQL)"
        }
        
        for marker, replacement in markers.items():
            if marker in escaped_text:
                was_escaped = True
                escaped_text = escaped_text.replace(marker, replacement)
                
        return escaped_text, was_escaped

    def verify_escaped_markers(self, text: str) -> bool:
        """
        Verifies that no unescaped dangerous prompt markers remain in the text.
        Returns:
            True if secure (no markers), False otherwise.
        """
        dangerous_markers = ["###", "```", "[SQL]", "<SQL>"]
        for marker in dangerous_markers:
            if marker in text:
                return False
        return True

    def verify_no_raw_pii(self, text: str) -> bool:
        """
        Verifies that no raw PII remains unmasked in the text.
        Returns:
            True if secure (no PII), False otherwise.
        """
        security_config = self.domain_config.get("security", {})
        patterns = security_config.get("forbidden_pii_patterns", [])
        
        if not patterns:
            patterns = [
                r"\b(?:\+84|0)[35789]\d{8}\b",
                r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"
            ]
            
        for pattern_str in patterns:
            try:
                pattern = re.compile(pattern_str)
                if pattern.search(text):
                    return False
            except Exception:
                pass
        return True

    def filter_production_log(self, log_message: str, is_debug: bool = False) -> str:
        """
        Filters out sensitive PII data and raw prompt context before writing to production logs.
        """
        # Even in debug mode, mask raw question PII if configured
        security_config = self.domain_config.get("security", {})
        mask_pii_in_logs = security_config.get("mask_pii_in_logs", True)
        
        filtered = log_message
        if mask_pii_in_logs:
            # We apply regex masking and replace with [MASKED_SECURE] to avoid any leaks
            patterns = security_config.get("forbidden_pii_patterns", [])
            if not patterns:
                patterns = [
                    r"\b(?:\+84|0)[35789]\d{8}\b",
                    r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"
                ]
                
            for pattern_str in patterns:
                try:
                    pattern = re.compile(pattern_str)
                    matches = pattern.findall(filtered)
                    for match in set(matches):
                        match_str = match if isinstance(match, str) else match[0]
                        filtered = filtered.replace(match_str, "[MASKED_SECURE]")
                except Exception:
                    pass
                    
        return filtered
