from typing import Protocol, Dict, Any, List, Optional
from abc import ABC, abstractmethod
import json
import logging

logger = logging.getLogger(__name__)


class BaseTool(Protocol):
    """Protocol for AI tools that can be called by providers"""
    
    name: str
    description: str
    
    async def execute(self, **kwargs) -> Dict[str, Any]:
        """Execute the tool with given parameters"""
        ...
    
    def get_schema(self) -> Dict[str, Any]:
        """Get the JSON schema for this tool"""
        ...


class ToolRegistry:
    """Registry for managing AI tools"""
    
    def __init__(self):
        self._tools: Dict[str, BaseTool] = {}
    
    def register(self, tool: BaseTool) -> None:
        """Register a tool"""
        self._tools[tool.name] = tool
        logger.info(f"✅ Tool '{tool.name}' registered")
    
    def get_tool(self, name: str) -> Optional[BaseTool]:
        """Get a tool by name"""
        return self._tools.get(name)
    
    def get_all_tools(self) -> List[BaseTool]:
        """Get all registered tools"""
        return list(self._tools.values())
    
    def get_tool_schemas(self) -> List[Dict[str, Any]]:
        """Get JSON schemas for all tools"""
        schemas = []
        for tool in self._tools.values():
            try:
                schema = tool.get_schema()
                schemas.append(schema)
            except Exception as e:
                logger.error(f"Failed to get schema for tool {tool.name}: {e}")
        return schemas
    
    def execute_tool(self, name: str, **kwargs) -> Dict[str, Any]:
        """Execute a tool by name"""
        tool = self.get_tool(name)
        if not tool:
            raise ValueError(f"Tool '{name}' not found")
        
        try:
            return tool.execute(**kwargs)
        except Exception as e:
            logger.error(f"Failed to execute tool {name}: {e}")
            return {"error": str(e)}


# Global tool registry instance
tool_registry = ToolRegistry()

# Import tools to register them
try:
    from .weather_service import weather_service
    from .time_service import time_service
except ImportError as e:
    logger.warning(f"Could not import some tools: {e}") 