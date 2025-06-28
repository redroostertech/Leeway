"""
Cost Agent Service
Uses AI to determine query complexity and calculate appropriate credit costs.
"""

import json
from typing import Dict, Any, Optional, List
from app.core.config import settings
from app.core.logging import logger
from app.services.ai_router import ai_router


class CostAgent:
    """AI-powered service for determining query complexity and credit costs."""
    
    def __init__(self):
        self.settings = settings.ai_provider
        
        # Complexity classification prompt
        self.complexity_prompt = """
You are a cost classification agent. Analyze the user's query and determine its complexity level and credit cost.

COMPLEXITY LEVELS:
- SIMPLE (1 credit): Basic factual questions, price checks, weather, simple translations
- MEDIUM (2 credits): How-to questions, advice requests, moderate reasoning
- COMPLEX (4 credits): Detailed analysis, multi-step reasoning, comparisons, evaluations

FACTORS TO CONSIDER:
- Query length and detail
- Type of information requested
- Reasoning complexity required
- Number of questions asked
- Context and domain knowledge needed

RESPONSE FORMAT (JSON only):
{
    "complexity_level": "SIMPLE|MEDIUM|COMPLEX",
    "credits_needed": 1|2|4,
    "reasoning": "Brief explanation of classification",
    "factors": {
        "query_length": "short|medium|long",
        "reasoning_required": "minimal|moderate|extensive",
        "domain_knowledge": "basic|intermediate|advanced",
        "question_count": 1,
        "response_expected": "brief|detailed|comprehensive"
    }
}

User Query: {query}

Analyze and respond with JSON only:
"""
    
    async def analyze_query_complexity(
        self, 
        text: str, 
        language: str = "en",
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Use AI to analyze query complexity and determine credit cost.
        
        Args:
            text: User's query text
            language: Language of the query
            context: Additional context (user history, etc.)
            
        Returns:
            Dict with complexity analysis and credit calculation
        """
        try:
            # Prepare the prompt with the query
            prompt = self.complexity_prompt.format(query=text)
            
            # Use the cheapest AI provider for cost analysis
            response = await ai_router.route_query(
                prompt=prompt,
                language=language,
                max_cost=0.0005,  # Very low cost for classification
                preferred_provider="gemini-flash"  # Use cheapest for cost analysis
            )
            
            # Parse the JSON response
            analysis = self._parse_ai_response(response)
            
            # Add metadata
            analysis.update({
                "query_text": text,
                "language": language,
                "context": context,
                "analysis_method": "ai_classification"
            })
            
            logger.info(f"Cost analysis for query: {analysis}")
            return analysis
            
        except Exception as e:
            logger.error(f"Error in AI complexity analysis: {e}")
            # Fallback to basic classification
            return self._fallback_classification(text)
    
    def _parse_ai_response(self, response: str) -> Dict[str, Any]:
        """Parse AI response and extract JSON."""
        try:
            # Clean the response to extract JSON
            response = response.strip()
            
            # Find JSON in the response
            start_idx = response.find('{')
            end_idx = response.rfind('}') + 1
            
            if start_idx != -1 and end_idx != 0:
                json_str = response[start_idx:end_idx]
                analysis = json.loads(json_str)
                
                # Validate required fields
                required_fields = ["complexity_level", "credits_needed", "reasoning"]
                for field in required_fields:
                    if field not in analysis:
                        raise ValueError(f"Missing required field: {field}")
                
                return analysis
            else:
                raise ValueError("No JSON found in response")
                
        except (json.JSONDecodeError, ValueError) as e:
            logger.error(f"Failed to parse AI response: {e}")
            raise
    
    def _fallback_classification(self, text: str) -> Dict[str, Any]:
        """Fallback classification when AI analysis fails."""
        text_lower = text.lower()
        length = len(text)
        
        # Simple heuristics for fallback
        if length < 50 and any(word in text_lower for word in ["price", "weather", "time", "date"]):
            complexity = "SIMPLE"
            credits = 1
        elif length > 200 or any(word in text_lower for word in ["analyze", "explain", "compare", "evaluate"]):
            complexity = "COMPLEX"
            credits = 4
        else:
            complexity = "MEDIUM"
            credits = 2
        
        return {
            "complexity_level": complexity,
            "credits_needed": credits,
            "reasoning": f"Fallback classification based on length ({length} chars) and keywords",
            "factors": {
                "query_length": "short" if length < 100 else "medium" if length < 300 else "long",
                "reasoning_required": "minimal" if complexity == "SIMPLE" else "moderate" if complexity == "MEDIUM" else "extensive",
                "domain_knowledge": "basic",
                "question_count": text.count('?'),
                "response_expected": "brief" if complexity == "SIMPLE" else "detailed" if complexity == "MEDIUM" else "comprehensive"
            },
            "analysis_method": "fallback_heuristics"
        }
    
    async def calculate_credits_with_provider(
        self, 
        text: str, 
        provider: str,
        language: str = "en"
    ) -> Dict[str, Any]:
        """
        Calculate credits needed considering both AI complexity analysis and provider costs.
        
        Args:
            text: User's query text
            provider: AI provider being used
            language: Language of the query
            
        Returns:
            Dict with final credit calculation
        """
        # Get AI complexity analysis
        complexity_analysis = await self.analyze_query_complexity(text, language)
        
        # Adjust credits based on provider
        provider_adjustment = self._get_provider_adjustment(provider)
        
        # Calculate final credits
        base_credits = complexity_analysis["credits_needed"]
        final_credits = max(1, base_credits + provider_adjustment)
        
        # Calculate USD equivalent
        usd_equivalent = final_credits * self.settings.credit_cost_usd
        
        return {
            "credits_needed": final_credits,
            "usd_equivalent": usd_equivalent,
            "complexity_analysis": complexity_analysis,
            "provider": provider,
            "provider_adjustment": provider_adjustment,
            "query_length": len(text),
            "calculation_method": "ai_analysis_with_provider_adjustment"
        }
    
    def _get_provider_adjustment(self, provider: str) -> int:
        """Get credit adjustment based on provider cost."""
        provider_costs = {
            "gemini-flash": self.settings.gemini_flash_cost,
            "claude-haiku": self.settings.claude_haiku_cost,
            "gpt-4o-mini": self.settings.gpt4o_mini_cost
        }
        
        provider_cost = provider_costs.get(provider, self.settings.claude_haiku_cost)
        
        # Adjust credits based on provider cost relative to credit cost
        if provider_cost <= self.settings.gemini_flash_cost:
            return 0  # No adjustment for cheapest provider
        elif provider_cost <= self.settings.claude_haiku_cost:
            return 0  # No adjustment for medium provider
        else:
            return 1  # +1 credit for most expensive provider
    
    def get_user_friendly_message(self, calculation: Dict[str, Any]) -> str:
        """Generate user-friendly credit cost message."""
        credits = calculation["credits_needed"]
        complexity = calculation["complexity_analysis"]["complexity_level"]
        
        if credits == 1:
            return f"This query costs 1 credit."
        
        return f"This query costs {credits} credits (classified as {complexity.lower()} complexity)."
    
    async def batch_analyze_queries(
        self, 
        queries: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Analyze multiple queries in batch for efficiency.
        
        Args:
            queries: List of query dicts with 'text', 'language', 'provider' keys
            
        Returns:
            List of analysis results
        """
        results = []
        
        for query in queries:
            try:
                analysis = await self.calculate_credits_with_provider(
                    text=query["text"],
                    provider=query.get("provider", "claude-haiku"),
                    language=query.get("language", "en")
                )
                results.append(analysis)
            except Exception as e:
                logger.error(f"Error analyzing query: {e}")
                # Add fallback result
                fallback = self._fallback_classification(query["text"])
                results.append({
                    "credits_needed": fallback["credits_needed"],
                    "usd_equivalent": fallback["credits_needed"] * self.settings.credit_cost_usd,
                    "complexity_analysis": fallback,
                    "provider": query.get("provider", "claude-haiku"),
                    "error": str(e)
                })
        
        return results


# Global instance
cost_agent = CostAgent() 