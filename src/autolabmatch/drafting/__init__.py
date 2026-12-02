"""Provider-agnostic grounded cold-email drafting and verification."""

from autolabmatch.drafting.generator import draft_email, save_draft_artifacts
from autolabmatch.drafting.llm import LLMClient, LLMError
from autolabmatch.drafting.verifier import verify_draft

__all__ = [
    "LLMClient",
    "LLMError",
    "draft_email",
    "save_draft_artifacts",
    "verify_draft",
]
