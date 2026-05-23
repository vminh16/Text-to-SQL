import re
import unicodedata
from typing import Optional, List, Dict, Any
from src.preprocessing.models import NormalizedQuestion

class VietnameseNormalizer:
    """
    Normalizes Vietnamese questions using NFC unicode normalization, whitespace drenching,
    punctuation formatting, and dynamic abbreviation mapping.
    Acts in a strictly domain-agnostic manner.
    """
    def __init__(self, domain_config: Optional[dict] = None):
        self.domain_config = domain_config or {}

    def normalize_unicode(self, text: str) -> str:
        """
        Converts text into standard Unicode NFC form.
        """
        return unicodedata.normalize("NFC", text)

    def clean_whitespace(self, text: str) -> str:
        """
        Removes tabs, raw newlines, carriage returns, and collapses consecutive spaces into a single space.
        """
        cleaned = re.sub(r'\s+', ' ', text)
        return cleaned.strip()

    def clean_punctuation(self, text: str) -> str:
        """
        Removes noisy punctuation characters while strictly preserving mathematical/logical
        comparison operators and structure tokens: >, <, =, %, ., -, /
        """
        # Replaces noisy punctuation with a single space to prevent accidental word merges
        cleaned = re.sub(r'[?!;:,\[\]{}()"\']', ' ', text)
        return cleaned

    def replace_abbreviations(self, text: str) -> tuple[str, List[Dict[str, Any]], List[str], List[str]]:
        """
        Replaces case-insensitive abbreviations defined in domain_config,
        strictly tracking and alerting for ambiguous abbreviations.
        Returns:
            A tuple of (replaced_text, detected_abbreviations, ambiguous_terms, warnings).
        """
        detected_abbreviations = []
        ambiguous_terms = []
        warnings = []
        
        abbreviations = self.domain_config.get("abbreviations", {})
        if not abbreviations:
            return text, detected_abbreviations, ambiguous_terms, warnings

        # Iterating through sorted abbreviations by length descending to match longest first
        for abbr, replacement in sorted(abbreviations.items(), key=lambda item: len(item[0]), reverse=True):
            pattern = re.compile(r'\b' + re.escape(abbr) + r'\b', re.IGNORECASE)
            
            if pattern.search(text):
                # Detect ambiguity
                if isinstance(replacement, list) and len(replacement) > 1:
                    ambiguous_terms.append(abbr)
                    warnings.append(f"Ambiguous abbreviation detected: '{abbr}' can mean {replacement}. Keeping original.")
                elif isinstance(replacement, str):
                    # Safe single mapping
                    text = pattern.sub(replacement, text)
                    detected_abbreviations.append({
                        "abbreviation": abbr,
                        "replacement": replacement
                    })
                    
        return text, detected_abbreviations, ambiguous_terms, warnings

    def remove_accents(self, text: str) -> str:
        """
        Helper method to strip diacritics and convert to ASCII-equivalent characters
        for the internal matching_text layer.
        """
        nfd_form = unicodedata.normalize('NFD', text)
        char_list = []
        for char in nfd_form:
            if not unicodedata.combining(char):
                if char == 'đ':
                    char_list.append('d')
                elif char == 'Đ':
                    char_list.append('D')
                else:
                    char_list.append(char)
        return "".join(char_list)

    def normalize(self, raw_text: str) -> NormalizedQuestion:
        """
        Coordinates the sequential normalization pipeline.
        Ensures Raw question is preserved intact.
        """
        # Chặng 1.1: Unicode NFC Normalization
        text = self.normalize_unicode(raw_text)
        
        # Chặng 1.2: Punctuation normalization
        text = self.clean_punctuation(text)
        
        # Chặng 1.3: Collapsing whitespaces
        text = self.clean_whitespace(text)
        
        # Chặng 1.4: Abbreviation handling
        text, detected_abbrs, ambiguous_terms, warnings = self.replace_abbreviations(text)
        
        # Reclean whitespace in case abbreviation replacement introduced new spaces
        normalized_text = self.clean_whitespace(text)
        
        # Chặng 1.5: Accentless and lowercase casefolded matching text creation
        matching_text = self.remove_accents(normalized_text).lower()
        
        return NormalizedQuestion(
            raw_text=raw_text,
            normalized_text=normalized_text,
            matching_text=matching_text,
            detected_abbreviations=detected_abbrs,
            ambiguous_terms=ambiguous_terms,
            warnings=warnings
        )
