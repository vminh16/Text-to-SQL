import re
from typing import Optional, List, Tuple, Dict, Any
from src.preprocessing.models import GroundedValue, PreprocessingIssue

class ValueGrounder:
    """
    Performs offline Value Grounding using metadata and configurations.
    Uses lightweight CPU-only multilingual embeddings for semantic mapping
    with a graceful fallback to clean lexical fuzzy matching.
    """
    def __init__(self, schema_metadata: dict, domain_config: Optional[dict] = None):
        self.schema_metadata = schema_metadata or {}
        self.domain_config = domain_config or {}
        self.model = None
        self._value_index = {}
        self._init_embedding_model()
        self._build_value_index()

    def _init_embedding_model(self):
        """
        Attempts to load the lightweight multilingual embedding model on CPU.
        Gracefully falls back to None if libraries or models are missing.
        """
        try:
            from sentence_transformers import SentenceTransformer
            # Load model strictly on CPU to occupy 0 VRAM
            self.model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2", device="cpu")
        except Exception:
            # Degrade gracefully to lexical matching if model/libraries are unavailable
            self.model = None

    def _build_value_index(self):
        """
        Pre-computes and caches embeddings for all value aliases and safe values in the schema.
        Done once upon initialization in a batch call to avoid N*M encodes per query.
        """
        self._value_index = {}
        if not self.model:
            return

        all_texts = set()
        tables = self.schema_metadata.get("tables", [])
        for table_meta in tables:
            for col in table_meta.get("columns", []):
                # Skip sensitive columns to prevent leaks
                if col.get("is_sensitive", False):
                    continue
                # Add aliases
                for item in col.get("value_aliases", []):
                    alias_text = item.get("alias")
                    if alias_text:
                        all_texts.add(alias_text)
                # Add categorical safe values
                if col.get("is_categorical", False):
                    for s_val in col.get("safe_values", []):
                        all_texts.add(str(s_val))

        if not all_texts:
            return

        list_of_texts = list(all_texts)
        try:
            # Batch encode all unique texts once
            embeddings = self.model.encode(list_of_texts)
            # Map text back to its embedding vector
            self._value_index = {text: emb for text, emb in zip(list_of_texts, embeddings)}
        except Exception:
            self._value_index = {}

    def _extract_candidate_phrases(self, question: str) -> List[str]:
        """
        Extracts all unigrams, bigrams, and trigrams from the question using a sliding window.
        """
        words = question.strip().split()
        phrases = []
        n = len(words)
        for size in [1, 2, 3]:
            for i in range(n - size + 1):
                phrase = " ".join(words[i:i+size])
                if phrase not in phrases:
                    phrases.append(phrase)
        return phrases

    def _calculate_cosine_similarity(self, vec_a, vec_b) -> float:
        """Calculates cosine similarity between two vectors."""
        import numpy as np
        dot_product = np.dot(vec_a, vec_b)
        norm_a = np.linalg.norm(vec_a)
        norm_b = np.linalg.norm(vec_b)
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        return float(dot_product / (norm_a * norm_b))

    def _fuzzy_similarity(self, s1: str, s2: str) -> float:
        """
        Simple token-based Jaccard similarity fallback to match text
        character-level overlaps when embedding model is missing.
        """
        w1 = set(re.findall(r'\w+', s1.lower()))
        w2 = set(re.findall(r'\w+', s2.lower()))
        if not w1 or not w2:
            return 0.0
        return len(w1.intersection(w2)) / len(w1.union(w2))

    def ground(self, question: str) -> Tuple[List[GroundedValue], List[PreprocessingIssue], List[PreprocessingIssue]]:
        """
        Scans normalized question to extract and match values against metadata.
        Returns:
            A tuple of (list_of_grounded_values, list_of_errors, list_of_warnings).
        """
        grounded_values = []
        errors = []
        warnings = []
        
        # Read parameters from config
        val_config = self.domain_config.get("value_grounding", {})
        fuzzy_threshold = val_config.get("fuzzy_threshold", 0.85)
        embedding_threshold = val_config.get("embedding_threshold", 0.60) # Dedicated cross-lingual threshold
        ambiguity_margin = val_config.get("ambiguity_margin", 0.20)
        
        # Safety Check: Guard against PII or empty queries
        if not question or not question.strip():
            return grounded_values, errors, warnings

        # Extract all candidate unigrams, bigrams, and trigrams
        phrases = self._extract_candidate_phrases(question)
        
        # Batch encode all candidate phrases once
        phrase_embs = []
        if self.model and phrases:
            try:
                phrase_embs = self.model.encode(phrases)
            except Exception:
                phrase_embs = []

        tables = self.schema_metadata.get("tables", [])
        potential_matches: Dict[str, List[Dict[str, Any]]] = {}

        for table_meta in tables:
            # Skip sensitive tables
            if table_meta.get("is_sensitive", False):
                continue
                
            table_name = table_meta.get("table_name")
            columns = table_meta.get("columns", [])
            
            for col in columns:
                # Shield sensitive columns
                if col.get("is_sensitive", False):
                    continue
                    
                col_name = col.get("name")
                value_aliases = col.get("value_aliases", [])
                safe_values = col.get("safe_values", [])
                is_categorical = col.get("is_categorical", False)

                # Process defined aliases (Monolingual matching)
                for item in value_aliases:
                    alias_text = item.get("alias")
                    target_value = item.get("value")
                    op = item.get("operator", "=")
                    is_negation = item.get("is_negation", False)
                    match_type = item.get("match_type", "ALIAS")
                    source = item.get("source", "METADATA_CONFIG")

                    # Retrieve pre-computed embedding from cache index
                    alias_emb = self._value_index.get(alias_text)

                    similarity = 0.0
                    if alias_emb is not None and len(phrase_embs) > 0:
                        # Max similarity over all candidate phrases
                        similarities = [self._calculate_cosine_similarity(p_emb, alias_emb) for p_emb in phrase_embs]
                        similarity = max(similarities) if similarities else 0.0
                    else:
                        # Fallback fuzzy matching over all candidate phrases
                        similarities = [self._fuzzy_similarity(p, alias_text) for p in phrases]
                        similarity = max(similarities) if similarities else 0.0

                    if alias_text.lower() in question.lower() or similarity >= fuzzy_threshold:
                        confidence = 1.0 if alias_text.lower() in question.lower() else similarity
                        
                        match_info = {
                            "table": table_name,
                            "column": col_name,
                            "operator": op,
                            "original_span": alias_text,
                            "normalized_span": alias_text,
                            "grounded_value": target_value,
                            "confidence": confidence,
                            "match_type": match_type,
                            "source": source,
                            "is_negation": is_negation
                        }
                        
                        key = f"{table_name}.{col_name}"
                        if key not in potential_matches:
                            potential_matches[key] = []
                        potential_matches[key].append(match_info)

                # Process safe values for categorical columns (Cross-lingual matching)
                if is_categorical:
                    for s_val in safe_values:
                        s_val_str = str(s_val)
                        
                        # Retrieve pre-computed embedding from cache index
                        s_emb = self._value_index.get(s_val_str)

                        similarity = 0.0
                        if s_emb is not None and len(phrase_embs) > 0:
                            similarities = [self._calculate_cosine_similarity(p_emb, s_emb) for p_emb in phrase_embs]
                            similarity = max(similarities) if similarities else 0.0
                        else:
                            similarities = [self._fuzzy_similarity(p, s_val_str) for p in phrases]
                            similarity = max(similarities) if similarities else 0.0

                        # Use separate embedding_threshold (default 0.60) for cross-lingual safe values
                        if s_val_str.lower() in question.lower() or similarity >= embedding_threshold:
                            confidence = 1.0 if s_val_str.lower() in question.lower() else similarity
                            match_info = {
                                "table": table_name,
                                "column": col_name,
                                "operator": "=",
                                "original_span": s_val_str,
                                "normalized_span": s_val_str,
                                "grounded_value": s_val,
                                "confidence": confidence,
                                "match_type": "FUZZY",
                                "source": "METADATA_CONFIG",
                                "is_negation": False
                            }
                            key = f"{table_name}.{col_name}"
                            if key not in potential_matches:
                                potential_matches[key] = []
                            potential_matches[key].append(match_info)

        # Post-Processing & Ambiguity/Conflict resolving
        flat_matches: List[Dict[str, Any]] = []
        for key, matches_list in potential_matches.items():
            # Keep all distinct matched values for the same column
            seen_values = set()
            for m in matches_list:
                val_str = str(m["grounded_value"])
                if val_str not in seen_values:
                    seen_values.add(val_str)
                    flat_matches.append(m)

        # Check for duplicate alias mappings across different columns (Ambiguity Detection)
        grounded_spans: Dict[str, List[Dict[str, Any]]] = {}
        for m in flat_matches:
            span = m["original_span"].lower()
            if span not in grounded_spans:
                grounded_spans[span] = []
            grounded_spans[span].append(m)

        for span, matches in grounded_spans.items():
            if len(matches) > 1:
                # Check score margin to resolve ambiguity
                matches.sort(key=lambda x: x["confidence"], reverse=True)
                margin = matches[0]["confidence"] - matches[1]["confidence"]
                if margin < ambiguity_margin:
                    # Mark as ambiguous and trigger fatal issue
                    err = PreprocessingIssue(
                        code="ERR_VAL_AMBIGUOUS",
                        severity="FATAL",
                        module="ValueGrounder",
                        message=f"Ambiguous alias matching multiple columns: '{span}'",
                        recoverable=False,
                        details={"matches": matches}
                    )
                    errors.append(err)
                    return grounded_values, errors, warnings
                else:
                    # Select the best one and warn about others
                    grounded_values.append(self._build_grounded_value(matches[0], is_ambiguous=True))
                    warnings.append(PreprocessingIssue(
                        code="WARN_VAL_AMBIGUOUS_RESOLVED",
                        severity="WARNING",
                        module="ValueGrounder",
                        message=f"Ambiguous alias '{span}' resolved to {matches[0]['table']}.{matches[0]['column']}",
                        recoverable=True
                    ))
            else:
                grounded_values.append(self._build_grounded_value(matches[0]))

        # Conflict check: If multiple grounded values are mapped to same column but have different values (logical conflict)
        col_values: Dict[str, List[Any]] = {}
        for g in grounded_values:
            col_key = f"{g.table}.{g.column}"
            if col_key not in col_values:
                col_values[col_key] = []
            col_values[col_key].append(g.grounded_value)

        for col_key, vals in col_values.items():
            if len(set(str(v) for v in vals)) > 1:
                err = PreprocessingIssue(
                    code="ERR_VAL_CONFLICT",
                    severity="FATAL",
                    module="ValueGrounder",
                    message=f"Conflicting grounded values mapped to column {col_key}: {vals}",
                    recoverable=False
                )
                errors.append(err)
                return [], errors, warnings

        # Negation map verification
        for g in grounded_values:
            negation_indicators = ["không", "chưa", "ngoại trừ", "không phải"]
            for neg in negation_indicators:
                pattern = r'\b' + re.escape(neg) + r'\s+(?:\w+\s+){0,2}' + re.escape(g.original_span.lower())
                if re.search(pattern, question.lower()):
                    warnings.append(PreprocessingIssue(
                        code="WARN_VAL_UNSUPPORTED_NEGATION",
                        severity="WARNING",
                        module="ValueGrounder",
                        message=f"Potential unhandled negation detected near span '{g.original_span}'",
                        recoverable=True
                    ))

        return grounded_values, errors, warnings

    def _build_grounded_value(self, match_info: Dict[str, Any], is_ambiguous: bool = False) -> GroundedValue:
        return GroundedValue(
            table=match_info["table"],
            column=match_info["column"],
            operator=match_info["operator"],
            original_span=match_info["original_span"],
            normalized_span=match_info["normalized_span"],
            grounded_value=match_info["grounded_value"],
            confidence=match_info["confidence"],
            match_type=match_info["match_type"],
            source=match_info["source"],
            is_ambiguous=is_ambiguous,
            warnings=[]
        )
