"""
Example demonstrating how the new provider validation solves the coupling issue.

This shows:
1. Type-safe provider usage with enums
2. Automatic validation and error handling
3. Case-insensitive provider matching
4. Clear error messages for invalid providers
"""

import asyncio
from typing import Dict, Any

# Example imports (in real usage, you'd import from your cost_agent module)
# from cost_agent import CostAgent, ProviderType, CostAgentConfig


async def example_type_safe_providers():
    """Example of type-safe provider usage."""
    print("=== Type-Safe Provider Usage ===")
    
    # Create cost agent
    cost_agent = CostAgent()
    
    # Method 1: Using enum (recommended - type safe)
    try:
        result1 = await cost_agent.calculate_credits_with_provider(
            text="What's the weather?",
            provider=ProviderType.GEMINI_FLASH  # Type-safe enum
        )
        print(f"✅ Enum provider: {result1['provider']} - {result1['credits_needed']} credits")
    except Exception as e:
        print(f"❌ Enum provider error: {e}")
    
    # Method 2: Using string (validated automatically)
    try:
        result2 = await cost_agent.calculate_credits_with_provider(
            text="What's the weather?",
            provider="claude-sonnet"  # String, but validated
        )
        print(f"✅ String provider: {result2['provider']} - {result2['credits_needed']} credits")
    except Exception as e:
        print(f"❌ String provider error: {e}")
    
    # Method 3: Case-insensitive matching
    try:
        result3 = await cost_agent.calculate_credits_with_provider(
            text="What's the weather?",
            provider="GEMINI-FLASH"  # Different case, but works
        )
        print(f"✅ Case-insensitive: {result3['provider']} - {result3['credits_needed']} credits")
    except Exception as e:
        print(f"❌ Case-insensitive error: {e}")
    
    print()


async def example_error_handling():
    """Example of error handling for invalid providers."""
    print("=== Error Handling for Invalid Providers ===")
    
    cost_agent = CostAgent()
    
    # Test invalid provider
    invalid_providers = [
        "invalid-provider",
        "gemini-flash-typo",
        "claude_sonnet",  # Wrong separator
        "GPT4O",  # Wrong format
        "random-string"
    ]
    
    for invalid_provider in invalid_providers:
        try:
            result = await cost_agent.calculate_credits_with_provider(
                text="What's the weather?",
                provider=invalid_provider
            )
            print(f"❌ Unexpected success for invalid provider: {invalid_provider}")
        except ValueError as e:
            print(f"✅ Caught invalid provider '{invalid_provider}': {e}")
        except Exception as e:
            print(f"❌ Unexpected error for '{invalid_provider}': {e}")
    
    print()


async def example_provider_management():
    """Example of provider management features."""
    print("=== Provider Management Features ===")
    
    cost_agent = CostAgent()
    
    # List available providers
    available_providers = cost_agent.get_available_providers()
    print(f"Available providers: {available_providers}")
    
    # Check if providers are supported
    test_providers = [
        "gemini-flash",
        "claude-sonnet", 
        "gpt-4o",
        "invalid-provider"
    ]
    
    for provider in test_providers:
        is_supported = cost_agent.is_provider_supported(provider)
        print(f"Provider '{provider}' supported: {is_supported}")
    
    # Get provider configuration
    for provider in available_providers:
        config = cost_agent.get_provider_config(provider)
        print(f"Provider '{provider}' config: {config}")
    
    print()


async def example_custom_provider_config():
    """Example of custom provider configuration."""
    print("=== Custom Provider Configuration ===")
    
    # Create custom provider configuration
    from cost_agent import ProviderConfig, CostAgentConfig, CostAgent
    
    custom_providers = ProviderConfig(
        providers={
            "my-custom-provider": {
                "cost_multiplier": 2.0,
                "adjustment_rules": {
                    "SIMPLE": 1,
                    "MEDIUM": 2,
                    "COMPLEX": 3
                }
            },
            "another-provider": {
                "cost_multiplier": 0.5,
                "adjustment_rules": {
                    "SIMPLE": 0,
                    "MEDIUM": 0,
                    "COMPLEX": 1
                }
            }
        }
    )
    
    # Create custom configuration
    custom_config = CostAgentConfig(
        providers=custom_providers,
        default_provider="my-custom-provider"
    )
    
    # Create custom cost agent
    custom_agent = CostAgent(custom_config)
    
    # Test custom providers
    test_queries = [
        ("Simple question", "my-custom-provider"),
        ("Complex analysis", "another-provider"),
        ("Medium complexity", "my-custom-provider")
    ]
    
    for query_text, provider in test_queries:
        try:
            result = await custom_agent.calculate_credits_with_provider(
                text=query_text,
                provider=provider
            )
            print(f"Query: '{query_text}' with provider '{provider}'")
            print(f"  Credits: {result['credits_needed']}")
            print(f"  Provider adjustment: {result['provider_adjustment']}")
            print(f"  Cost: ${result['usd_equivalent']:.4f}")
        except Exception as e:
            print(f"❌ Error with provider '{provider}': {e}")
    
    print()


async def example_ide_support():
    """Example showing IDE support and autocomplete benefits."""
    print("=== IDE Support and Autocomplete Benefits ===")
    
    # With enums, you get IDE autocomplete
    print("Available ProviderType values:")
    for provider in ProviderType:
        print(f"  - ProviderType.{provider.name} = '{provider.value}'")
    
    # Type hints work properly
    def process_with_provider(provider: ProviderType, text: str):
        """Example function with proper type hints."""
        print(f"Processing '{text}' with provider {provider}")
        return f"Result from {provider.value}"
    
    # IDE will show autocomplete for ProviderType
    result = process_with_provider(ProviderType.GEMINI_FLASH, "test query")
    print(f"Function result: {result}")
    
    print()


async def example_migration_from_strings():
    """Example showing migration from string-based to enum-based usage."""
    print("=== Migration from Strings to Enums ===")
    
    cost_agent = CostAgent()
    
    # Old way (still works, but less safe)
    print("Old way (string-based):")
    try:
        result_old = await cost_agent.calculate_credits_with_provider(
            text="What's the weather?",
            provider="gemini-flash"  # String, but validated
        )
        print(f"  ✅ Success: {result_old['provider']}")
    except Exception as e:
        print(f"  ❌ Error: {e}")
    
    # New way (type-safe)
    print("New way (enum-based):")
    try:
        result_new = await cost_agent.calculate_credits_with_provider(
            text="What's the weather?",
            provider=ProviderType.GEMINI_FLASH  # Enum, type-safe
        )
        print(f"  ✅ Success: {result_new['provider']}")
    except Exception as e:
        print(f"  ❌ Error: {e}")
    
    print("Benefits of enum approach:")
    print("  - IDE autocomplete")
    print("  - Compile-time checking")
    print("  - Refactoring support")
    print("  - Clear documentation")
    print()


async def main():
    """Run all examples."""
    await example_type_safe_providers()
    await example_error_handling()
    await example_provider_management()
    await example_custom_provider_config()
    await example_ide_support()
    await example_migration_from_strings()
    
    print("=== Summary ===")
    print("The new provider validation system provides:")
    print("✅ Type safety with enums")
    print("✅ Automatic validation")
    print("✅ Clear error messages")
    print("✅ Case-insensitive matching")
    print("✅ IDE autocomplete support")
    print("✅ Backward compatibility")
    print("✅ Easy migration path")


if __name__ == "__main__":
    print("This example demonstrates the new provider validation system.")
    print("To run, you would need to import the actual CostAgent and ProviderType classes.")
    print()
    
    # Uncomment to run examples:
    # asyncio.run(main()) 