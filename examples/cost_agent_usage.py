"""
Example usage of the refactored Cost Agent for different applications.

This demonstrates how to:
1. Use the Cost Agent with custom configurations
2. Export configurations for reuse
3. Create different pricing models for different use cases
4. Integrate with different AI providers
5. Dynamically override ProviderConfig and ProviderType for custom providers
"""

import asyncio
from typing import Dict, Any
from enum import Enum

# Example: How to import and use the Cost Agent in another project
# from cost_agent import CostAgent, CostAgentConfig, ComplexityConfig, ProviderConfig, ProviderType


async def example_basic_usage():
    """Basic usage with default configuration."""
    print("=== Basic Usage Example ===")
    
    # This would be the import in another project
    # from cost_agent import CostAgent
    
    # Use default configuration
    cost_agent = CostAgent()
    
    # Analyze a simple query
    result = await cost_agent.calculate_credits_with_provider(
        text="What's the weather today?",
        provider="gemini-flash"
    )
    
    print(f"Query: What's the weather today?")
    print(f"Credits needed: {result['credits_needed']}")
    print(f"USD equivalent: ${result['usd_equivalent']:.4f}")
    print(f"Complexity: {result['complexity_analysis']['complexity_level']}")
    print(f"User message: {cost_agent.get_user_friendly_message(result)}")
    print()


async def example_custom_pricing_model():
    """Example with custom pricing model for a premium service."""
    print("=== Custom Pricing Model Example ===")
    
    # Create custom complexity levels for a premium service
    premium_complexity = ComplexityConfig(
        levels={
            "BASIC": {
                "credits": 2,
                "description": "Basic questions and simple requests",
                "max_length": 150,
                "keywords": ["what", "when", "where", "basic"]
            },
            "STANDARD": {
                "credits": 5,
                "description": "Standard analysis and advice",
                "max_length": 500,
                "keywords": ["how", "explain", "advice", "help"]
            },
            "PREMIUM": {
                "credits": 10,
                "description": "Premium analysis with detailed insights",
                "max_length": float('inf'),
                "keywords": ["analyze", "comprehensive", "detailed", "expert"]
            }
        },
        factors_config={
            "query_length": ["short", "medium", "long", "extensive"],
            "reasoning_required": ["basic", "moderate", "advanced", "expert"],
            "domain_knowledge": ["general", "specialized", "expert", "research"],
            "response_expected": ["brief", "detailed", "comprehensive", "expert"]
        }
    )
    
    # Custom provider configuration for premium service
    premium_providers = ProviderConfig(
        providers={
            "gpt-4o": {
                "cost_multiplier": 1.0,
                "adjustment_rules": {
                    "BASIC": 0,
                    "STANDARD": 2,
                    "PREMIUM": 5
                }
            },
            "claude-sonnet": {
                "cost_multiplier": 1.2,
                "adjustment_rules": {
                    "BASIC": 1,
                    "STANDARD": 3,
                    "PREMIUM": 6
                }
            }
        }
    )
    
    # Create premium service configuration
    premium_config = CostAgentConfig(
        complexity=premium_complexity,
        providers=premium_providers,
        credit_cost_usd=0.05,  # Higher cost per credit for premium service
        default_provider="gpt-4o",
        user_message_templates={
            "basic": "This premium query costs 2 credits.",
            "standard": "This premium analysis costs 5 credits.",
            "premium": "This premium expert analysis costs 10 credits.",
            "fallback": "This premium query costs {credits} credits."
        }
    )
    
    # Create premium cost agent
    premium_agent = CostAgent(premium_config)
    
    # Test premium queries
    queries = [
        "What's the weather?",
        "How do I start a business?",
        "Analyze the market trends for renewable energy in 2024"
    ]
    
    for query in queries:
        result = await premium_agent.calculate_credits_with_provider(
            text=query,
            provider="gpt-4o"
        )
        
        print(f"Query: {query}")
        print(f"Credits: {result['credits_needed']}")
        print(f"Cost: ${result['usd_equivalent']:.2f}")
        print(f"Complexity: {result['complexity_analysis']['complexity_level']}")
        print(f"Message: {premium_agent.get_user_friendly_message(result)}")
        print()


async def example_export_and_reuse():
    """Example of exporting configuration and reusing it in another project."""
    print("=== Export and Reuse Example ===")
    
    # Create a custom configuration
    custom_config = CostAgentConfig(
        credit_cost_usd=0.02,
        default_provider="gemini-flash",
        ai_analysis_enabled=True,
        fallback_enabled=True
    )
    
    custom_agent = CostAgent(custom_config)
    
    # Export the configuration
    exported_config = custom_agent.export_config()
    print("Exported configuration:")
    print(f"Credit cost: ${exported_config['credit_cost_usd']}")
    print(f"Default provider: {exported_config['default_provider']}")
    print(f"AI analysis enabled: {exported_config['ai_analysis_enabled']}")
    print()
    
    # In another project, you could save this to a file:
    # import json
    # with open('cost_agent_config.json', 'w') as f:
    #     json.dump(exported_config, f, indent=2)
    
    # And then recreate the agent:
    # with open('cost_agent_config.json', 'r') as f:
    #     config_dict = json.load(f)
    # new_agent = CostAgent.from_config(config_dict)
    
    # Recreate agent from exported config
    recreated_agent = CostAgent.from_config(exported_config)
    
    # Test that it works the same
    result1 = await custom_agent.calculate_credits_with_provider("What's the time?")
    result2 = await recreated_agent.calculate_credits_with_provider("What's the time?")
    
    print(f"Original agent credits: {result1['credits_needed']}")
    print(f"Recreated agent credits: {result2['credits_needed']}")
    print(f"Configurations match: {result1['credits_needed'] == result2['credits_needed']}")
    print()


async def example_different_use_cases():
    """Example of different use cases with different configurations."""
    print("=== Different Use Cases Example ===")
    
    # Use case 1: Educational platform (lower costs, more levels)
    educational_config = CostAgentConfig(
        credit_cost_usd=0.005,  # Very low cost for education
        complexity_prompt_template="""
You are an educational cost classifier. Analyze student questions and determine complexity.

COMPLEXITY LEVELS:
{complexity_levels}

Focus on educational value and learning outcomes.
""",
        user_message_templates={
            "simple": "This learning question costs 1 credit.",
            "medium": "This educational query costs 2 credits.",
            "complex": "This advanced learning question costs 4 credits.",
            "fallback": "This educational query costs {credits} credits."
        }
    )
    
    # Use case 2: Enterprise service (higher costs, premium features)
    enterprise_config = CostAgentConfig(
        credit_cost_usd=0.10,  # High cost for enterprise
        ai_analysis_enabled=True,
        fallback_enabled=False,  # No fallback for enterprise
        user_message_templates={
            "simple": "This enterprise query costs 1 credit ($0.10).",
            "medium": "This enterprise analysis costs 2 credits ($0.20).",
            "complex": "This enterprise solution costs 4 credits ($0.40).",
            "fallback": "This enterprise query costs {credits} credits."
        }
    )
    
    # Test both configurations
    educational_agent = CostAgent(educational_config)
    enterprise_agent = CostAgent(enterprise_config)
    
    test_query = "How do I implement a microservices architecture?"
    
    edu_result = await educational_agent.calculate_credits_with_provider(test_query)
    ent_result = await enterprise_agent.calculate_credits_with_provider(test_query)
    
    print(f"Query: {test_query}")
    print(f"Educational cost: ${edu_result['usd_equivalent']:.3f}")
    print(f"Enterprise cost: ${ent_result['usd_equivalent']:.2f}")
    print(f"Educational message: {educational_agent.get_user_friendly_message(edu_result)}")
    print(f"Enterprise message: {enterprise_agent.get_user_friendly_message(ent_result)}")
    print()


async def example_integration_with_custom_ai_router():
    """Example of how to integrate with a custom AI router."""
    print("=== Custom AI Router Integration Example ===")
    
    # This shows how you might integrate with a different AI system
    class CustomCostAgent(CostAgent):
        """Custom Cost Agent that works with a different AI system."""
        
        def __init__(self, config: CostAgentConfig, custom_ai_client):
            super().__init__(config)
            self.custom_ai_client = custom_ai_client
        
        async def analyze_query_complexity(self, text: str, language: str = "en", context: Dict[str, Any] = None) -> Dict[str, Any]:
            """Override to use custom AI client instead of ai_router."""
            if not self.config.ai_analysis_enabled:
                return self._fallback_classification(text)
            
            try:
                prompt = self.complexity_prompt.format(query=text)
                
                # Use custom AI client instead of ai_router
                response = await self.custom_ai_client.analyze_complexity(prompt)
                
                analysis = self._parse_ai_response(response)
                analysis.update({
                    "query_text": text,
                    "language": language,
                    "context": context,
                    "analysis_method": "custom_ai_client"
                })
                
                return analysis
                
            except Exception as e:
                logger.error(f"Error in custom AI complexity analysis: {e}")
                if self.config.fallback_enabled:
                    return self._fallback_classification(text)
                raise
    
    # Example usage (commented out since we don't have the custom client)
    # custom_ai_client = CustomAIClient()
    # custom_agent = CustomCostAgent(cost_agent_config, custom_ai_client)
    
    print("Custom AI router integration pattern demonstrated.")
    print("You can override analyze_query_complexity() to use any AI system.")
    print()


async def example_dynamic_provider_configuration():
    """Example of dynamically overriding ProviderConfig and ProviderType for custom providers."""
    print("=== Dynamic Provider Configuration Example ===")
    
    # Example: Client wants to add their own custom AI providers
    class CustomProviderType(Enum):
        """Custom provider types for a client's specific AI services."""
        OPENAI_GPT4_TURBO = "openai-gpt4-turbo"
        ANTHROPIC_CLAUDE_3_5 = "anthropic-claude-3-5"
        GOOGLE_GEMINI_PRO = "google-gemini-pro"
        CUSTOM_LLAMA = "custom-llama"
        ENTERPRISE_MODEL = "enterprise-model"
        RESEARCH_MODEL = "research-model"
    
    # Create custom provider configuration with dynamic pricing
    custom_providers = ProviderConfig(
        providers={
            CustomProviderType.OPENAI_GPT4_TURBO.value: {
                "cost_multiplier": 1.5,
                "adjustment_rules": {
                    "simple": 1,
                    "medium": 3,
                    "complex": 6
                },
                "metadata": {
                    "provider": "OpenAI",
                    "model": "gpt-4-turbo",
                    "max_tokens": 4096,
                    "supports_vision": True
                }
            },
            CustomProviderType.ANTHROPIC_CLAUDE_3_5.value: {
                "cost_multiplier": 1.8,
                "adjustment_rules": {
                    "simple": 2,
                    "medium": 4,
                    "complex": 8
                },
                "metadata": {
                    "provider": "Anthropic",
                    "model": "claude-3-5-sonnet",
                    "max_tokens": 200000,
                    "supports_vision": True
                }
            },
            CustomProviderType.GOOGLE_GEMINI_PRO.value: {
                "cost_multiplier": 0.8,
                "adjustment_rules": {
                    "simple": 0,
                    "medium": 2,
                    "complex": 4
                },
                "metadata": {
                    "provider": "Google",
                    "model": "gemini-pro",
                    "max_tokens": 32768,
                    "supports_vision": False
                }
            },
            CustomProviderType.CUSTOM_LLAMA.value: {
                "cost_multiplier": 0.3,
                "adjustment_rules": {
                    "simple": 0,
                    "medium": 1,
                    "complex": 2
                },
                "metadata": {
                    "provider": "Custom",
                    "model": "llama-3-8b",
                    "max_tokens": 8192,
                    "supports_vision": False,
                    "deployment": "self-hosted"
                }
            },
            CustomProviderType.ENTERPRISE_MODEL.value: {
                "cost_multiplier": 2.5,
                "adjustment_rules": {
                    "simple": 3,
                    "medium": 6,
                    "complex": 12
                },
                "metadata": {
                    "provider": "Enterprise",
                    "model": "enterprise-gpt-4",
                    "max_tokens": 128000,
                    "supports_vision": True,
                    "security_level": "enterprise-grade"
                }
            },
            CustomProviderType.RESEARCH_MODEL.value: {
                "cost_multiplier": 3.0,
                "adjustment_rules": {
                    "simple": 5,
                    "medium": 10,
                    "complex": 20
                },
                "metadata": {
                    "provider": "Research",
                    "model": "research-claude-3-opus",
                    "max_tokens": 200000,
                    "supports_vision": True,
                    "capabilities": ["research", "analysis", "reasoning"]
                }
            }
        }
    )
    
    # Create custom configuration with dynamic providers
    dynamic_config = CostAgentConfig(
        providers=custom_providers,
        credit_cost_usd=0.03,
        default_provider=CustomProviderType.GOOGLE_GEMINI_PRO.value,
        ai_analysis_enabled=True,
        fallback_enabled=True
    )
    
    # Create cost agent with dynamic provider configuration
    dynamic_agent = CostAgent(dynamic_config)
    
    # Test queries with different custom providers
    test_queries = [
        "What's the weather today?",
        "Explain quantum computing in simple terms",
        "Analyze the impact of AI on healthcare and provide detailed recommendations"
    ]
    
    custom_providers_to_test = [
        CustomProviderType.OPENAI_GPT4_TURBO.value,
        CustomProviderType.ANTHROPIC_CLAUDE_3_5.value,
        CustomProviderType.GOOGLE_GEMINI_PRO.value,
        CustomProviderType.CUSTOM_LLAMA.value,
        CustomProviderType.ENTERPRISE_MODEL.value,
        CustomProviderType.RESEARCH_MODEL.value
    ]
    
    for query in test_queries:
        print(f"\nQuery: {query}")
        print("-" * 50)
        
        for provider in custom_providers_to_test:
            try:
                result = await dynamic_agent.calculate_credits_with_provider(
                    text=query,
                    provider=provider
                )
                
                provider_meta = custom_providers.providers[provider].get("metadata", {})
                print(f"{provider_meta.get('provider', provider)} ({provider_meta.get('model', 'N/A')}):")
                print(f"  Credits: {result['credits_needed']}")
                print(f"  Cost: ${result['usd_equivalent']:.3f}")
                print(f"  Complexity: {result['complexity_analysis']['complexity_level']}")
                
            except ValueError as e:
                print(f"{provider}: {e}")
        
        print()


async def example_provider_configuration_api():
    """Example of a client API that dynamically manages provider configurations."""
    print("=== Provider Configuration API Example ===")
    
    class DynamicProviderManager:
        """Example of how a client might manage dynamic provider configurations."""
        
        def __init__(self):
            self.provider_configs = {}
            self.provider_types = {}
        
        def register_provider(self, provider_id: str, config: Dict[str, Any], provider_type: str = None):
            """Register a new provider configuration dynamically."""
            self.provider_configs[provider_id] = config
            if provider_type:
                self.provider_types[provider_id] = provider_type
            
            print(f"✅ Registered provider: {provider_id}")
            if provider_type:
                print(f"   Type: {provider_type}")
            print(f"   Cost multiplier: {config.get('cost_multiplier', 'N/A')}")
        
        def update_provider_config(self, provider_id: str, new_config: Dict[str, Any]):
            """Update an existing provider configuration."""
            if provider_id in self.provider_configs:
                self.provider_configs[provider_id].update(new_config)
                print(f"✅ Updated provider: {provider_id}")
            else:
                print(f"❌ Provider not found: {provider_id}")
        
        def remove_provider(self, provider_id: str):
            """Remove a provider configuration."""
            if provider_id in self.provider_configs:
                del self.provider_configs[provider_id]
                if provider_id in self.provider_types:
                    del self.provider_types[provider_id]
                print(f"✅ Removed provider: {provider_id}")
            else:
                print(f"❌ Provider not found: {provider_id}")
        
        def create_cost_agent_config(self, credit_cost_usd: float = 0.05, default_provider: str = None) -> CostAgentConfig:
            """Create a CostAgentConfig from the current provider configurations."""
            provider_config = ProviderConfig(providers=self.provider_configs)
            
            return CostAgentConfig(
                providers=provider_config,
                credit_cost_usd=credit_cost_usd,
                default_provider=default_provider or list(self.provider_configs.keys())[0] if self.provider_configs else None,
                ai_analysis_enabled=True,
                fallback_enabled=True
            )
        
        def list_providers(self):
            """List all registered providers."""
            print("\n📋 Registered Providers:")
            for provider_id, config in self.provider_configs.items():
                provider_type = self.provider_types.get(provider_id, "custom")
                cost_mult = config.get("cost_multiplier", "N/A")
                print(f"  {provider_id} ({provider_type}): {cost_mult}x")
    
    # Example usage of the dynamic provider manager
    manager = DynamicProviderManager()
    
    # Register some providers dynamically
    manager.register_provider(
        "azure-openai-gpt4",
        {
            "cost_multiplier": 1.2,
            "adjustment_rules": {"simple": 1, "medium": 2, "complex": 4},
            "metadata": {"provider": "Azure", "model": "gpt-4", "region": "east-us"}
        },
        "azure"
    )
    
    manager.register_provider(
        "aws-bedrock-claude",
        {
            "cost_multiplier": 1.0,
            "adjustment_rules": {"simple": 0, "medium": 2, "complex": 5},
            "metadata": {"provider": "AWS", "model": "claude-3-sonnet", "region": "us-east-1"}
        },
        "aws"
    )
    
    manager.register_provider(
        "local-llama",
        {
            "cost_multiplier": 0.1,
            "adjustment_rules": {"simple": 0, "medium": 1, "complex": 2},
            "metadata": {"provider": "Local", "model": "llama-3-8b", "deployment": "docker"}
        },
        "local"
    )
    
    # List current providers
    manager.list_providers()
    
    # Update a provider configuration
    manager.update_provider_config("azure-openai-gpt4", {
        "cost_multiplier": 1.5,
        "metadata": {"provider": "Azure", "model": "gpt-4-turbo", "region": "east-us"}
    })
    
    # Create a cost agent with the dynamic configuration
    dynamic_config = manager.create_cost_agent_config(
        credit_cost_usd=0.04,
        default_provider="aws-bedrock-claude"
    )
    
    dynamic_agent = CostAgent(dynamic_config)
    
    # Test the dynamic configuration
    test_query = "Explain machine learning concepts"
    print(f"\n🧪 Testing dynamic configuration with query: {test_query}")
    
    for provider in manager.provider_configs.keys():
        try:
            result = await dynamic_agent.calculate_credits_with_provider(
                text=test_query,
                provider=provider
            )
            
            provider_meta = manager.provider_configs[provider].get("metadata", {})
            print(f"{provider_meta.get('provider', provider)}: {result['credits_needed']} credits (${result['usd_equivalent']:.3f})")
            
        except ValueError as e:
            print(f"{provider}: {e}")
    
    print()


async def example_provider_type_extension():
    """Example of extending ProviderType for specific use cases."""
    print("=== Provider Type Extension Example ===")
    
    # Example: Extending ProviderType for a specific domain
    class HealthcareProviderType(Enum):
        """Provider types specifically for healthcare applications."""
        HIPAA_GPT4 = "hipaa-gpt4"
        MEDICAL_CLAUDE = "medical-claude"
        RESEARCH_GEMINI = "research-gemini"
        DIAGNOSTIC_MODEL = "diagnostic-model"
        CLINICAL_ASSISTANT = "clinical-assistant"
    
    class FinancialProviderType(Enum):
        """Provider types specifically for financial applications."""
        COMPLIANCE_GPT4 = "compliance-gpt4"
        TRADING_CLAUDE = "trading-claude"
        RISK_ANALYSIS_MODEL = "risk-analysis-model"
        REGULATORY_ASSISTANT = "regulatory-assistant"
    
    # Create specialized provider configurations
    healthcare_providers = ProviderConfig(
        providers={
            HealthcareProviderType.HIPAA_GPT4.value: {
                "cost_multiplier": 2.0,
                "adjustment_rules": {"simple": 2, "medium": 4, "complex": 8},
                "metadata": {
                    "provider": "OpenAI",
                    "model": "gpt-4",
                    "compliance": "HIPAA",
                    "security_level": "enterprise",
                    "use_case": "healthcare"
                }
            },
            HealthcareProviderType.MEDICAL_CLAUDE.value: {
                "cost_multiplier": 2.2,
                "adjustment_rules": {"simple": 3, "medium": 6, "complex": 12},
                "metadata": {
                    "provider": "Anthropic",
                    "model": "claude-3-sonnet",
                    "compliance": "HIPAA",
                    "security_level": "enterprise",
                    "use_case": "medical_analysis"
                }
            }
        }
    )
    
    financial_providers = ProviderConfig(
        providers={
            FinancialProviderType.COMPLIANCE_GPT4.value: {
                "cost_multiplier": 2.5,
                "adjustment_rules": {"simple": 3, "medium": 6, "complex": 12},
                "metadata": {
                    "provider": "OpenAI",
                    "model": "gpt-4",
                    "compliance": "SOX",
                    "security_level": "enterprise",
                    "use_case": "financial_compliance"
                }
            },
            FinancialProviderType.TRADING_CLAUDE.value: {
                "cost_multiplier": 3.0,
                "adjustment_rules": {"simple": 5, "medium": 10, "complex": 20},
                "metadata": {
                    "provider": "Anthropic",
                    "model": "claude-3-opus",
                    "compliance": "SOX",
                    "security_level": "enterprise",
                    "use_case": "trading_analysis"
                }
            }
        }
    )
    
    # Create specialized cost agents
    healthcare_agent = CostAgent(CostAgentConfig(
        providers=healthcare_providers,
        credit_cost_usd=0.10,  # Higher cost for healthcare
        default_provider=HealthcareProviderType.HIPAA_GPT4.value
    ))
    
    financial_agent = CostAgent(CostAgentConfig(
        providers=financial_providers,
        credit_cost_usd=0.15,  # Higher cost for financial
        default_provider=FinancialProviderType.COMPLIANCE_GPT4.value
    ))
    
    # Test specialized providers
    healthcare_query = "What are the symptoms of diabetes?"
    financial_query = "Analyze the risk factors for this investment portfolio"
    
    print(f"🏥 Healthcare Query: {healthcare_query}")
    for provider in HealthcareProviderType:
        try:
            result = await healthcare_agent.calculate_credits_with_provider(
                text=healthcare_query,
                provider=provider.value
            )
            
            provider_meta = healthcare_providers.providers[provider.value].get("metadata", {})
            print(f"  {provider_meta.get('provider', provider.value)}: {result['credits_needed']} credits (${result['usd_equivalent']:.2f})")
            
        except ValueError as e:
            print(f"  {provider.value}: {e}")
    
    print(f"\n💰 Financial Query: {financial_query}")
    for provider in FinancialProviderType:
        try:
            result = await financial_agent.calculate_credits_with_provider(
                text=financial_query,
                provider=provider.value
            )
            
            provider_meta = financial_providers.providers[provider.value].get("metadata", {})
            print(f"  {provider_meta.get('provider', provider.value)}: {result['credits_needed']} credits (${result['usd_equivalent']:.2f})")
            
        except ValueError as e:
            print(f"  {provider.value}: {e}")
    
    print()


async def main():
    """Run all examples."""
    await example_basic_usage()
    await example_custom_pricing_model()
    await example_export_and_reuse()
    await example_different_use_cases()
    await example_integration_with_custom_ai_router()
    await example_dynamic_provider_configuration()
    await example_provider_configuration_api()
    await example_provider_type_extension()
    
    print("=== Summary ===")
    print("The refactored Cost Agent is now:")
    print("✅ Fully configurable for different use cases")
    print("✅ Easy to extract and reuse in other projects")
    print("✅ Supports custom pricing models")
    print("✅ Can integrate with different AI systems")
    print("✅ Exports/imports configurations")
    print("✅ Maintains backward compatibility")
    print("✅ Supports dynamic provider configuration")
    print("✅ Allows custom ProviderType extensions")
    print("✅ Enables runtime provider management")


if __name__ == "__main__":
    # Note: This would need the actual CostAgent import to run
    # For demonstration purposes, we're showing the structure
    print("This is a demonstration of the refactored Cost Agent usage.")
    print("To run these examples, you would need to import the CostAgent class.")
    print()
    
    # Uncomment to run examples (requires CostAgent import):
    # asyncio.run(main()) 