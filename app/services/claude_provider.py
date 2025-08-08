import asyncio
import time
import uuid
from typing import Any, Dict, List, Optional
from app.services.base_provider import BaseAIProvider, generate_system_prompt
from app.core.config import settings
from app.tools import tool_registry
from anthropic import AsyncAnthropic
import logging

logger = logging.getLogger(__name__)

class ClaudeSonnetProvider(BaseAIProvider):
    """Anthropic Claude 3.5 Sonnet provider with web search and tool calling for real-time information."""

    def __init__(self):
        super().__init__("claude-sonnet", settings.ai_provider.claude_sonnet_cost)
        if not settings.ai_provider.claude_api_key:
            raise ValueError("Claude API key not configured")
        self.client = AsyncAnthropic(api_key=settings.ai_provider.claude_api_key)
        self.timeout = 30.0  # 30 second timeout for Claude
        
        # Initialize tools from registry
        self.tools = []
        self._initialize_tools()
    
    def _initialize_tools(self):
        """Initialize available tools from the tool registry."""
        try:
            # Get tool schemas from registry
            tool_schemas = tool_registry.get_tool_schemas()
            for schema in tool_schemas:
                # Convert to Claude tool format
                claude_tool = {
                    "type": "function",
                    "function": schema
                }
                self.tools.append(claude_tool)
            
            if self.tools:
                logger.info(f"✅ {len(self.tools)} tools loaded from registry for Claude provider")
        except Exception as e:
            logger.warning(f"⚠️ Could not initialize tools: {e}")
    
    async def _make_api_call(self, query: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """Make Claude API call with web search and tool calling for real-time information."""
        start_time = time.time()
        request_id = str(uuid.uuid4())
        
        # Extract user context and other parameters from context
        user_id = context.get("user_id", "unknown") if context else "unknown"
        detected_language = context.get("detected_language", "en") if context else "en"
        previous_context = context.get("previous_context") if context else None
        user_context = context.get("user_context") if context else None
        
        system_prompt = generate_system_prompt(
            user_id=user_id,
            detected_language=detected_language,
            previous_context=previous_context,
            user_context=user_context
        )
        
        try:
            # Prepare messages
            messages = [{"role": "user", "content": query}]
            
            # Use tools if available and appropriate
            tools_to_use = []
            if self.tools and self._should_use_tools(query, user_context):
                tools_to_use = self.tools
                logger.info(f"🔧 [CLAUDE] Using tools for query: {query[:50]}...")
            
            # Use asyncio.wait_for to add timeout
            response = await asyncio.wait_for(
                self.client.messages.create(
                    model="claude-3-5-sonnet-20241022",
                    max_tokens=500,  # Increased for more detailed responses
                    temperature=0.1,
                    system=system_prompt,
                    messages=messages,
                    tools=tools_to_use if tools_to_use else [{"type": "web_search"}]
                ),
                timeout=self.timeout
            )
            
            # Handle tool calls if any
            if response.content and any(block.type == "tool_use" for block in response.content):
                logger.info(f"🔧 [CLAUDE] Tool calls detected, processing...")
                return await self._handle_tool_calls(response, query, context, start_time, request_id)
            
            if not response.content or not response.content[0].text:
                raise ValueError("Empty response from Claude")
            
            content = "".join([block.text for block in response.content if hasattr(block, 'text')]).strip()
            latency_ms = (time.time() - start_time) * 1000
            tokens_used = response.usage.input_tokens + response.usage.output_tokens if response.usage else 0
            
            # After receiving the response from Claude API
            logger.info(f"[CLAUDE SONNET] Raw response: {repr(response)}")
            
            return {
                "content": content,
                "tokens_used": tokens_used,
                "input_tokens": response.usage.input_tokens if response.usage else 0,
                "output_tokens": response.usage.output_tokens if response.usage else 0,
                "metadata": {
                    "model": "claude-3-5-sonnet-20241022",
                    "finish_reason": response.stop_reason,
                    "provider": "claude-sonnet",
                    "cost": self.cost_per_token,
                    "latency_ms": latency_ms,
                    "request_id": request_id,
                    "cache_hit": False,
                    "rate_limit_status": "ok",
                    "provider_status": "healthy",
                    "error_type": None,
                    "fallback_used": False,
                    "web_search_used": not tools_to_use,
                    "tools_used": bool(tools_to_use)
                }
            }
        except asyncio.TimeoutError:
            latency_ms = (time.time() - start_time) * 1000
            logger.error(f"❌ [CLAUDE] Request timed out after {self.timeout}s")
            raise Exception(f"Claude request timed out after {self.timeout} seconds")
        except Exception as e:
            latency_ms = (time.time() - start_time) * 1000
            logger.error(f"❌ [CLAUDE] API error: {str(e)}")
            raise Exception(f"Claude Sonnet API error: {str(e)}")
    
    def _is_weather_query(self, query: str) -> bool:
        """Check if the query is weather-related."""
        weather_keywords = [
            "weather", "temperature", "rain", "sunny", "cloudy", "forecast",
            "hali ya hewa", "joto", "mvua", "jua", "mawingu", "tabiri"
        ]
        query_lower = query.lower()
        return any(keyword in query_lower for keyword in weather_keywords)
    
    def _is_time_query(self, query: str) -> bool:
        """Check if the query is time-related."""
        time_keywords = [
            "time", "what time", "current time", "clock", "hour", "minute",
            "muda", "saa", "dakika", "wakati", "current", "now"
        ]
        query_lower = query.lower()
        return any(keyword in query_lower for keyword in time_keywords)
    
    def _should_use_tools(self, query: str, user_context: Dict[str, Any] = None) -> bool:
        """Determine if tools should be used for this query."""
        # Use tools for weather or time queries
        if self._is_weather_query(query) or self._is_time_query(query):
            return True
        
        # Use tools if user has weather context
        if user_context and user_context.get("weather_location"):
            return True
        
        return False
    
    async def _handle_tool_calls(self, response, original_query: str, context: Dict[str, Any], start_time: float, request_id: str) -> Dict[str, Any]:
        """Handle tool calls from Claude and return the final response."""
        try:
            # Extract tool calls
            tool_calls = []
            for block in response.content:
                if block.type == "tool_use":
                    tool_calls.append(block)
            
            if not tool_calls:
                raise ValueError("No tool calls found in response")
            
            # Execute tool calls
            tool_results = []
            for tool_call in tool_calls:
                tool_result = await self._execute_tool_call(tool_call, context)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_call.id,
                    "content": tool_result
                })
            
            # Get final response with tool results
            final_response = await asyncio.wait_for(
                self.client.messages.create(
                    model="claude-3-5-sonnet-20241022",
                    max_tokens=500,
                    temperature=0.1,
                    messages=[
                        {"role": "user", "content": original_query},
                        *tool_results
                    ]
                ),
                timeout=self.timeout
            )
            
            if not final_response.content or not final_response.content[0].text:
                raise ValueError("Empty final response from Claude")
            
            content = "".join([block.text for block in final_response.content if hasattr(block, 'text')]).strip()
            latency_ms = (time.time() - start_time) * 1000
            tokens_used = final_response.usage.input_tokens + final_response.usage.output_tokens if final_response.usage else 0
            
            logger.info(f"✅ [CLAUDE] Tool execution completed successfully")
            
            return {
                "content": content,
                "tokens_used": tokens_used,
                "input_tokens": final_response.usage.input_tokens if final_response.usage else 0,
                "output_tokens": final_response.usage.output_tokens if final_response.usage else 0,
                "metadata": {
                    "model": "claude-3-5-sonnet-20241022",
                    "finish_reason": final_response.stop_reason,
                    "provider": "claude-sonnet",
                    "cost": self.cost_per_token,
                    "latency_ms": latency_ms,
                    "request_id": request_id,
                    "cache_hit": False,
                    "rate_limit_status": "ok",
                    "provider_status": "healthy",
                    "error_type": None,
                    "fallback_used": False,
                    "web_search_used": False,
                    "tools_used": True,
                    "tool_calls_executed": len(tool_calls)
                }
            }
            
        except Exception as e:
            logger.error(f"❌ [CLAUDE] Tool call handling error: {str(e)}")
            raise Exception(f"Tool call handling error: {str(e)}")
    
    async def _execute_tool_call(self, tool_call, context: Dict[str, Any]) -> str:
        """Execute a specific tool call using the tool registry."""
        try:
            tool_name = tool_call.name
            tool_params = tool_call.input or {}
            
            # Get tool from registry
            tool = tool_registry.get_tool(tool_name)
            if not tool:
                return f"Unknown tool: {tool_name}"
            
            # Add user context to parameters if available
            if context and context.get("user_context"):
                user_context = context["user_context"]
                # For weather tool, use user's weather location if not specified
                if tool_name == "get_weather" and not tool_params.get("location"):
                    tool_params["location"] = user_context.get("weather_location", "")
            
            # Execute tool
            result = await tool.execute(**tool_params)
            
            # Handle error results
            if "error" in result:
                return f"Sorry, I couldn't execute {tool_name}: {result['error']}"
            
            # Format result for Claude
            if tool_name == "get_weather":
                return self._format_weather_result(result, context)
            elif tool_name == "get_time":
                return self._format_time_result(result, context)
            else:
                # Generic formatting for other tools
                return str(result)
                
        except Exception as e:
            logger.error(f"❌ [CLAUDE] Tool execution error: {str(e)}")
            return f"Sorry, there was an error executing the tool: {str(e)}"
    
    def _format_weather_result(self, weather_data: Dict[str, Any], context: Dict[str, Any]) -> str:
        """Format weather data for Claude response."""
        try:
            location = weather_data.get("location", {})
            current = weather_data.get("current", {})
            
            detected_language = context.get("detected_language", "en") if context else "en"
            
            if detected_language == "sw":
                # Swahili format
                response = f"Hali ya hewa {location.get('name', 'Unknown')}:\n"
                response += f"Joto: {current.get('temp_c', 'N/A')}°C ({current.get('temp_f', 'N/A')}°F)\n"
                response += f"Hali: {current.get('condition', 'N/A')}\n"
                response += f"Unyevu: {current.get('humidity', 'N/A')}%\n"
                response += f"Upepo: {current.get('wind_kph', 'N/A')} km/h {current.get('wind_dir', 'N/A')}"
            else:
                # English format
                response = f"Weather in {location.get('name', 'Unknown')}:\n"
                response += f"Temperature: {current.get('temp_c', 'N/A')}°C ({current.get('temp_f', 'N/A')}°F)\n"
                response += f"Condition: {current.get('condition', 'N/A')}\n"
                response += f"Humidity: {current.get('humidity', 'N/A')}%\n"
                response += f"Wind: {current.get('wind_kph', 'N/A')} km/h {current.get('wind_dir', 'N/A')}"
            
            # Truncate if too long for SMS
            if len(response) > 160:
                response = response[:157] + "..."
            
            return response
            
        except Exception as e:
            logger.error(f"Error formatting weather result: {e}")
            return "Sorry, I couldn't format the weather data properly."
    
    def _format_time_result(self, time_data: Dict[str, Any], context: Dict[str, Any]) -> str:
        """Format time data for Claude response."""
        try:
            detected_language = context.get("detected_language", "en") if context else "en"
            
            if not time_data.get("success", False):
                error_msg = time_data.get("error", "Unknown error")
                if detected_language == "sw":
                    return f"Samahani, sikuweza kupata muda: {error_msg}"
                else:
                    return f"Sorry, I couldn't get the time: {error_msg}"
            
            location = time_data.get("location", "Unknown")
            current_time = time_data.get("current_time", "N/A")
            current_date = time_data.get("current_date", "N/A")
            day_of_week = time_data.get("day_of_week", "N/A")
            
            if detected_language == "sw":
                # Swahili format
                response = f"Muda {location}:\n"
                response += f"Saa: {current_time}\n"
                response += f"Tarehe: {current_date}\n"
                response += f"Siku: {day_of_week}"
            else:
                # English format
                response = f"Time in {location}:\n"
                response += f"Time: {current_time}\n"
                response += f"Date: {current_date}\n"
                response += f"Day: {day_of_week}"
            
            # Truncate if too long for SMS
            if len(response) > 160:
                response = response[:157] + "..."
            
            return response
            
        except Exception as e:
            logger.error(f"Error formatting time result: {e}")
            return "Sorry, I couldn't format the time data properly." 