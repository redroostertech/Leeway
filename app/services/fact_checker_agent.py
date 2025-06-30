"""
Fact Checker AI Agent

This agent is responsible for reviewing AI responses and verifying factual information
against reliable data sources to prevent hallucinations and ensure accuracy.
"""

import asyncio
import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime
import pytz
import re
from dataclasses import dataclass
import json

from app.services.base_provider import BaseAIProvider
from app.services.gpt_provider import GPT4oProvider
from app.core.config import settings

logger = logging.getLogger(__name__)

@dataclass
class FactCheckResult:
    """Result of fact checking an AI response"""
    is_accurate: bool
    confidence: float
    issues_found: List[str]
    corrected_response: Optional[str] = None
    verification_notes: Optional[str] = None

class FactCheckerAgent:
    """AI Agent specialized in LLM-based fact-checking and verification"""
    
    def __init__(self):
        self.provider = GPT4oProvider()  # Use GPT for fact-checking
    
    async def check_response(self, original_response: str, user_query: str, user_id: str) -> FactCheckResult:
        """
        Use an LLM to check an AI response for factual accuracy.
        Returns a FactCheckResult with accuracy assessment and corrections.
        """
        prompt = f'''
You are a fact-checking AI assistant. Your job is to review the following AI response to a user's query and determine if it contains any factual inaccuracies, hallucinations, or outdated information. If the response is accurate, reply with:
{{"is_accurate": true, "corrected_response": null, "issues_found": []}}
If the response is inaccurate, reply with:
{{"is_accurate": false, "corrected_response": "<new response>", "issues_found": ["list of issues"]}}

User Query:
{user_query}

AI Response:
{original_response}

Your reply must be a single line of valid JSON as described above.
'''
        try:
            # Create context dictionary with the required parameters
            context = {
                "user_id": "fact_checker",
                "detected_language": "en",
                "previous_context": None
            }
            
            llm_output = await self.provider.generate_response(
                query=prompt,
                context=context
            )
            
            # Extract content from AIResponse
            content = llm_output.content if hasattr(llm_output, 'content') else str(llm_output)
            
            # Try to parse the LLM output as JSON
            try:
                result = json.loads(content.strip())
                is_accurate = result.get("is_accurate", True)
                corrected_response = result.get("corrected_response")
                issues_found = result.get("issues_found", [])
                return FactCheckResult(
                    is_accurate=is_accurate,
                    confidence=1.0 if is_accurate else 0.7,
                    issues_found=issues_found,
                    corrected_response=corrected_response,
                    verification_notes="LLM-based fact check"
                )
            except Exception as parse_err:
                logger.error(f"[FACT_CHECKER] Failed to parse LLM output: {content}")
                return FactCheckResult(
                    is_accurate=True,
                    confidence=0.5,
                    issues_found=["Fact checker LLM output could not be parsed"],
                    corrected_response=original_response,
                    verification_notes="Parse error"
                )
        except Exception as e:
            logger.error(f"❌ [FACT_CHECKER] Error during LLM fact checking: {e}")
            return FactCheckResult(
                is_accurate=True,
                confidence=0.5,
                issues_found=[f"Fact checking failed: {str(e)}"],
                corrected_response=original_response,
                verification_notes="LLM error"
            )

# Global instance
fact_checker = FactCheckerAgent() 