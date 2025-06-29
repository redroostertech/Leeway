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
        
        # JSON Schema for complexity analysis
        self.complexity_schema = {
            "type": "object",
            "properties": {
                "complexity_level": {
                    "type": "string",
                    "enum": ["SIMPLE", "MEDIUM", "COMPLEX"],
                    "description": "The complexity level of the query"
                },
                "credits_needed": {
                    "type": "integer",
                    "enum": [1, 2, 4],
                    "description": "Number of credits required for this query"
                },
                "reasoning": {
                    "type": "string",
                    "description": "Brief explanation of the classification decision"
                },
                "factors": {
                    "type": "object",
                    "properties": {
                        "query_length": {
                            "type": "string",
                            "enum": ["short", "medium", "long"],
                            "description": "Length classification of the query"
                        },
                        "reasoning_required": {
                            "type": "string",
                            "enum": ["minimal", "moderate", "extensive"],
                            "description": "Level of reasoning required"
                        },
                        "domain_knowledge": {
                            "type": "string",
                            "enum": ["basic", "intermediate", "advanced"],
                            "description": "Domain knowledge level needed"
                        },
                        "question_count": {
                            "type": "integer",
                            "minimum": 0,
                            "description": "Number of questions in the query"
                        },
                        "response_expected": {
                            "type": "string",
                            "enum": ["brief", "detailed", "comprehensive"],
                            "description": "Expected response detail level"
                        }
                    },
                    "required": ["query_length", "reasoning_required", "domain_knowledge", "question_count", "response_expected"]
                }
            },
            "required": ["complexity_level", "credits_needed", "reasoning", "factors"]
        }
        
        # Complexity classification prompt with JSON schema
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

IMPORTANT: Respond with ONLY valid JSON. No additional text, no markdown formatting, no explanations outside the JSON.

User Query: {query}

Respond with this exact JSON structure (replace values as appropriate):
{{
    "complexity_level": "SIMPLE",
    "credits_needed": 1,
    "reasoning": "Brief explanation of classification",
    "factors": {{
        "query_length": "short",
        "reasoning_required": "minimal",
        "domain_knowledge": "basic",
        "question_count": 1,
        "response_expected": "brief"
    }}
}}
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
            
            # Create context for structured output
            structured_context = {
                "structured_output": True,
                "json_schema": json.dumps(self.complexity_schema, indent=2),
                "language": language
            }
            
            # Use the cheapest AI provider for cost analysis with structured output
            # Create a dummy user_id for cost analysis
            dummy_user_id = "cost_analysis_system"
            
            response = await ai_router.process_with_fallback(
                query=prompt,
                user_id=dummy_user_id,
                context=structured_context
            )
            
            # Parse the JSON response
            if response.error:
                logger.error(f"AI provider error during complexity analysis: {response.error}")
                raise Exception(f"AI provider error: {response.error}")
            
            analysis = self._parse_ai_response(response.content)
            
            # Add metadata
            analysis.update({
                "query_text": text,
                "language": language,
                "context": context,
                "analysis_method": "ai_classification_with_schema"
            })
            
            logger.info(f"Cost analysis for query: {analysis}")
            return analysis
            
        except Exception as e:
            logger.error(f"Error in AI complexity analysis: {e}")
            # Fallback to basic classification
            return self._fallback_classification(text)
    
    def _parse_ai_response(self, response: str) -> Dict[str, Any]:
        """Parse AI response and extract JSON with schema validation."""
        try:
            # Clean the response to extract JSON
            response = response.strip()
            
            # Remove markdown code blocks if present
            if response.startswith('```json'):
                response = response[7:]  # Remove ```json
            if response.startswith('```'):
                response = response[3:]  # Remove ```
            if response.endswith('```'):
                response = response[:-3]  # Remove trailing ```
            
            response = response.strip()
            
            # Find JSON in the response
            start_idx = response.find('{')
            end_idx = response.rfind('}') + 1
            
            if start_idx != -1 and end_idx != 0:
                json_str = response[start_idx:end_idx]
                
                # Clean up newlines and extra spaces in the JSON
                json_str = json_str.replace('\n', ' ').replace('\r', ' ')
                json_str = ' '.join(json_str.split())  # Normalize whitespace
                
                # Try to parse JSON
                try:
                    analysis = json.loads(json_str)
                except json.JSONDecodeError as json_error:
                    logger.error(f"JSON decode error: {json_error}")
                    logger.error(f"Attempted to parse: {json_str}")
                    # Try to fix common JSON issues
                    json_str = json_str.replace("'", '"')  # Replace single quotes with double quotes
                    try:
                        analysis = json.loads(json_str)
                    except json.JSONDecodeError:
                        logger.error(f"Failed to parse even after quote replacement: {json_str}")
                        raise
                
                # Validate against schema
                self._validate_complexity_schema(analysis)
                
                return analysis
            else:
                logger.error(f"No JSON brackets found in response: {response}")
                raise ValueError("No JSON found in response")
                
        except (json.JSONDecodeError, ValueError) as e:
            logger.error(f"Failed to parse AI response: {e}")
            logger.error(f"Raw response was: {repr(response)}")
            raise
    
    def _validate_complexity_schema(self, analysis: Dict[str, Any]):
        """Validate complexity analysis against JSON schema."""
        try:
            # Validate required top-level fields
            required_fields = ["complexity_level", "credits_needed", "reasoning", "factors"]
            for field in required_fields:
                if field not in analysis:
                    raise ValueError(f"Missing required field: {field}")
            
            # Validate complexity_level enum
            valid_complexity = ["SIMPLE", "MEDIUM", "COMPLEX"]
            if analysis["complexity_level"] not in valid_complexity:
                raise ValueError(f"Invalid complexity_level: {analysis['complexity_level']}. Must be one of {valid_complexity}")
            
            # Validate credits_needed enum
            valid_credits = [1, 2, 4]
            if analysis["credits_needed"] not in valid_credits:
                raise ValueError(f"Invalid credits_needed: {analysis['credits_needed']}. Must be one of {valid_credits}")
            
            # Validate factors object
            factors = analysis.get("factors", {})
            required_factors = ["query_length", "reasoning_required", "domain_knowledge", "question_count", "response_expected"]
            for factor in required_factors:
                if factor not in factors:
                    raise ValueError(f"Missing required factor: {factor}")
            
            # Validate factor enums
            valid_lengths = ["short", "medium", "long"]
            if factors["query_length"] not in valid_lengths:
                raise ValueError(f"Invalid query_length: {factors['query_length']}. Must be one of {valid_lengths}")
            
            valid_reasoning = ["minimal", "moderate", "extensive"]
            if factors["reasoning_required"] not in valid_reasoning:
                raise ValueError(f"Invalid reasoning_required: {factors['reasoning_required']}. Must be one of {valid_reasoning}")
            
            valid_domains = ["basic", "intermediate", "advanced"]
            if factors["domain_knowledge"] not in valid_domains:
                raise ValueError(f"Invalid domain_knowledge: {factors['domain_knowledge']}. Must be one of {valid_domains}")
            
            valid_responses = ["brief", "detailed", "comprehensive"]
            if factors["response_expected"] not in valid_responses:
                raise ValueError(f"Invalid response_expected: {factors['response_expected']}. Must be one of {valid_responses}")
            
            # Validate question_count is integer >= 0
            if not isinstance(factors["question_count"], int) or factors["question_count"] < 0:
                raise ValueError(f"Invalid question_count: {factors['question_count']}. Must be integer >= 0")
            
        except Exception as e:
            logger.error(f"Schema validation failed: {e}")
            raise ValueError(f"Schema validation failed: {e}")
    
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
        
        # Get base credits from AI analysis
        base_credits = complexity_analysis["credits_needed"]
        
        # Apply small provider adjustment (max +1 credit for expensive providers)
        provider_adjustment = self._get_provider_adjustment(provider, base_credits)
        
        # Calculate final credits (ensure minimum of 1)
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
    
    def _get_provider_adjustment(self, provider: str, base_credits: int) -> int:
        """Get credit adjustment based on provider cost - more reasonable approach."""
        provider_costs = {
            "gemini-flash": self.settings.gemini_flash_cost,
            "claude-sonnet": self.settings.claude_sonnet_cost,
            "gpt-4o": self.settings.gpt_4o_cost
        }
        
        # Default to Claude Sonnet cost if provider not found
        provider_cost = provider_costs.get(provider, self.settings.claude_sonnet_cost)
        
        # More reasonable provider adjustments:
        # - Simple queries (1 credit): no adjustment for any provider
        # - Medium queries (2 credits): +1 for expensive providers
        # - Complex queries (4 credits): +1 for expensive providers
        if base_credits == 1:
            # Simple queries should stay simple regardless of provider
            return 0
        elif base_credits == 2:
            # Medium queries get +1 for expensive providers
            if provider_cost > self.settings.gemini_flash_cost:
                return 1
            return 0
        else:  # base_credits == 4
            # Complex queries get +1 for expensive providers
            if provider_cost > self.settings.gemini_flash_cost:
                return 1
            return 0
    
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
                    provider=query.get("provider", "claude-sonnet"),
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
                    "provider": query.get("provider", "claude-sonnet"),
                    "error": str(e)
                })
        
        return results


# Global instance
cost_agent = CostAgent() 