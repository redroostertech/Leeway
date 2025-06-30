"""
Core configuration management for SMS-Based AI Chat Service.
Handles environment variables, validation, and settings hierarchy.
"""

import os
from typing import List, Dict, Any, Optional
from functools import lru_cache
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings


class DatabaseSettings(BaseSettings):
    """Database configuration settings."""
    
    mongodb_url: str = Field(..., env="MONGODB_URL")
    redis_url: str = Field(..., env="REDIS_URL")
    rabbitmq_url: str = Field(..., env="RABBITMQ_URL")
    
    model_config = {"env_file": ".env", "extra": "ignore", "case_sensitive": False}


class SMSGatewaySettings(BaseSettings):
    """SMS gateway configuration settings."""
    
    # Africa's Talking
    africas_talking_api_key: str = Field(..., env="AFRICAS_TALKING_API_KEY")
    africas_talking_username: str = Field(..., env="AFRICAS_TALKING_USERNAME")
    
    # Twilio
    twilio_account_sid: Optional[str] = Field(None, env="TWILIO_ACCOUNT_SID")
    twilio_auth_token: Optional[str] = Field(None, env="TWILIO_AUTH_TOKEN")
    twilio_phone_number: Optional[str] = Field(None, env="TWILIO_PHONE_NUMBER")
    
    # Provider configuration
    sms_provider_primary: str = Field("africas_talking", env="SMS_PROVIDER_PRIMARY")
    sms_provider_fallback: str = Field("twilio", env="SMS_PROVIDER_FALLBACK")
    
    # SMS settings
    sms_rate_limit: int = Field(60, env="SMS_RATE_LIMIT")
    sms_max_length: int = Field(160, env="SMS_MAX_LENGTH")
    sms_webhook_secret: str = Field(..., env="SMS_WEBHOOK_SECRET")
    sms_delivery_reports: bool = Field(True, env="SMS_DELIVERY_REPORTS")
    
    model_config = {"env_file": ".env", "extra": "ignore", "case_sensitive": False}


class AIProviderSettings(BaseSettings):
    """AI provider configuration settings."""
    
    # API Keys
    gemini_api_key: Optional[str] = Field(None, env="GEMINI_API_KEY")
    claude_api_key: Optional[str] = Field(None, env="CLAUDE_API_KEY")
    openai_api_key: Optional[str] = Field(None, env="OPENAI_API_KEY")
    weather_api_key: Optional[str] = Field(None, env="WEATHER_API_KEY")  # WeatherAPI.com key from .env (WEATHER_API_KEY)
    
    # ChromaDB
    chroma_host: str = Field("chroma", env="CHROMA_HOST")
    chroma_port: int = Field(8000, env="CHROMA_PORT")
    
    # Cost optimization
    ai_routing_enabled: bool = Field(True, env="AI_ROUTING_ENABLED")
    max_cost_per_query: float = Field(0.0035, env="MAX_COST_PER_QUERY")
    cost_tracking_enabled: bool = Field(True, env="COST_TRACKING_ENABLED")
    
    # Free credits for new users
    initial_free_credits: float = Field(0.01, env="INITIAL_FREE_CREDITS")
    
    # Credit system configuration
    free_credits_per_day: int = Field(25, env="FREE_CREDITS_PER_DAY")
    credit_cost_usd: float = Field(0.0035, env="CREDIT_COST_USD")
    
    # Credit pricing tiers (credits per query type)
    simple_query_credits: int = Field(1, env="SIMPLE_QUERY_CREDITS")
    medium_query_credits: int = Field(2, env="MEDIUM_QUERY_CREDITS")
    complex_query_credits: int = Field(4, env="COMPLEX_QUERY_CREDITS")
    
    # Provider costs (USD)
    gemini_flash_cost: float = Field(0.00010, env="GEMINI_FLASH_COST")
    claude_sonnet_cost: float = Field(0.00300, env="CLAUDE_SONNET_COST")  # Higher cost for web search
    gpt_4o_cost: float = Field(0.00500, env="GPT_4O_COST")  # Higher cost for web search
    
    @field_validator("gemini_api_key", "claude_api_key", "openai_api_key", "weather_api_key")
    @classmethod
    def validate_api_keys(cls, v):
        if v is None:
            return v
        if len(v.strip()) < 10:
            raise ValueError("API key must be at least 10 characters long")
        return v.strip()
    
    model_config = {"env_file": ".env", "extra": "ignore", "case_sensitive": False}


class LanguageSettings(BaseSettings):
    """Language and RAG configuration settings."""
    
    # RAG Configuration
    rag_enabled: bool = Field(True, env="RAG_ENABLED")
    embedding_model: str = Field(
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        env="EMBEDDING_MODEL"
    )
    chunk_size: int = Field(256, env="CHUNK_SIZE")
    retrieval_k: int = Field(3, env="RETRIEVAL_K")
    similarity_threshold: float = Field(0.75, env="SIMILARITY_THRESHOLD")
    
    # Language support
    supported_languages: str = Field(
        "sw,en,yo,ha,lg",
        env="SUPPORTED_LANGUAGES"
    )
    fasttext_model_path: str = Field(
        "data/languages/lid.176.bin",
        env="FASTTEXT_MODEL_PATH"
    )
    
    def get_supported_languages_list(self) -> List[str]:
        """Convert comma-separated string to list."""
        return [lang.strip() for lang in self.supported_languages.split(",") if lang.strip()]
    
    model_config = {"env_file": ".env", "extra": "ignore", "case_sensitive": False}


class MemorySettings(BaseSettings):
    """Memory system configuration settings."""
    
    memory_enabled: bool = Field(True, env="MEMORY_ENABLED")
    reflection_enabled: bool = Field(True, env="REFLECTION_ENABLED")
    learning_enabled: bool = Field(True, env="LEARNING_ENABLED")
    working_memory_ttl: int = Field(1800, env="WORKING_MEMORY_TTL")  # 30 minutes
    episodic_memory_retention_days: int = Field(180, env="EPISODIC_MEMORY_RETENTION_DAYS")
    
    model_config = {"env_file": ".env", "extra": "ignore", "case_sensitive": False}


class AfricasTalkingSettings(BaseSettings):
    """Africa's Talking configuration for SMS and USSD payments."""
    
    # API Credentials
    username: str = Field("sandbox", env="AFRICAS_TALKING_USERNAME")
    api_key: Optional[str] = Field(None, env="AFRICAS_TALKING_API_KEY")
    environment: str = Field("sandbox", env="AFRICASTALKING_ENVIRONMENT")
    
    # M-Pesa Configuration
    mpesa_shortcode: str = Field("174379", env="MPESA_SHORTCODE")
    mpesa_passkey: Optional[str] = Field(None, env="MPESA_PASSKEY")
    mpesa_business_shortcode: str = Field("174379", env="MPESA_BUSINESS_SHORTCODE")
    
    # Webhook URLs
    payment_webhook_url: str = Field("http://localhost:1738/api/webhooks/payment/africastalking", env="PAYMENT_WEBHOOK_URL")
    sms_webhook_url: str = Field("http://localhost:1738/api/webhooks/sms/at", env="SMS_WEBHOOK_URL")
    
    # Payment Settings
    payment_enabled: bool = Field(True, env="PAYMENT_ENABLED")
    payment_confirmation_timeout: int = Field(300, env="PAYMENT_CONFIRMATION_TIMEOUT")
    payment_retry_attempts: int = Field(3, env="PAYMENT_RETRY_ATTEMPTS")
    
    model_config = {"env_file": ".env", "extra": "ignore", "case_sensitive": False}


class PaymentSettings(BaseSettings):
    """Payment integration configuration settings."""
    
    # M-Pesa (Direct Integration)
    mpesa_api_key: str = Field(..., env="MPESA_API_KEY")
    mpesa_host: str = Field("uat.openapi.m-pesa.com", env="MPESA_HOST")
    mpesa_port: int = Field(443, env="MPESA_PORT")
    mpesa_context_path: str = Field("/sandbox/ipg/v2/[market]/c2bPayment/singleStage/", env="MPESA_CONTEXT_PATH")
    mpesa_environment: str = Field("sandbox", env="MPESA_ENVIRONMENT")
    mpesa_public_key: str = Field(..., env="MPESA_PUBLIC_KEY")
    mpesa_public_key_context_path: str = Field("/sandbox/ipg/v2/vodafoneGHA/getSession/", env="MPESA_PUBLIC_KEY_CONTEXT_PATH")
    
    # M-Pesa (Africa's Talking Integration)
    mpesa_consumer_key: str = Field("174379", env="MPESA_CONSUMER_KEY")
    mpesa_consumer_secret: Optional[str] = Field(None, env="MPESA_CONSUMER_SECRET")
    mpesa_shortcode: str = Field("174379", env="MPESA_SHORTCODE")
    mpesa_passkey: Optional[str] = Field(None, env="MPESA_PASSKEY")
    mpesa_environment: str = Field("sandbox", env="MPESA_ENVIRONMENT")
    
    model_config = {"env_file": ".env", "extra": "ignore", "case_sensitive": False}


class ApplicationSettings(BaseSettings):
    """Main application configuration settings."""
    
    # Application
    debug: bool = Field(False, env="DEBUG")
    log_level: str = Field("INFO", env="LOG_LEVEL")
    host: str = Field("0.0.0.0", env="HOST")
    port: int = Field(1738, env="PORT")
    workers: int = Field(4, env="WORKERS")
    reload: bool = Field(False, env="RELOAD")
    
    # Security
    secret_key: str = Field(..., env="SECRET_KEY")
    jwt_secret_key: str = Field(..., env="JWT_SECRET_KEY")
    cors_origins: List[str] = Field(
        ["https://admin.leeway.ai", "https://api.leeway.ai"],
        env="CORS_ORIGINS"
    )
    cors_allow_credentials: bool = Field(True, env="CORS_ALLOW_CREDENTIALS")
    cors_max_age: int = Field(3600, env="CORS_MAX_AGE")  # 1 hour
    
    # Testing
    testing: bool = Field(False, env="TESTING")
    mock_sms_providers: bool = Field(False, env="MOCK_SMS_PROVIDERS")
    mock_ai_providers: bool = Field(False, env="MOCK_AI_PROVIDERS")
    mock_payment_providers: bool = Field(False, env="MOCK_PAYMENT_PROVIDERS")
    
    @field_validator("cors_origins", mode="before")
    def parse_cors_origins(cls, v):
        if isinstance(v, str):
            # Handle JSON-like string format
            if v.startswith("[") and v.endswith("]"):
                import json
                return json.loads(v)
            return [origin.strip() for origin in v.split(",")]
        return v
    
    model_config = {"env_file": ".env", "extra": "ignore", "case_sensitive": False}


class Settings:
    """Centralized settings manager."""
    
    def __init__(self):
        self.database = DatabaseSettings()
        self.sms_gateway = SMSGatewaySettings()
        self.ai_provider = AIProviderSettings()
        self.language = LanguageSettings()
        self.memory = MemorySettings()
        self.africas_talking = AfricasTalkingSettings()
        self.payment = PaymentSettings()
        self.application = ApplicationSettings()
    
    @property
    def is_development(self) -> bool:
        """Check if running in development mode."""
        return self.application.debug or self.application.testing
    
    @property
    def is_production(self) -> bool:
        """Check if running in production mode."""
        return not self.is_development
    
    def get_ai_provider_costs(self) -> Dict[str, float]:
        """Get AI provider costs mapping."""
        return {
            "gemini-flash": self.ai_provider.gemini_flash_cost,
            "claude-sonnet": self.ai_provider.claude_sonnet_cost,
            "gpt-4o": self.ai_provider.gpt_4o_cost,
        }
    
    def get_available_ai_providers(self) -> List[str]:
        """Get list of available AI providers based on API keys."""
        providers = []
        if self.ai_provider.gemini_api_key:
            providers.append("gemini-flash")
        if self.ai_provider.claude_api_key:
            providers.append("claude-sonnet")
        if self.ai_provider.openai_api_key:
            providers.append("gpt-4o")
        return providers
    
    def get_sms_providers(self) -> Dict[str, str]:
        """Get SMS provider configuration."""
        return {
            "primary": self.sms_gateway.sms_provider_primary,
            "fallback": self.sms_gateway.sms_provider_fallback,
        }
    
    def validate_configuration(self) -> List[str]:
        """Validate configuration and return list of warnings/errors."""
        warnings = []
        
        # Check AI providers
        available_providers = self.get_available_ai_providers()
        if not available_providers:
            warnings.append("No AI providers configured - service will not function")
        elif len(available_providers) < 2:
            warnings.append("Only one AI provider configured - cost optimization limited")
        
        # Check SMS providers
        if not self.sms_gateway.africas_talking_api_key:
            warnings.append("Africa's Talking API key missing - primary SMS provider unavailable")
        
        if (self.sms_gateway.sms_provider_fallback == "twilio" and 
            not self.sms_gateway.twilio_account_sid):
            warnings.append("Twilio configured as fallback but credentials missing")
        
        # Check security
        if self.application.secret_key == "your-super-secret-key-change-this-in-production":
            warnings.append("Default secret key detected - change for production")
        
        if self.application.jwt_secret_key == "your-jwt-secret-key-change-this-in-production":
            warnings.append("Default JWT secret key detected - change for production")
        
        # Check webhook secret
        if self.sms_gateway.sms_webhook_secret == "default-webhook-secret":
            warnings.append("Default webhook secret detected - change for production")
        
        # Check M-Pesa
        if not self.payment.mpesa_consumer_secret and self.payment.mpesa_environment == "production":
            warnings.append("M-Pesa consumer secret missing for production environment")
        
        # Check database URLs
        if "localhost" in self.database.mongodb_url and self.is_production:
            warnings.append("Using localhost MongoDB URL in production - use production database")
        
        if "localhost" in self.database.redis_url and self.is_production:
            warnings.append("Using localhost Redis URL in production - use production Redis")
        
        # Check admin passwords
        admin_password = os.getenv("ADMIN_PASSWORD", "")
        super_admin_password = os.getenv("SUPER_ADMIN_PASSWORD", "")
        
        if admin_password in ["admin123", "password", ""]:
            warnings.append("Weak admin password detected - use strong password")
        
        if super_admin_password in ["superadmin123", "password", ""]:
            warnings.append("Weak super admin password detected - use strong password")
        
        # Check CORS configuration
        if self.is_production and any("localhost" in origin for origin in self.application.cors_origins):
            warnings.append("Localhost in CORS origins detected in production - remove for security")
        
        # Check debug mode
        if self.application.debug and self.is_production:
            warnings.append("Debug mode enabled in production - disable for security")
        
        return warnings


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Global settings instance
settings = get_settings()