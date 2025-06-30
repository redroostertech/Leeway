"""
Weather Service with Tool Calling Capabilities

This service integrates with WeatherAPI.com to provide real-time weather data
and can be called as a tool by AI providers for weather-related queries.
"""

import aiohttp
import asyncio
import logging
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone
from dataclasses import dataclass
from loguru import logger
from app.core.config import settings
from app.tools import BaseTool, tool_registry

from ..core.logging import log_error


@dataclass
class WeatherData:
    """Structured weather data from WeatherAPI."""
    location: str
    temperature_c: float
    temperature_f: float
    condition: str
    condition_icon: str
    humidity: int
    wind_speed_kmh: float
    wind_speed_mph: float
    wind_direction: str
    pressure_mb: float
    visibility_km: float
    uv_index: float
    feels_like_c: float
    feels_like_f: float
    last_updated: datetime
    is_day: bool
    forecast_3_days: Optional[List[Dict[str, Any]]] = None


@dataclass
class WeatherToolCall:
    """Tool call for weather data."""
    tool_name: str = "get_weather"
    parameters: Dict[str, Any] = None
    location: str = ""
    include_forecast: bool = False


class WeatherService(BaseTool):
    """Weather service tool for AI providers"""
    
    name = "get_weather"
    description = "Get current weather information for a location"
    
    def __init__(self):
        self.api_key = settings.ai_provider.weather_api_key
        self.base_url = "http://api.weatherapi.com/v1"
        self.session: Optional[aiohttp.ClientSession] = None
    
    async def initialize(self):
        """Initialize the weather service"""
        if not self.api_key:
            logger.warning("Weather API key not configured - weather service disabled")
            return False
        
        try:
            self.session = aiohttp.ClientSession()
            # Test the API connection
            test_url = f"{self.base_url}/current.json"
            params = {
                "key": self.api_key,
                "q": "London",
                "aqi": "no"
            }
            
            async with self.session.get(test_url, params=params) as response:
                if response.status == 200:
                    logger.info("✅ Weather service initialized")
                    return True
                else:
                    logger.error(f"Weather API test failed: {response.status}")
                    return False
                    
        except Exception as e:
            logger.error(f"Failed to initialize weather service: {e}")
            return False
    
    async def cleanup(self):
        """Cleanup the weather service"""
        if self.session:
            await self.session.close()
            logger.info("Weather service cleaned up")
    
    def get_schema(self) -> Dict[str, Any]:
        """Get JSON schema for the weather tool"""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": {
                "type": "object",
                "properties": {
                    "location": {
                        "type": "string",
                        "description": "City name, coordinates, or IP address"
                    },
                    "include_air_quality": {
                        "type": "boolean",
                        "description": "Include air quality data",
                        "default": False
                    }
                },
                "required": ["location"]
            }
        }
    
    async def execute(self, **kwargs) -> Dict[str, Any]:
        """Execute the weather tool"""
        location = kwargs.get("location")
        include_aqi = kwargs.get("include_air_quality", False)
        
        if not location:
            return {"error": "Location parameter is required"}
        
        if not self.session:
            return {"error": "Weather service not initialized"}
        
        try:
            # Get current weather
            current_url = f"{self.base_url}/current.json"
            params = {
                "key": self.api_key,
                "q": location,
                "aqi": "yes" if include_aqi else "no"
            }
            
            async with self.session.get(current_url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    
                    # Extract relevant information
                    current = data.get("current", {})
                    location_info = data.get("location", {})
                    
                    result = {
                        "location": {
                            "name": location_info.get("name"),
                            "region": location_info.get("region"),
                            "country": location_info.get("country"),
                            "lat": location_info.get("lat"),
                            "lon": location_info.get("lon")
                        },
                        "current": {
                            "temp_c": current.get("temp_c"),
                            "temp_f": current.get("temp_f"),
                            "condition": current.get("condition", {}).get("text"),
                            "humidity": current.get("humidity"),
                            "wind_kph": current.get("wind_kph"),
                            "wind_mph": current.get("wind_mph"),
                            "wind_dir": current.get("wind_dir"),
                            "pressure_mb": current.get("pressure_mb"),
                            "feelslike_c": current.get("feelslike_c"),
                            "feelslike_f": current.get("feelslike_f"),
                            "uv": current.get("uv"),
                            "last_updated": current.get("last_updated")
                        }
                    }
                    
                    # Add air quality if requested
                    if include_aqi and "air_quality" in current:
                        result["current"]["air_quality"] = current["air_quality"]
                    
                    return result
                else:
                    error_text = await response.text()
                    logger.error(f"Weather API error: {response.status} - {error_text}")
                    return {"error": f"Weather API error: {response.status}"}
                    
        except Exception as e:
            logger.error(f"Failed to get weather for {location}: {e}")
            return {"error": str(e)}
    
    async def get_forecast(self, location: str, days: int = 3) -> Dict[str, Any]:
        """Get weather forecast for a location"""
        if not self.session:
            return {"error": "Weather service not initialized"}
        
        try:
            forecast_url = f"{self.base_url}/forecast.json"
            params = {
                "key": self.api_key,
                "q": location,
                "days": min(days, 14),  # API limit is 14 days
                "aqi": "no"
            }
            
            async with self.session.get(forecast_url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    return data
                else:
                    error_text = await response.text()
                    logger.error(f"Weather forecast API error: {response.status} - {error_text}")
                    return {"error": f"Weather forecast API error: {response.status}"}
                    
        except Exception as e:
            logger.error(f"Failed to get forecast for {location}: {e}")
            return {"error": str(e)}


# Create and register the weather service
weather_service = WeatherService()
tool_registry.register(weather_service) 