"""
Credit Calculator Service
Determines credit costs for queries based on AI analysis and provider costs.
"""

import re
from typing import Dict, Any, Optional
from app.core.config import settings
from app.core.logging import logger
from app.services.cost_agent import cost_agent


class CreditCalculator:
    """Service for calculating credit costs for AI queries using AI analysis."""
    
    def __init__(self):
        self.settings = settings.ai_provider
    
    async def calculate_credits_needed(
        self, 
        text: str, 
        provider: str, 
        language: str = "en",
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Calculate credits needed for a query using AI analysis.
        
        Args:
            text: User's query text
            provider: AI provider being used
            language: Language of the query
            context: Additional context for analysis
            
        Returns:
            Dict with credit calculation details
        """
        try:
            # Use AI-powered cost agent for analysis
            calculation = await cost_agent.calculate_credits_with_provider(
                text=text,
                provider=provider,
                language=language
            )
            
            # Add additional metadata
            calculation.update({
                "query_text": text,
                "language": language,
                "context": context,
                "calculation_method": "ai_powered_analysis"
            })
            
            logger.info(f"Credit calculation: {calculation['credits_needed']} credits for query")
            return calculation
            
        except Exception as e:
            logger.error(f"Error in credit calculation: {e}")
            # Fallback to basic calculation
            return self._fallback_calculation(text, provider)
    
    def _fallback_calculation(self, text: str, provider: str) -> Dict[str, Any]:
        """Fallback calculation when AI analysis fails."""
        # Simple fallback based on provider and text length
        if provider == "gemini-flash":
            base_credits = 1
        elif provider == "claude-haiku":
            base_credits = 2
        elif provider == "gpt-4o-mini":
            base_credits = 4
        else:
            base_credits = 2
        
        # Adjust for text length
        length = len(text)
        if length > 300:
            base_credits += 1
        elif length > 150:
            base_credits += 0
        
        usd_equivalent = base_credits * self.settings.credit_cost_usd
        
        return {
            "credits_needed": base_credits,
            "usd_equivalent": usd_equivalent,
            "provider": provider,
            "query_length": length,
            "calculation_method": "fallback_heuristics",
            "error": "AI analysis failed, using fallback"
        }
    
    def can_user_afford_query(self, user_credits: int, query_credits: int) -> bool:
        """Check if user has enough credits for a query."""
        return user_credits >= query_credits
    
    def get_credit_breakdown_message(self, calculation: Dict[str, Any]) -> str:
        """Generate a user-friendly message explaining credit breakdown."""
        if "complexity_analysis" in calculation:
            # Use AI analysis result
            return cost_agent.get_user_friendly_message(calculation)
        else:
            # Fallback message
            credits = calculation["credits_needed"]
            if credits == 1:
                return f"This query costs 1 credit."
            else:
                return f"This query costs {credits} credits."
    
    async def get_credits_remaining_message(self, user_id: str, credits_used: int = 0) -> str:
        """Generate message showing remaining credits."""
        # This would need to be implemented with user credit tracking
        # For now, return a placeholder
        return f"Credits remaining: {25 - credits_used} today"


# Global instance
credit_calculator = CreditCalculator() 