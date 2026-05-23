import time
import uuid
from typing import Dict, List, Any
from src.preprocessing.models import (
    PreprocessingRequest,
    PreprocessingResult,
    PreprocessingIssue,
    NormalizedQuestion,
    LinkedSchema,
    SerializedPrompt
)
from src.preprocessing.schema_validator import validate_schema_metadata
from src.preprocessing.normalizer import VietnameseNormalizer
from src.preprocessing.security import SecurityEngine
from src.preprocessing.value_grounder import ValueGrounder
from src.preprocessing.schema_linker import SchemaLinker
from src.preprocessing.serializer import RichSchemaSerializer

def aggregate_status(errors: List[PreprocessingIssue], warnings: List[PreprocessingIssue]) -> str:
    """
    Determines the final status string based on the accumulated errors and warnings,
    respecting the Priority Rules defined in Spec v2.3.
    """
    # Priority order of FATAL status values
    priority_order = [
        "INVALID_INPUT_TYPE",
        "EMPTY_QUESTION",
        "INVALID_SCHEMA_METADATA",
        "SECURITY_POLICY_VIOLATION",
        "CONFLICTING_GROUNDED_VALUES",
        "AMBIGUOUS_VALUE_ALIAS",
        "LOW_SCHEMA_CONFIDENCE",
        "PROMPT_TOKEN_BUDGET_EXCEEDED",
        "INTERNAL_ERROR"
    ]
    
    fatal_issues = [e for e in errors if e.severity == "FATAL"]
    if fatal_issues:
        # Map codes to their corresponding status names if necessary, 
        # or find the highest priority fatal error based on pipeline order.
        # Default behavior: pick the first fatal issue's code or category.
        for status in priority_order:
            for issue in fatal_issues:
                if issue.code == f"ERR_{status}" or issue.code.endswith(status):
                    return status
        return "INTERNAL_ERROR"
        
    if warnings:
        return "SUCCESS_WITH_WARNINGS"
        
    return "SUCCESS"

def run_preprocessing(request: PreprocessingRequest) -> PreprocessingResult:
    """
    Coordinates the multi-stage sequential preprocessing pipeline.
    Maintains clean stateless request processing and enforces robust validation boundaries.
    """
    timings = {}
    errors = []
    warnings = []
    
    start_time = time.perf_counter()
    
    # Chặng 0: Validate Request Data Type
    if not isinstance(request.raw_question, str):
        err = PreprocessingIssue(
            code="ERR_INVALID_INPUT_TYPE",
            severity="FATAL",
            module="Pipeline",
            message="Input question must be a string.",
            recoverable=False
        )
        errors.append(err)
        return PreprocessingResult(
            request_id=request.request_id,
            status="INVALID_INPUT_TYPE",
            errors=errors,
            warnings=warnings
        )
        
    # Check for empty or whitespace-only questions
    raw_clean = request.raw_question.strip()
    if not raw_clean:
        err = PreprocessingIssue(
            code="ERR_EMPTY_QUESTION",
            severity="FATAL",
            module="Pipeline",
            message="Input question cannot be empty.",
            recoverable=False
        )
        errors.append(err)
        return PreprocessingResult(
            request_id=request.request_id,
            status="EMPTY_QUESTION",
            errors=errors,
            warnings=warnings
        )
        
    # Validate Schema Metadata Structure against JSON Schema v2.3 Draft-07
    schema_valid, schema_errs = validate_schema_metadata(request.schema_metadata)
    if not schema_valid:
        errs = [PreprocessingIssue(
            code="ERR_INVALID_SCHEMA_METADATA",
            severity="FATAL",
            module="SchemaValidator",
            message=f"Invalid schema: {e}",
            recoverable=False
        ) for e in schema_errs]
        errors.extend(errs)
        return PreprocessingResult(
            request_id=request.request_id,
            status="INVALID_SCHEMA_METADATA",
            errors=errors,
            warnings=warnings
        )
        
    # Standard placeholder execution path to satisfy initial physical scaffolding.
    # Logic will raise NotImplementedError inside subsequent modules until they are implemented.
    try:
        # Chặng 1: Vietnamese Normalization
        t1 = time.perf_counter()
        normalizer = VietnameseNormalizer(request.domain_config)
        normalized_q = normalizer.normalize(request.raw_question)
        timings["normalizer"] = (time.perf_counter() - t1) * 1000.0
        
        # Chặng 2: PII Masking
        t_sec = time.perf_counter()
        security_engine = SecurityEngine(request.domain_config)
        masked_question, contains_pii = security_engine.mask_pii(normalized_q.normalized_text)
        timings["security"] = (time.perf_counter() - t_sec) * 1000.0
        
        # Chặng 3: Value Grounding
        t2 = time.perf_counter()
        grounder = ValueGrounder(request.schema_metadata, request.domain_config)
        grounded_values, ground_errs, ground_warns = grounder.ground(masked_question)
        errors.extend(ground_errs)
        warnings.extend(ground_warns)
        timings["value_grounder"] = (time.perf_counter() - t2) * 1000.0
        
        # Check early exit on Grounding FATAL issues
        fatal_ground = [e for e in ground_errs if e.severity == "FATAL"]
        if fatal_ground:
            status = aggregate_status(errors, warnings)
            return PreprocessingResult(
                request_id=request.request_id,
                status=status,
                schema_hash=request.schema_metadata.get("schema_hash"),
                errors=errors,
                warnings=warnings,
                timings_ms=timings
            )
            
        # Chặng 4: Schema Linking & Pruning
        t3 = time.perf_counter()
        linker = SchemaLinker(request.schema_metadata, request.domain_config)
        linked_schema, link_errs, link_warns = linker.link(masked_question, grounded_values)
        errors.extend(link_errs)
        warnings.extend(link_warns)
        timings["schema_linker"] = (time.perf_counter() - t3) * 1000.0
        
        # Check early exit on Linking FATAL issues
        fatal_link = [e for e in link_errs if e.severity == "FATAL"]
        if fatal_link:
            status = aggregate_status(errors, warnings)
            return PreprocessingResult(
                request_id=request.request_id,
                status=status,
                schema_hash=request.schema_metadata.get("schema_hash"),
                errors=errors,
                warnings=warnings,
                timings_ms=timings
            )
            
        # Chặng 5: Rich Schema Prompt Serialization
        t4 = time.perf_counter()
        serializer = RichSchemaSerializer(request.schema_metadata, request.domain_config)
        serialized_prompt, ser_errs, ser_warns = serializer.serialize(linked_schema, grounded_values, masked_question)
        errors.extend(ser_errs)
        warnings.extend(ser_warns)
        timings["serializer"] = (time.perf_counter() - t4) * 1000.0
        
        timings["total"] = (time.perf_counter() - start_time) * 1000.0
        
        status = aggregate_status(errors, warnings)
        return PreprocessingResult(
            request_id=request.request_id,
            status=status,
            schema_hash=request.schema_metadata.get("schema_hash"),
            normalized_question=normalized_q,
            grounded_values=grounded_values,
            linked_schema=linked_schema,
            serialized_prompt=serialized_prompt,
            contains_pii=contains_pii,
            raw_question_visible=False,
            warnings=warnings,
            errors=errors,
            timings_ms=timings
        )
        
    except NotImplementedError as nie:
        err = PreprocessingIssue(
            code="ERR_INTERNAL_ERROR",
            severity="FATAL",
            module="Pipeline",
            message=str(nie),
            recoverable=False
        )
        errors.append(err)
        status = "INTERNAL_ERROR"
        return PreprocessingResult(
            request_id=request.request_id,
            status=status,
            schema_hash=request.schema_metadata.get("schema_hash"),
            errors=errors,
            warnings=warnings,
            timings_ms={"total": (time.perf_counter() - start_time) * 1000.0}
        )
