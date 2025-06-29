# Cost Agent - Reusable AI-Powered Cost Analysis

The refactored Cost Agent is now a fully configurable, reusable component that can be easily extracted and used in other projects. It uses AI to analyze query complexity and determine appropriate credit costs.

## Features

- **AI-Powered Analysis**: Uses LLMs to intelligently classify query complexity
- **Fully Configurable**: Customizable complexity levels, pricing, and provider adjustments
- **Type-Safe Provider Validation**: Enum-based providers with automatic validation
- **Multiple Use Cases**: Supports different pricing models for different applications
- **Easy Integration**: Can work with any AI system through configuration
- **Export/Import**: Save and reuse configurations across projects
- **Fallback Support**: Intelligent fallback when AI analysis fails

## Quick Start

### Basic Usage

```python
from cost_agent import CostAgent, ProviderType

# Use default configuration
cost_agent = CostAgent()

# Analyze a query with type-safe provider
result = await cost_agent.calculate_credits_with_provider(
    text="What's the weather today?",
    provider=ProviderType.GEMINI_FLASH  # Type-safe enum
)

print(f"Credits needed: {result['credits_needed']}")
print(f"Cost: ${result['usd_equivalent']:.4f}")
```

### Provider Validation

The Cost Agent now includes robust provider validation to prevent errors:

```python
from cost_agent import CostAgent, ProviderType

cost_agent = CostAgent()

# ✅ Type-safe enum usage (recommended)
result1 = await cost_agent.calculate_credits_with_provider(
    text="Hello",
    provider=ProviderType.CLAUDE_SONNET
)

# ✅ String usage (validated automatically)
result2 = await cost_agent.calculate_credits_with_provider(
    text="Hello", 
    provider="gemini-flash"  # Validated against enum
)

# ✅ Case-insensitive matching
result3 = await cost_agent.calculate_credits_with_provider(
    text="Hello",
    provider="GEMINI-FLASH"  # Works despite different case
)

# ❌ Invalid provider (caught with clear error)
try:
    result4 = await cost_agent.calculate_credits_with_provider(
        text="Hello",
        provider="invalid-provider"  # Raises ValueError
    )
except ValueError as e:
    print(f"Error: {e}")  # Clear error message with valid options
```

### Provider Management

```python
# List available providers
providers = cost_agent.get_available_providers()
print(f"Available: {providers}")  # ['gemini-flash', 'claude-sonnet', 'gpt-4o']

# Check if provider is supported
is_supported = cost_agent.is_provider_supported("gemini-flash")  # True
is_supported = cost_agent.is_provider_supported("invalid")      # False

# Get provider configuration
config = cost_agent.get_provider_config(ProviderType.GPT_4O)
print(f"GPT-4o config: {config}")
```

## Configuration Options

### ProviderType Enum

```python
from cost_agent import ProviderType

# Available providers
ProviderType.GEMINI_FLASH    # "gemini-flash"
ProviderType.CLAUDE_SONNET   # "claude-sonnet" 
ProviderType.GPT_4O          # "gpt-4o"

# Validation methods
ProviderType.from_string("gemini-flash")  # Returns ProviderType.GEMINI_FLASH
ProviderType.from_string("invalid")       # Raises ValueError
```

### ComplexityConfig

Defines the complexity levels and their characteristics:

```python
ComplexityConfig(
    levels={
        "LEVEL_NAME": {
            "credits": int,           # Credits required
            "description": str,       # Description for AI prompt
            "max_length": int,        # Max query length for fallback
            "keywords": List[str]     # Keywords for fallback classification
        }
    },
    factors_config={
        "query_length": ["short", "medium", "long"],
        "reasoning_required": ["minimal", "moderate", "extensive"],
        "domain_knowledge": ["basic", "intermediate", "advanced"],
        "response_expected": ["brief", "detailed", "comprehensive"]
    }
)
```

### ProviderConfig

Defines AI providers and their cost adjustments:

```python
ProviderConfig(
    providers={
        "provider_name": {
            "cost_multiplier": float,  # Cost multiplier
            "adjustment_rules": {      # Credit adjustments per complexity level
                "SIMPLE": 0,
                "MEDIUM": 1,
                "COMPLEX": 2
            }
        }
    }
)
```

### CostAgentConfig

Main configuration object:

```python
CostAgentConfig(
    complexity=ComplexityConfig(),           # Complexity configuration
    providers=ProviderConfig(),              # Provider configuration
    credit_cost_usd=0.01,                   # Cost per credit in USD
    default_provider=ProviderType.CLAUDE_SONNET,  # Type-safe default
    ai_analysis_enabled=True,               # Enable AI analysis
    fallback_enabled=True,                  # Enable fallback classification
    batch_processing_enabled=True,          # Enable batch processing
    schema_validation_enabled=True,         # Enable JSON schema validation
    complexity_prompt_template=str,         # Custom prompt template
    user_message_templates=Dict[str, str]   # Custom user messages
)
```

## Provider Validation Benefits

### 1. Type Safety

```python
# Before (error-prone)
result = await cost_agent.calculate_credits_with_provider(
    text="Hello",
    provider="gemini-flash-typo"  # Typo, but no error until runtime
)

# After (type-safe)
result = await cost_agent.calculate_credits_with_provider(
    text="Hello", 
    provider=ProviderType.GEMINI_FLASH  # IDE autocomplete, compile-time checking
)
```

### 2. Clear Error Messages

```python
# Invalid provider gives helpful error
try:
    result = await cost_agent.calculate_credits_with_provider(
        text="Hello",
        provider="invalid-provider"
    )
except ValueError as e:
    print(e)  # "Invalid provider: invalid-provider. Valid providers: ['gemini-flash', 'claude-sonnet', 'gpt-4o']"
```

### 3. IDE Support

```python
# IDE provides autocomplete
provider = ProviderType.GEMINI_FLASH  # IDE shows all available options

# Type hints work properly
def process_query(provider: ProviderType, text: str):
    return cost_agent.calculate_credits_with_provider(text, provider)
```

### 4. Case-Insensitive Matching

```python
# All of these work:
ProviderType.from_string("gemini-flash")
ProviderType.from_string("GEMINI-FLASH") 
ProviderType.from_string("Gemini-Flash")
```

## Use Cases

### 1. Educational Platform

```python
educational_config = CostAgentConfig(
    credit_cost_usd=0.005,  # Low cost for education
    default_provider=ProviderType.GEMINI_FLASH,  # Cheapest provider
    complexity_prompt_template="""
You are an educational cost classifier. Focus on learning outcomes.
COMPLEXITY LEVELS:
{complexity_levels}
""",
    user_message_templates={
        "simple": "This learning question costs 1 credit.",
        "medium": "This educational query costs 2 credits.",
        "complex": "This advanced learning question costs 4 credits."
    }
)
```

### 2. Enterprise Service

```python
enterprise_config = CostAgentConfig(
    credit_cost_usd=0.10,   # High cost for enterprise
    default_provider=ProviderType.GPT_4O,  # Best quality provider
    fallback_enabled=False, # No fallback for enterprise
    user_message_templates={
        "simple": "This enterprise query costs 1 credit ($0.10).",
        "medium": "This enterprise analysis costs 2 credits ($0.20).",
        "complex": "This enterprise solution costs 4 credits ($0.40)."
    }
)
```

### 3. Premium Service

```python
premium_complexity = ComplexityConfig(
    levels={
        "BASIC": {"credits": 2, "description": "Basic questions"},
        "STANDARD": {"credits": 5, "description": "Standard analysis"},
        "PREMIUM": {"credits": 10, "description": "Premium insights"}
    }
)

premium_config = CostAgentConfig(
    complexity=premium_complexity,
    credit_cost_usd=0.05,
    default_provider=ProviderType.CLAUDE_SONNET,
    user_message_templates={
        "basic": "This premium query costs 2 credits.",
        "standard": "This premium analysis costs 5 credits.",
        "premium": "This premium expert analysis costs 10 credits."
    }
)
```

## Integration with Custom AI Systems

You can easily integrate with any AI system by subclassing the CostAgent:

```python
class CustomCostAgent(CostAgent):
    def __init__(self, config: CostAgentConfig, custom_ai_client):
        super().__init__(config)
        self.custom_ai_client = custom_ai_client
    
    async def analyze_query_complexity(self, text: str, language: str = "en", context: Dict[str, Any] = None) -> Dict[str, Any]:
        if not self.config.ai_analysis_enabled:
            return self._fallback_classification(text)
        
        try:
            prompt = self.complexity_prompt.format(query=text)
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
            if self.config.fallback_enabled:
                return self._fallback_classification(text)
            raise

# Usage
custom_ai_client = YourCustomAIClient()
custom_agent = CustomCostAgent(config, custom_ai_client)
```

## Export and Reuse

Save configurations for reuse in other projects:

```python
# Export configuration
config_dict = cost_agent.export_config()

# Save to file
import json
with open('cost_agent_config.json', 'w') as f:
    json.dump(config_dict, f, indent=2)

# In another project, recreate the agent
with open('cost_agent_config.json', 'r') as f:
    config_dict = json.load(f)
new_agent = CostAgent.from_config(config_dict)
```

## Batch Processing

Analyze multiple queries efficiently:

```python
queries = [
    {"text": "What's the weather?", "provider": ProviderType.GEMINI_FLASH},
    {"text": "How do I start a business?", "provider": ProviderType.CLAUDE_SONNET},
    {"text": "Analyze market trends", "provider": ProviderType.GPT_4O}
]

results = await cost_agent.batch_analyze_queries(queries)
for result in results:
    print(f"Query: {result['complexity_analysis']['query_text']}")
    print(f"Credits: {result['credits_needed']}")
    print(f"Cost: ${result['usd_equivalent']:.4f}")
```

## Migration from Old Version

The refactored Cost Agent maintains backward compatibility. Your existing code will continue to work:

```python
# Old way (still works)
from cost_agent import cost_agent
result = await cost_agent.calculate_credits_with_provider("Hello", "gemini-flash")

# New way (more flexible and type-safe)
from cost_agent import CostAgent, ProviderType
custom_agent = CostAgent()
result = await custom_agent.calculate_credits_with_provider("Hello", ProviderType.GEMINI_FLASH)
```

## Benefits of Refactoring

1. **Reusability**: Easy to extract and use in other projects
2. **Flexibility**: Fully configurable for different use cases
3. **Type Safety**: Enum-based providers prevent errors
4. **Maintainability**: Clean separation of concerns
5. **Testability**: Easy to test with different configurations
6. **Scalability**: Supports complex pricing models
7. **Integration**: Works with any AI system
8. **IDE Support**: Autocomplete and type checking

## Requirements

- Python 3.8+
- Async support
- JSON handling
- Dataclasses (Python 3.7+)

## License

This component can be extracted and used under the same license as the main project. 