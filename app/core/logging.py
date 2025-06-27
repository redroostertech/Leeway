"""
Logging configuration for SMS-Based AI Chat Service.
Provides structured logging with multiple outputs and performance tracking.
"""

import sys
import logging
from pathlib import Path
from typing import Dict, Any
from loguru import logger
from pydantic import BaseModel

from .config import settings


class LogConfig(BaseModel):
    """Logging configuration model."""
    
    level: str = "INFO"
    format: str = "{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}"
    rotation: str = "100 MB"
    retention: str = "30 days"
    compression: str = "gz"


class SMSLogger:
    """Enhanced logger for SMS AI service with structured logging."""
    
    def __init__(self):
        self.config = LogConfig()
        self._setup_logging()
    
    def _setup_logging(self):
        """Setup loguru logging configuration."""
        # Remove default handler
        logger.remove()
        
        # Console handler
        console_format = (
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
            "<level>{message}</level>"
        )
        
        logger.add(
            sys.stdout,
            format=console_format,
            level=settings.application.log_level,
            colorize=True,
            enqueue=True
        )
        
        # File handler for general logs
        log_dir = Path("logs")
        log_dir.mkdir(exist_ok=True)
        
        logger.add(
            log_dir / "sms_ai_service.log",
            format=self.config.format,
            level=self.config.level,
            rotation=self.config.rotation,
            retention=self.config.retention,
            compression=self.config.compression,
            enqueue=True,
            serialize=True  # JSON format for structured logging
        )
        
        # Separate file for SMS-specific logs
        logger.add(
            log_dir / "sms_operations.log",
            format=self.config.format,
            level="INFO",
            filter=lambda record: "sms" in record["name"].lower() or "sms" in record.get("extra", {}),
            rotation="50 MB",
            retention="60 days",
            compression=self.config.compression,
            enqueue=True,
            serialize=True
        )
        
        # Separate file for AI routing logs
        logger.add(
            log_dir / "ai_routing.log",
            format=self.config.format,
            level="INFO",
            filter=lambda record: "ai" in record["name"].lower() or "routing" in record.get("extra", {}),
            rotation="50 MB",
            retention="30 days",
            compression=self.config.compression,
            enqueue=True,
            serialize=True
        )
        
        # Error file
        logger.add(
            log_dir / "errors.log",
            format=self.config.format,
            level="ERROR",
            rotation="10 MB",
            retention="90 days",
            compression=self.config.compression,
            enqueue=True,
            serialize=True
        )
        
        if settings.application.debug:
            # Debug file in development
            logger.add(
                log_dir / "debug.log",
                format=self.config.format,
                level="DEBUG",
                rotation="20 MB",
                retention="7 days",
                compression=self.config.compression,
                enqueue=True,
                serialize=True
            )
    
    def log_sms_event(self, event_type: str, phone_number: str, message: str = None, 
                      provider: str = None, **kwargs):
        """Log SMS-specific events with structured data."""
        extra_data = {
            "event_type": event_type,
            "phone_number": phone_number,
            "provider": provider,
            "sms": True,
            **kwargs
        }
        
        if message:
            extra_data["message_length"] = len(message)
            extra_data["message_preview"] = message[:50] + "..." if len(message) > 50 else message
        
        logger.bind(**extra_data).info(f"SMS {event_type}: {phone_number}")
    
    def log_ai_routing(self, query: str, provider: str, cost: float, 
                       latency: float = None, success: bool = True, **kwargs):
        """Log AI routing decisions with performance metrics."""
        extra_data = {
            "ai_provider": provider,
            "cost": cost,
            "success": success,
            "routing": True,
            "query_length": len(query),
            **kwargs
        }
        
        if latency:
            extra_data["latency_ms"] = latency
        
        logger.bind(**extra_data).info(
            f"AI routing: {provider} | ${cost:.6f} | {'✓' if success else '✗'}"
        )
    
    def log_memory_operation(self, operation: str, user_id: str, 
                           memory_type: str, **kwargs):
        """Log memory system operations."""
        extra_data = {
            "memory_operation": operation,
            "user_id": user_id,
            "memory_type": memory_type,
            "memory": True,
            **kwargs
        }
        
        logger.bind(**extra_data).info(f"Memory {operation}: {memory_type} for {user_id}")
    
    def log_payment_event(self, event_type: str, user_id: str, amount: float = None, 
                         transaction_id: str = None, **kwargs):
        """Log payment-related events."""
        extra_data = {
            "payment_event": event_type,
            "user_id": user_id,
            "payment": True,
            **kwargs
        }
        
        if amount:
            extra_data["amount"] = amount
        if transaction_id:
            extra_data["transaction_id"] = transaction_id
        
        logger.bind(**extra_data).info(f"Payment {event_type}: {user_id}")
    
    def log_performance_metric(self, metric_name: str, value: float, 
                             unit: str = "ms", **kwargs):
        """Log performance metrics."""
        extra_data = {
            "metric_name": metric_name,
            "metric_value": value,
            "metric_unit": unit,
            "performance": True,
            **kwargs
        }
        
        logger.bind(**extra_data).info(f"Performance: {metric_name} = {value}{unit}")
    
    def log_error_with_context(self, error: Exception, context: Dict[str, Any] = None):
        """Log errors with full context for debugging."""
        extra_data = {
            "error_type": type(error).__name__,
            "error_message": str(error),
            "error": True
        }
        
        if context:
            extra_data.update(context)
        
        logger.bind(**extra_data).error(f"Error: {type(error).__name__}: {str(error)}")


# Global logger instance
sms_logger = SMSLogger()

# Convenience functions for common logging patterns
def log_sms_received(phone_number: str, message: str, provider: str = "africas_talking"):
    """Log incoming SMS message."""
    sms_logger.log_sms_event("received", phone_number, message, provider)

def log_sms_sent(phone_number: str, message: str, provider: str = "africas_talking"):
    """Log outgoing SMS message."""
    sms_logger.log_sms_event("sent", phone_number, message, provider)

def log_ai_query(query: str, provider: str, cost: float, latency: float = None):
    """Log AI query with routing decision."""
    sms_logger.log_ai_routing(query, provider, cost, latency)

def log_memory_access(operation: str, user_id: str, memory_type: str):
    """Log memory system access."""
    sms_logger.log_memory_operation(operation, user_id, memory_type)

def log_payment(event_type: str, user_id: str, amount: float = None):
    """Log payment event."""
    sms_logger.log_payment_event(event_type, user_id, amount)

def log_performance(metric_name: str, value: float, unit: str = "ms"):
    """Log performance metric."""
    sms_logger.log_performance_metric(metric_name, value, unit)

def log_error(error: Exception, context: Dict[str, Any] = None):
    """Log error with context."""
    sms_logger.log_error_with_context(error, context)


# Setup standard Python logging to work with loguru
class InterceptHandler(logging.Handler):
    """Intercept standard logging and route to loguru."""
    
    def emit(self, record):
        # Get corresponding Loguru level if it exists
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        # Find caller from where originated the logged message
        frame, depth = logging.currentframe(), 2
        while frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(level, record.getMessage())


def setup_standard_logging():
    """Setup standard Python logging to work with loguru."""
    # Intercept standard logging
    logging.basicConfig(handlers=[InterceptHandler()], level=0, force=True)
    
    # Silence some noisy loggers
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("asyncio").setLevel(logging.WARNING)


# Initialize logging
setup_standard_logging()