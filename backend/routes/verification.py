"""Health + labelled demo endpoint running the real verification logic."""
from fastapi import APIRouter

import config
from agents import verification as verification_agent
from schemas.models import TestUnsafeRequest
from services import llm as llm_service

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health():
    configured = llm_service.ai_available()
    return {
        "status": "ok",
        "groq_configured": configured,
        "env_file_found": config.env_file_found(),
        "env_file": "backend/.env",
        "groq_model": config.groq_model(),
        "supported_languages": [
            {"code": code, "name": name}
            for code, name in config.LANGUAGE_NAMES.items()
            if code != "auto"],
        "ai_available": configured,
        "message": ("Groq AI analysis available." if configured else
                    "No GROQ_API_KEY configured: deterministic checks "
                    "only; AI agents will be skipped and labelled."),
    }


@router.post("/verification/test-unsafe")
def test_unsafe(request: TestUnsafeRequest):
    """Demo/test of the real Verification Agent on one sentence pair."""
    return verification_agent.verify_pair(
        request.original_sentence, request.proposed_correction)
