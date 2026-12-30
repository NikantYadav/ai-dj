"""Claude (headless `claude -p`, never a local model) in its narrow, grounded role."""
from .client import MAX_TIMEOUT_S, GroundingError, LLMClient, LLMConfig, LLMError
from .library import candidates_for, library_summary, view, vocabulary
from .request import RequestResult, interpret_request, request_to_filter
from .rerank import rerank, rerank_detailed
from .skeleton import (SkeletonResult, blocks_json, brief_to_skeleton, default_blocks, parse_minutes,
                       plan_skeleton, validate_blocks, vocab_warnings)

__all__ = ["MAX_TIMEOUT_S", "GroundingError", "LLMClient", "LLMConfig", "LLMError", "RequestResult",
           "SkeletonResult", "blocks_json", "brief_to_skeleton", "candidates_for", "default_blocks",
           "interpret_request", "library_summary", "parse_minutes", "plan_skeleton", "rerank",
           "rerank_detailed", "request_to_filter", "validate_blocks", "view", "vocab_warnings", "vocabulary"]
