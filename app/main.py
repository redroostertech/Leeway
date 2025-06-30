"""
Main FastAPI application for SMS-Based AI Chat Service.
Production-ready SMS gateway with AI routing and memory management.
"""

import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from .core.config import settings
from .core.logging import logger, log_error, setup_standard_logging
from .api import webhooks, health, admin, user, websocket
from .services.memory_manager import memory_manager
from .services.language_service import language_service
from .services.sms_gateway import sms_gateway
from .services.ai_router import ai_router
from .services.auth_service import auth_service
from .services.queue_processor import queue_processor
from .services.admin_service import test_task_service
from .services.daily_reset_service import daily_reset_service
from .services.payment_request_handler import payment_request_handler
from .tools.weather_service import weather_service


# Startup and shutdown events
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Handle application lifecycle events."""
    # Startup
    logger.info("Starting SMS-Based AI Chat Service...")
    
    try:
        # Validate configuration
        config_warnings = settings.validate_configuration()
        for warning in config_warnings:
            logger.warning(f"Configuration warning: {warning}")
        
        # Initialize services
        logger.info("Initializing services...")
        
        # Initialize language service first (needed by others)
        await language_service.initialize()
        
        # Initialize weather service
        try:
            await weather_service.initialize()
            logger.info("Weather service initialized")
        except Exception as e:
            logger.warning(f"Weather service initialization failed: {e}")
            logger.warning("Weather tool calling will be disabled")
        
        # Initialize memory management
        await memory_manager.initialize()
        
        # Initialize auth service (creates default admin users)
        # await auth_service.initialize_default_users()
        
        # Initialize queue processor
        try:
            await queue_processor.initialize()
            # Start queue processing in background
            asyncio.create_task(queue_processor.start_processing())
            logger.info("Queue processor initialized and started")
        except Exception as e:
            logger.warning(f"Queue processor initialization failed: {e}")
            logger.warning("Server will start without queue processing (AI requests will not be processed)")
        
        # Initialize test task service
        try:
            await test_task_service.initialize()
            logger.info("Test task service initialized")
        except Exception as e:
            logger.warning(f"Test task service initialization failed: {e}")
        
        # Initialize payment request handler
        try:
            await payment_request_handler.initialize()
            logger.info("Payment request handler initialized")
        except Exception as e:
            logger.warning(f"Payment request handler initialization failed: {e}")
            logger.warning("Payment functionality will be disabled")
        
        # Start daily reset service
        try:
            await daily_reset_service.initialize()
            await daily_reset_service.start_consuming()
            logger.info("Daily reset service started")
        except Exception as e:
            logger.warning(f"Daily reset service startup failed: {e}")
            logger.warning("Server will start without daily reset (daily resets will not be automatic)")
        
        # Services are initialized in their constructors
        # but we can verify they're working
        logger.info(f"SMS providers available: {sms_gateway.get_available_providers()}")
        logger.info(f"AI providers available: {ai_router.get_available_providers()}")
        
        logger.info("✅ SMS AI Service startup complete")
        
        yield
        
        # Shutdown
        logger.info("Shutting down SMS-Based AI Chat Service...")
        
        # Stop queue processor
        await queue_processor.stop_processing()
        
        # Stop daily reset service
        await daily_reset_service.stop_consuming()
        
        # Cleanup weather service
        try:
            await weather_service.cleanup()
            logger.info("Weather service cleaned up")
        except Exception as e:
            logger.warning(f"Weather service cleanup failed: {e}")
        
        # Cleanup tasks
        try:
            await memory_manager.cleanup_old_data()
        except Exception as e:
            log_error(e, {"operation": "shutdown_cleanup"})
        
        logger.info("✅ SMS AI Service shutdown complete")
        
    except Exception as e:
        log_error(e, {"operation": "lifespan"})
        raise


# Create FastAPI application
app = FastAPI(
    title="SMS-Based AI Chat Service",
    description="AI-powered SMS gateway for Africa with cost-optimized routing",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.application.debug else None,
    redoc_url="/redoc" if settings.application.debug else None,
    openapi_url="/openapi.json" if settings.application.debug else None
)

# Add middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.application.cors_origins,
    allow_credentials=settings.application.cors_allow_credentials,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
    max_age=settings.application.cors_max_age,
)

# Add trusted host middleware for production
if settings.is_production:
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["*"]  # Configure with actual domains in production
    )


# Exception handlers
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Handle HTTP exceptions with proper logging."""
    log_error(
        Exception(f"HTTP {exc.status_code}: {exc.detail}"),
        {
            "url": str(request.url),
            "method": request.method,
            "status_code": exc.status_code
        }
    )
    
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "error": exc.detail,
            "status_code": exc.status_code
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Handle general exceptions with proper logging."""
    log_error(
        exc,
        {
            "url": str(request.url),
            "method": request.method,
            "type": type(exc).__name__
        }
    )
    
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "error": "Internal server error",
            "status_code": 500
        }
    )


# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all requests for monitoring."""
    start_time = asyncio.get_event_loop().time()
    
    # Log request start
    if settings.application.debug:
        logger.debug(f"Request: {request.method} {request.url}")
    
    # Process request
    try:
        response = await call_next(request)
        
        # Calculate duration
        duration = asyncio.get_event_loop().time() - start_time
        
        # Log response
        logger.info(
            f"{request.method} {request.url} - "
            f"Status: {response.status_code} - "
            f"Duration: {duration:.3f}s"
        )
        
        return response
        
    except Exception as e:
        duration = asyncio.get_event_loop().time() - start_time
        
        log_error(e, {
            "url": str(request.url),
            "method": request.method,
            "duration": duration
        })
        
        raise


# Include routers
app.include_router(webhooks.router, prefix="/api/v1")
app.include_router(health.router, prefix="/api/v1")
app.include_router(admin.router)
app.include_router(user.router)
app.include_router(websocket.router)

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")


# Root endpoint
@app.get("/")
async def root():
    """Root endpoint with service information."""
    return {
        "service": "SMS-Based AI Chat Service",
        "version": "1.0.0",
        "status": "running",
        "description": "AI-powered SMS gateway for Africa",
        "endpoints": {
            "health": "/api/v1/health",
            "webhooks": {
                "africas_talking": "/api/v1/webhooks/sms/at",
                "twilio": "/api/v1/webhooks/sms/twilio"
            },
            "docs": "/docs" if settings.application.debug else "disabled"
        }
    }


# Additional API endpoints for testing and management
@app.get("/api/v1/config")
async def get_config():
    """Get service configuration (debug mode only)."""
    if not settings.application.debug:
        raise HTTPException(status_code=404, detail="Not found")
    
    return {
        "sms_providers": sms_gateway.get_available_providers(),
        "ai_providers": ai_router.get_available_providers(),
        "supported_languages": language_service.get_supported_languages(),
        "cost_tracking": settings.ai_provider.cost_tracking_enabled,
        "memory_enabled": settings.memory.memory_enabled
    }


@app.get("/api/v1/stats")
async def get_stats():
    """Get service statistics (debug mode only)."""
    if not settings.application.debug:
        raise HTTPException(status_code=404, detail="Not found")
    
    return {
        "message": "Stats endpoint - would show usage statistics",
        "providers": {
            "sms": sms_gateway.get_available_providers(),
            "ai": ai_router.get_available_providers()
        }
    }


# Ngrok tunnel information endpoint for development
@app.get("/api/v1/ngrok")
async def get_ngrok_info():
    """Get ngrok tunnel information for webhook setup."""
    if not settings.application.debug:
        raise HTTPException(status_code=404, detail="Not found")
    
    try:
        import httpx
        
        # Try to get ngrok tunnel info
        async with httpx.AsyncClient() as client:
            response = await client.get("http://localhost:4040/api/tunnels")
            
            if response.status_code == 200:
                tunnels = response.json()
                
                webhook_urls = {}
                for tunnel in tunnels.get("tunnels", []):
                    if tunnel.get("proto") == "https":
                        public_url = tunnel.get("public_url")
                        if public_url:
                            webhook_urls["africas_talking"] = f"{public_url}/api/v1/webhooks/sms/at"
                            webhook_urls["twilio"] = f"{public_url}/api/v1/webhooks/sms/twilio"
                            break
                
                return {
                    "ngrok_available": True,
                    "webhook_urls": webhook_urls,
                    "setup_instructions": {
                        "africas_talking": "Set callback URL in Africa's Talking dashboard",
                        "twilio": "Set webhook URL in Twilio phone number configuration"
                    }
                }
    
    except Exception as e:
        logger.debug(f"Ngrok not available: {e}")
    
    return {
        "ngrok_available": False,
        "local_urls": {
            "africas_talking": f"http://localhost:{settings.application.port}/api/v1/webhooks/sms/at",
            "twilio": f"http://localhost:{settings.application.port}/api/v1/webhooks/sms/twilio"
        },
        "note": "Start ngrok with: ngrok http 1738"
    }


if __name__ == "__main__":
    # Setup logging
    setup_standard_logging()
    
    # Run application
    uvicorn.run(
        "app.main:app",
        host=settings.application.host,
        port=settings.application.port,
        reload=settings.application.reload and settings.application.debug,
        workers=1 if settings.application.debug else settings.application.workers,
        log_level=settings.application.log_level.lower(),
        access_log=True
    )