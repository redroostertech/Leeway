"""
Cost Agent Service
Uses AI to determine query complexity and calculate appropriate credit costs.
Configurable and reusable for different applications.
"""

import json
from typing import Dict, Any, Optional, List, Union
from dataclasses import dataclass, field
from enum import Enum
from app.core.config import settings
from app.core.logging import logger
from app.services.ai_router import ai_router


class ComplexityLevel(str, Enum):
    """Configurable complexity levels."""
    SIMPLE = "SIMPLE"
    MEDIUM = "MEDIUM"
    COMPLEX = "COMPLEX"


class ProviderType(str, Enum):
    """Supported AI provider types."""
    GEMINI_FLASH = "gemini-flash"
    CLAUDE_SONNET = "claude-sonnet"
    GPT_4O = "gpt-4o"
    
    @classmethod
    def from_string(cls, provider_str: str) -> 'ProviderType':
        """Convert string to ProviderType with validation."""
        try:
            return cls(provider_str)
        except ValueError:
            # Try case-insensitive matching
            for provider in cls:
                if provider.value.lower() == provider_str.lower():
                    return provider
            raise ValueError(f"Invalid provider: {provider_str}. Valid providers: {[p.value for p in cls]}")
    
    def __str__(self) -> str:
        return self.value


@dataclass
class ComplexityConfig:
    """Configuration for complexity analysis."""
    levels: Dict[str, Dict[str, Any]] = field(default_factory=lambda: {
        "SIMPLE": {
            "credits": 1,
            "description": "Basic factual questions, price checks, weather, simple translations",
            "max_length": 100,
            "keywords": ["price", "weather", "time", "date", "what is", "how much"]
        },
        "MEDIUM": {
            "credits": 2,
            "description": "How-to questions, advice requests, moderate reasoning",
            "max_length": 300,
            "keywords": ["how to", "advice", "explain", "help", "guide"]
        },
        "COMPLEX": {
            "credits": 4,
            "description": "Detailed analysis, multi-step reasoning, comparisons, evaluations",
            "max_length": float('inf'),
            "keywords": ["analyze", "compare", "evaluate", "detailed", "comprehensive"]
        }
    })
    
    # Analysis factors and their valid values
    factors_config: Dict[str, List[str]] = field(default_factory=lambda: {
        "query_length": ["short", "medium", "long"],
        "reasoning_required": ["minimal", "moderate", "extensive"],
        "domain_knowledge": ["basic", "intermediate", "advanced"],
        "response_expected": ["brief", "detailed", "comprehensive"]
    })


@dataclass
class ProviderConfig:
    """Configuration for different AI providers."""
    providers: Dict[str, Dict[str, Any]] = field(default_factory=lambda: {
        ProviderType.GEMINI_FLASH.value: {
            "cost_multiplier": 1.0,
            "adjustment_rules": {
                "SIMPLE": 0,
                "MEDIUM": 0,
                "COMPLEX": 0
            }
        },
        ProviderType.CLAUDE_SONNET.value: {
            "cost_multiplier": 1.2,
            "adjustment_rules": {
                "SIMPLE": 0,
                "MEDIUM": 1,
                "COMPLEX": 1
            }
        },
        ProviderType.GPT_4O.value: {
            "cost_multiplier": 1.5,
            "adjustment_rules": {
                "SIMPLE": 0,
                "MEDIUM": 1,
                "COMPLEX": 1
            }
        }
    })
    
    def validate_provider(self, provider: Union[str, ProviderType]) -> ProviderType:
        """Validate and return a ProviderType instance."""
        if isinstance(provider, ProviderType):
            return provider
        elif isinstance(provider, str):
            return ProviderType.from_string(provider)
        else:
            raise ValueError(f"Provider must be string or ProviderType, got {type(provider)}")
    
    def get_provider_config(self, provider: Union[str, ProviderType]) -> Dict[str, Any]:
        """Get configuration for a specific provider."""
        provider_type = self.validate_provider(provider)
        return self.providers.get(provider_type.value, {})
    
    def list_available_providers(self) -> List[str]:
        """Get list of available provider names."""
        return list(self.providers.keys())
    
    def is_provider_supported(self, provider: Union[str, ProviderType]) -> bool:
        """Check if a provider is supported."""
        try:
            provider_type = self.validate_provider(provider)
            return provider_type.value in self.providers
        except ValueError:
            return False


@dataclass
class CostAgentConfig:
    """Main configuration for the Cost Agent."""
    complexity: ComplexityConfig = field(default_factory=ComplexityConfig)
    providers: ProviderConfig = field(default_factory=ProviderConfig)
    credit_cost_usd: float = 0.01  # Cost per credit in USD
    default_provider: Union[str, ProviderType] = ProviderType.CLAUDE_SONNET
    ai_analysis_enabled: bool = True
    fallback_enabled: bool = True
    batch_processing_enabled: bool = True
    schema_validation_enabled: bool = True
    
    # Custom prompt templates
    complexity_prompt_template: str = """
You are a cost classification agent. Analyze the user's query and determine its complexity level and credit cost.

COMPLEXITY LEVELS:
{complexity_levels}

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
    
    # Custom message templates
    user_message_templates: Dict[str, str] = field(default_factory=lambda: {
        "simple": "This query costs 1 credit.",
        "medium": "This query costs 2 credits (medium complexity).",
        "complex": "This query costs 4 credits (complex analysis required).",
        "fallback": "This query costs {credits} credits."
    })


class CostAgent:
    """Configurable AI-powered service for determining query complexity and credit costs."""
    
    def __init__(self, config: Optional[CostAgentConfig] = None):
        """
        Initialize Cost Agent with configuration.
        
        Args:
            config: Configuration object. If None, uses default configuration.
        """
        self.config = config or CostAgentConfig()
        self.settings = settings.ai_provider
        
        # Build JSON schema from configuration
        self.complexity_schema = self._build_complexity_schema()
        
        # Build prompt template from configuration
        self.complexity_prompt = self._build_complexity_prompt()
    
    def _build_complexity_schema(self) -> Dict[str, Any]:
        """Build JSON schema from configuration."""
        complexity_levels = list(self.config.complexity.levels.keys())
        credit_values = [level_config["credits"] for level_config in self.config.complexity.levels.values()]
        
        return {
            "type": "object",
            "properties": {
                "complexity_level": {
                    "type": "string",
                    "enum": complexity_levels,
                    "description": "The complexity level of the query"
                },
                "credits_needed": {
                    "type": "integer",
                    "enum": credit_values,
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
                            "enum": self.config.complexity.factors_config["query_length"],
                            "description": "Length classification of the query"
                        },
                        "reasoning_required": {
                            "type": "string",
                            "enum": self.config.complexity.factors_config["reasoning_required"],
                            "description": "Level of reasoning required"
                        },
                        "domain_knowledge": {
                            "type": "string",
                            "enum": self.config.complexity.factors_config["domain_knowledge"],
                            "description": "Domain knowledge level needed"
                        },
                        "question_count": {
                            "type": "integer",
                            "minimum": 0,
                            "description": "Number of questions in the query"
                        },
                        "response_expected": {
                            "type": "string",
                            "enum": self.config.complexity.factors_config["response_expected"],
                            "description": "Expected response detail level"
                        }
                    },
                    "required": ["query_length", "reasoning_required", "domain_knowledge", "question_count", "response_expected"]
                }
            },
            "required": ["complexity_level", "credits_needed", "reasoning", "factors"]
        }
    
    def _build_complexity_prompt(self) -> str:
        """Build complexity prompt from configuration."""
        complexity_levels_text = "\n".join([
            f"- {level} ({config['credits']} credit{'s' if config['credits'] > 1 else ''}): {config['description']}"
            for level, config in self.config.complexity.levels.items()
        ])
        
        # Replace only the complexity_levels placeholder, leave {query} for later
        return self.config.complexity_prompt_template.replace(
            "{complexity_levels}", complexity_levels_text
        )
    
    def update_config(self, new_config: CostAgentConfig):
        """Update the agent's configuration."""
        self.config = new_config
        self.complexity_schema = self._build_complexity_schema()
        self.complexity_prompt = self._build_complexity_prompt()
        logger.info("Cost Agent configuration updated")
    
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
        if not self.config.ai_analysis_enabled:
            return self._fallback_classification(text)
        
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
            dummy_user_id = "cost_analysis_system"
            
            response = await ai_router.process_with_fallback(
                query=prompt,
                user_id=dummy_user_id,
                context=structured_context
            )
            
            # Parse the JSON response
            if response.error:
                logger.error(f"AI provider error during complexity analysis: {response.error}")
                if self.config.fallback_enabled:
                    return self._fallback_classification(text)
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
            if self.config.fallback_enabled:
                return self._fallback_classification(text)
            raise
    
    def _parse_ai_response(self, response: str) -> Dict[str, Any]:
        """Parse AI response and extract JSON with schema validation."""
        try:
            # Clean the response to extract JSON
            response = response.strip()
            
            # Remove markdown code blocks if present
            if response.startswith('```json'):
                response = response[7:]
            if response.startswith('```'):
                response = response[3:]
            if response.endswith('```'):
                response = response[:-3]
            
            response = response.strip()
            
            # Find JSON in the response
            start_idx = response.find('{')
            end_idx = response.rfind('}') + 1
            
            if start_idx != -1 and end_idx != 0:
                json_str = response[start_idx:end_idx]
                
                # Clean up newlines and extra spaces in the JSON
                json_str = json_str.replace('\n', ' ').replace('\r', ' ')
                json_str = ' '.join(json_str.split())
                
                # Try to parse JSON
                try:
                    analysis = json.loads(json_str)
                except json.JSONDecodeError as json_error:
                    logger.error(f"JSON decode error: {json_error}")
                    logger.error(f"Attempted to parse: {json_str}")
                    # Try to fix common JSON issues
                    json_str = json_str.replace("'", '"')
                    try:
                        analysis = json.loads(json_str)
                    except json.JSONDecodeError:
                        logger.error(f"Failed to parse even after quote replacement: {json_str}")
                        raise
                
                # Validate against schema if enabled
                if self.config.schema_validation_enabled:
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
            valid_complexity = list(self.config.complexity.levels.keys())
            if analysis["complexity_level"] not in valid_complexity:
                raise ValueError(f"Invalid complexity_level: {analysis['complexity_level']}. Must be one of {valid_complexity}")
            
            # Validate credits_needed enum
            valid_credits = [level_config["credits"] for level_config in self.config.complexity.levels.values()]
            if analysis["credits_needed"] not in valid_credits:
                raise ValueError(f"Invalid credits_needed: {analysis['credits_needed']}. Must be one of {valid_credits}")
            
            # Validate factors object
            factors = analysis.get("factors", {})
            required_factors = ["query_length", "reasoning_required", "domain_knowledge", "question_count", "response_expected"]
            for factor in required_factors:
                if factor not in factors:
                    raise ValueError(f"Missing required factor: {factor}")
            
            # Validate factor enums using configuration
            for factor_name, valid_values in self.config.complexity.factors_config.items():
                if factor_name in factors and factors[factor_name] not in valid_values:
                    raise ValueError(f"Invalid {factor_name}: {factors[factor_name]}. Must be one of {valid_values}")
            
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
        
        # Use configuration for fallback classification
        for level, config in self.config.complexity.levels.items():
            # Check length constraints
            if length <= config["max_length"]:
                # Check keywords
                if any(keyword in text_lower for keyword in config["keywords"]):
                    complexity = level
                    credits = config["credits"]
                    break
        else:
            # Default to medium if no match
            complexity = "MEDIUM"
            credits = self.config.complexity.levels["MEDIUM"]["credits"]
        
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
        provider: Union[str, ProviderType] = None,
        language: str = "en"
    ) -> Dict[str, Any]:
        """
        Calculate credits needed considering both AI complexity analysis and provider costs.
        
        Args:
            text: User's query text
            provider: AI provider being used (uses default if None)
            language: Language of the query
            
        Returns:
            Dict with final credit calculation
        """
        # Validate and normalize provider
        if provider is None:
            provider = self.config.default_provider
        
        provider_type = self.config.providers.validate_provider(provider)
        
        # Get AI complexity analysis
        complexity_analysis = await self.analyze_query_complexity(text, language)
        
        # Get base credits from AI analysis
        base_credits = complexity_analysis["credits_needed"]
        
        # Apply provider adjustment using configuration
        provider_adjustment = self._get_provider_adjustment(provider_type, complexity_analysis["complexity_level"])
        
        # Calculate final credits (ensure minimum of 1)
        final_credits = max(1, base_credits + provider_adjustment)
        
        # Calculate USD equivalent
        usd_equivalent = final_credits * self.config.credit_cost_usd
        
        return {
            "credits_needed": final_credits,
            "usd_equivalent": usd_equivalent,
            "complexity_analysis": complexity_analysis,
            "provider": str(provider_type),
            "provider_adjustment": provider_adjustment,
            "query_length": len(text),
            "calculation_method": "ai_analysis_with_provider_adjustment"
        }
    
    def _get_provider_adjustment(self, provider: ProviderType, complexity_level: str) -> int:
        """Get credit adjustment based on provider configuration."""
        provider_config = self.config.providers.providers.get(provider.value, {})
        adjustment_rules = provider_config.get("adjustment_rules", {})
        
        return adjustment_rules.get(complexity_level, 0)
    
    def get_user_friendly_message(self, calculation: Dict[str, Any]) -> str:
        """Generate user-friendly credit cost message using configuration templates."""
        credits = calculation["credits_needed"]
        complexity = calculation["complexity_analysis"]["complexity_level"]
        
        if credits == 1:
            return self.config.user_message_templates["simple"]
        elif credits == 2:
            return self.config.user_message_templates["medium"]
        elif credits == 4:
            return self.config.user_message_templates["complex"]
        else:
            return self.config.user_message_templates["fallback"].format(credits=credits)
    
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
        if not self.config.batch_processing_enabled:
            logger.warning("Batch processing is disabled in configuration")
            return []
        
        results = []
        
        for query in queries:
            try:
                # Validate provider if provided
                provider = query.get("provider", self.config.default_provider)
                if provider is not None:
                    provider_type = self.config.providers.validate_provider(provider)
                else:
                    provider_type = self.config.providers.validate_provider(self.config.default_provider)
                
                analysis = await self.calculate_credits_with_provider(
                    text=query["text"],
                    provider=provider_type,
                    language=query.get("language", "en")
                )
                results.append(analysis)
            except Exception as e:
                logger.error(f"Error analyzing query: {e}")
                # Add fallback result
                fallback = self._fallback_classification(query["text"])
                results.append({
                    "credits_needed": fallback["credits_needed"],
                    "usd_equivalent": fallback["credits_needed"] * self.config.credit_cost_usd,
                    "complexity_analysis": fallback,
                    "provider": str(self.config.providers.validate_provider(query.get("provider", self.config.default_provider))),
                    "error": str(e)
                })
        
        return results
    
    def get_available_providers(self) -> List[str]:
        """Get list of available provider names."""
        return self.config.providers.list_available_providers()
    
    def is_provider_supported(self, provider: Union[str, ProviderType]) -> bool:
        """Check if a provider is supported."""
        return self.config.providers.is_provider_supported(provider)
    
    def validate_provider(self, provider: Union[str, ProviderType]) -> ProviderType:
        """Validate and return a ProviderType instance."""
        return self.config.providers.validate_provider(provider)
    
    def get_provider_config(self, provider: Union[str, ProviderType]) -> Dict[str, Any]:
        """Get configuration for a specific provider."""
        return self.config.providers.get_provider_config(provider)
    
    def export_config(self) -> Dict[str, Any]:
        """Export current configuration for reuse in other projects."""
        return {
            "complexity_levels": self.config.complexity.levels,
            "factors_config": self.config.complexity.factors_config,
            "providers": self.config.providers.providers,
            "credit_cost_usd": self.config.credit_cost_usd,
            "default_provider": self.config.default_provider,
            "ai_analysis_enabled": self.config.ai_analysis_enabled,
            "fallback_enabled": self.config.fallback_enabled,
            "batch_processing_enabled": self.config.batch_processing_enabled,
            "schema_validation_enabled": self.config.schema_validation_enabled,
            "complexity_prompt_template": self.config.complexity_prompt_template,
            "user_message_templates": self.config.user_message_templates
        }
    
    @classmethod
    def from_config(cls, config_dict: Dict[str, Any]) -> 'CostAgent':
        """Create a CostAgent instance from a configuration dictionary."""
        # Reconstruct the configuration objects
        complexity_config = ComplexityConfig(
            levels=config_dict.get("complexity_levels", {}),
            factors_config=config_dict.get("factors_config", {})
        )
        
        provider_config = ProviderConfig(
            providers=config_dict.get("providers", {})
        )
        
        cost_agent_config = CostAgentConfig(
            complexity=complexity_config,
            providers=provider_config,
            credit_cost_usd=config_dict.get("credit_cost_usd", 0.01),
            default_provider=config_dict.get("default_provider", ProviderType.CLAUDE_SONNET),
            ai_analysis_enabled=config_dict.get("ai_analysis_enabled", True),
            fallback_enabled=config_dict.get("fallback_enabled", True),
            batch_processing_enabled=config_dict.get("batch_processing_enabled", True),
            schema_validation_enabled=config_dict.get("schema_validation_enabled", True),
            complexity_prompt_template=config_dict.get("complexity_prompt_template", ""),
            user_message_templates=config_dict.get("user_message_templates", {})
        )
        
        return cls(cost_agent_config)


# Global instance with default configuration
cost_agent = CostAgent() 