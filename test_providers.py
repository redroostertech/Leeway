#!/usr/bin/env python3
"""
Test script to check AI provider structured output.
"""

import asyncio
import sys
import os

# Add the app directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'app'))

from app.services.gemini_provider import GeminiFlashProvider
from app.services.claude_provider import ClaudeSonnetProvider
from app.services.gpt_provider import GPT4oProvider
from app.core.config import settings

async def test_provider(provider_class, provider_name):
    """Test a specific provider."""
    print(f"\n=== Testing {provider_name} ===")
    
    try:
        provider = provider_class()
        
        # Test with a simple classification prompt
        test_prompt = '''You are an AI message classifier for Zara, a friendly SMS-based AI assistant for users across Africa. Your job is to analyze incoming SMS messages and determine the appropriate action to take.

Analyze the following SMS message and respond with a JSON object in this exact format:

{
  "message": "The main message or decision.",
  "summary": "A one-sentence summary of the action.",
  "confidence": float (between 0.1 and 1.0)
}

Guidelines:
- "message": Should describe the action or classification taken (e.g., "AI processing required", "Privacy command detected").
- "summary": A brief summary of the classification (e.g., "Standard AI query", "Privacy management command").
- "confidence": A score between 0.1 and 1.0 indicating how confident you are in this classification.

SMS Message to classify: "Hello, this is a test message"

Respond with ONLY the JSON object, no additional text.'''

        print(f"Sending prompt to {provider_name}...")
        response = await provider.generate_response(test_prompt)
        
        print(f"Response content: {repr(response.content)}")
        print(f"Response error: {response.error}")
        print(f"Response provider: {response.provider}")
        print(f"Response model: {response.model}")
        print(f"Response cost: {response.cost}")
        print(f"Response tokens: {response.tokens_used}")
        print(f"Response latency: {response.latency_ms}ms")
        
        if response.content:
            # Try to parse as JSON
            import json
            try:
                parsed = json.loads(response.content)
                print(f"Parsed JSON: {parsed}")
            except json.JSONDecodeError as e:
                print(f"JSON parse error: {e}")
                print(f"Raw content: {repr(response.content)}")
        
    except Exception as e:
        print(f"Error testing {provider_name}: {e}")

async def main():
    """Main test function."""
    print("Testing AI Provider Structured Output")
    print("=" * 50)
    
    # Test each provider
    providers = [
        (GeminiFlashProvider, "Gemini Flash"),
        (ClaudeSonnetProvider, "Claude Sonnet"),
        (GPT4oProvider, "GPT-4o")
    ]
    
    for provider_class, provider_name in providers:
        await test_provider(provider_class, provider_name)

if __name__ == "__main__":
    asyncio.run(main()) 