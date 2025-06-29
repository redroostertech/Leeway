# SMS-Based AI Chat Service - Technical Specification

## Executive Summary

This document provides a comprehensive technical specification for the SMS-Based AI Chat Service for Africa. The platform is a sophisticated AI-powered SMS gateway with advanced memory capabilities, RAG (Retrieval-Augmented Generation), cost-optimized AI routing, and multi-database architecture designed for massive scale deployment across Africa's 650M mobile users.

## Architecture Overview

### Core Design Patterns

- **Microservices Architecture**: Containerized services with Docker orchestration
- **Event-Driven Architecture**: Message queues for asynchronous SMS processing
- **Memory-Aware AI**: Multi-layered memory system with SMS session tracking and learning
- **Cost-Optimized AI Routing**: Dynamic API selection (Gemini Flash → Claude Haiku → GPT-4o-mini)
- **RAG Pipeline**: Vector database integration for localized African knowledge retrieval
- **Multi-Provider SMS Gateway**: Africa's Talking + Twilio adapter architecture

### Technology Stack

#### Backend Framework
- **FastAPI**: High-performance async web framework
- **Uvicorn**: ASGI server with WebSocket support
- **Pydantic**: Data validation and settings management

#### AI/ML Stack
- **LangChain Ecosystem**: Agent orchestration and prompt management
  - `langchain>=0.1.0,<0.2.0`
  - `langchain-core>=0.1.16,<0.2.0`
  - `langgraph>=0.0.26,<0.1.0`
- **LlamaIndex**: Document processing and memory management
  - `llama-index>=0.10.1,<0.11.0`
  - `llama-index-core>=0.10.1,<0.11.0`
- **Multi-Provider AI**: Cost-optimized routing across providers
  - Google Gemini Flash (factual queries)
  - Anthropic Claude Haiku (reasoning/multilingual)
  - OpenAI GPT-4o-mini (complex analysis)
- **ChromaDB**: Vector database for African knowledge embeddings
- **fastText**: Language detection for African languages + dialects
- **Sentence Transformers**: Multilingual text embedding generation

#### Database Layer
- **MongoDB**: Primary document database
- **Redis**: Caching and session management
- **ChromaDB**: Vector embeddings storage

#### Message Queue
- **RabbitMQ**: Async task processing
- **Celery**: Distributed task queue

#### SMS & Payment Integrations
- **Africa's Talking API**: Primary SMS gateway for Africa
- **Twilio API**: Fallback SMS provider for global expansion
- **M-Pesa API**: Mobile money integration for Kenya
- **fastText Language Models**: African language detection and processing

## System Architecture

### Directory Structure
```
sms-ai-service/
├── app/
│   ├── core/                 # Core configuration and utilities
│   ├── services/            # Business logic services
│   │   ├── sms_gateway.py   # SMS provider abstraction layer
│   │   ├── ai_router.py     # Cost-optimized AI routing
│   │   ├── payment.py       # M-Pesa and billing integration
│   │   └── language.py      # Multi-language processing
│   ├── agents/              # AI agents and memory system
│   ├── api/                 # REST API endpoints and SMS webhooks
│   ├── models/              # Data models and schemas
│   └── utils/               # Utility functions
├── data/                    # African knowledge base and language models
│   ├── knowledge/           # Agricultural, health, education content
│   ├── languages/           # fastText models for African languages
│   └── pricing/             # Crop prices and market data
├── credentials/             # SMS, AI, and payment API credentials
├── docker/                  # Docker configurations
└── scripts/                 # Setup and utility scripts
```

### Memory System Architecture

#### Four-Layer Memory System for SMS Sessions
1. **Working Memory**: Redis-based SMS conversation state (TTL: 1800s for SMS sessions)
2. **Episodic Memory**: MongoDB user interaction history (farmer queries, locations, crops - 180 days retention)
3. **Semantic Memory**: ChromaDB African knowledge embeddings (agricultural practices, local diseases, market data - persistent)
4. **Meta-Memory**: AI routing performance, user patterns, cost optimization strategies (365 days retention)

#### Key Components
- **SMS Memory Manager** (`app/services/sms_memory_manager.py`): Orchestrates SMS session memory operations
- **Cost Reflection Agent** (`app/agents/cost_reflection_agent.py`): Analyzes AI routing performance and costs
- **African Knowledge Router** (`app/agents/african_knowledge_router.py`): Localized knowledge retrieval
- **SMS Learning Loop** (`app/services/sms_learning_loop.py`): Continuous improvement for SMS interactions

### RAG Pipeline for African Knowledge

#### African Content Processing Flow
1. **Ingestion**: Agricultural, health, education content in local languages
2. **Language Detection**: fastText identification of African languages/dialects
3. **Chunking**: Text segmentation optimized for SMS context (256 tokens, 30 overlap)
4. **Multilingual Embedding**: Sentence transformer encoding with African language support
5. **Geographic Indexing**: ChromaDB vector storage with location metadata
6. **Context Retrieval**: Fast similarity search optimized for <2s SMS response (k=3, threshold=0.75)

#### Hybrid Search Strategy for African Context
- Vector similarity search for semantic matching in local languages
- Geographic filtering for location-specific content (Kenyan vs Nigerian practices)
- Seasonal awareness for agricultural queries
- Cultural context integration for appropriate responses

## Configuration Management

### Environment Variables Structure

```bash
# Database Configuration
MONGODB_URL=mongodb://admin:password123@mongodb:27017/sms_ai_service?authSource=admin
REDIS_URL=redis://redis:6379/0
RABBITMQ_URL=amqp://admin:password123@rabbitmq:5672/sms_ai_service

# SMS Gateway Configuration
AFRICAS_TALKING_API_KEY=your_at_api_key
AFRICAS_TALKING_USERNAME=your_at_username
TWILIO_ACCOUNT_SID=your_twilio_sid
TWILIO_AUTH_TOKEN=your_twilio_token
TWILIO_PHONE_NUMBER=your_twilio_phone_number
SMS_PROVIDER_PRIMARY=africas_talking
SMS_PROVIDER_FALLBACK=twilio

# AI Provider Configuration
GEMINI_API_KEY=your_gemini_key
CLAUDE_API_KEY=your_claude_key
OPENAI_API_KEY=your_openai_key
CHROMA_HOST=chroma
CHROMA_PORT=8000

# Cost Optimization
AI_ROUTING_ENABLED=true
MAX_COST_PER_QUERY=0.0035
COST_TRACKING_ENABLED=true

# Language & RAG Configuration
RAG_ENABLED=true
EMBEDDING_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
CHUNK_SIZE=256
RETRIEVAL_K=3
SIMILARITY_THRESHOLD=0.75
SUPPORTED_LANGUAGES=sw,en,yo,ha,lg
FASTTEXT_MODEL_PATH=data/languages/lid.176.bin

# Memory System for SMS
MEMORY_ENABLED=true
REFLECTION_ENABLED=true
LEARNING_ENABLED=true
WORKING_MEMORY_TTL=1800
EPISODIC_MEMORY_RETENTION_DAYS=180

# Payment Integration
MPESA_CONSUMER_KEY=your_mpesa_consumer_key
MPESA_CONSUMER_SECRET=your_mpesa_consumer_secret
MPESA_SHORTCODE=your_shortcode
```

### Settings Architecture (`app/core/config.py`)
- Pydantic-based configuration management
- Environment variable mapping
- Type validation and defaults
- Hierarchical configuration inheritance

## Service Architecture

### Core Services

#### 1. SMS Gateway Service (`app/services/sms_gateway.py`)
- Multi-provider SMS abstraction (Africa's Talking + Twilio)
- Automatic failover and load balancing
- Rate limiting and retry logic
- SMS delivery confirmation tracking

#### 2. AI Router Service (`app/services/ai_router.py`)
- Cost-optimized AI provider selection
- Real-time cost tracking per query
- Performance monitoring and fallback
- Multi-language prompt optimization

#### 3. African Knowledge Service (`app/services/african_knowledge.py`)
- Localized content management (agriculture, health, education)
- Geographic-aware content retrieval
- Seasonal and cultural context integration
- Multi-language knowledge base operations

#### 4. Payment Service (`app/services/payment.py`)
- M-Pesa integration for Kenya
- Credit balance management
- Usage tracking and billing
- Payment confirmation via SMS

### API Layer

#### REST Endpoints Structure
```
/api/v1/
├── /webhooks/
│   ├── /sms/at          # Africa's Talking SMS webhook
│   └── /sms/twilio      # Twilio SMS webhook
├── /sms/                # SMS operations and history
├── /ai/                 # AI routing and cost analytics
├── /knowledge/          # African knowledge base operations
├── /memory/             # SMS memory system access
├── /payment/            # M-Pesa and billing operations
├── /users/              # User management and profiles
└── /health/             # System monitoring and metrics
```

## Docker Configuration

### Service Orchestration (`docker-compose.yml`)
```yaml
services:
  backend:
    build: .
    ports: ["8000:8000"]
    depends_on: [mongodb, redis, rabbitmq, chroma]
  
  mongodb:
    image: mongo:7
    ports: ["27017:27017"]
    volumes: [mongodb_data:/data/db]
  
  redis:
    image: redis:7-alpine
    ports: ["6379:6379"]
  
  rabbitmq:
    image: rabbitmq:3-management
    ports: ["5672:5672", "15672:15672"]
  
  chroma:
    image: chromadb/chroma:latest
    ports: ["8001:8000"]
    volumes: [chroma_data:/chroma/chroma]
```

### Multi-Stage Dockerfile
- Python 3.11 base image
- Dependency caching optimization
- Production-ready configuration
- Security hardening

## White-Labeling Strategy

### Customization Points

#### 1. Branding & UI
- Template system for custom styling
- Logo and color scheme configuration
- Custom domain support

#### 2. AI Model Configuration
- Swappable LLM backends (Ollama, OpenAI, Azure)
- Custom prompt templates
- Model fine-tuning support

#### 3. Integration Endpoints
- Pluggable authentication providers
- Custom API integrations
- Webhook support

#### 4. Memory System Customization
- Configurable retention policies
- Custom reflection questions
- Brand-specific learning patterns

### Deployment Variants

#### 1. SaaS Multi-Tenant
- Shared infrastructure
- Brand isolation
- Usage-based billing

#### 2. Enterprise On-Premise
- Self-hosted deployment
- Custom security requirements
- Air-gapped environments

#### 3. Hybrid Cloud
- Cloud-managed control plane
- On-premise data processing
- Federated authentication

## Security Architecture

### Authentication & Authorization
- OAuth2 with Google integration
- JWT token management
- Role-based access control (RBAC)

### Data Protection
- Encryption at rest (MongoDB, Redis)
- TLS/SSL for data in transit
- Credential management with proper isolation

### API Security
- Rate limiting per endpoint
- Request validation and sanitization
- CORS configuration
- API key management

## Monitoring & Observability

### Health Checks
- Database connectivity monitoring
- Service availability checks
- Resource utilization tracking

### Logging Strategy
- Structured logging with Loguru
- Centralized log aggregation
- Error tracking and alerting

### Performance Metrics
- Response time monitoring
- Memory usage tracking
- AI model performance metrics

## Scalability Considerations

### Horizontal Scaling
- Stateless application design
- Database read replicas
- Redis clustering for high availability

### Vertical Scaling
- Memory optimization for AI models
- CPU allocation for inference
- Storage scaling for vector databases

### Caching Strategy
- Redis for session data
- Application-level caching
- CDN for static assets

## Development Workflow

### Local Development Setup
```bash
# Clone and setup
git clone <repository>
cd virtual-assistant
chmod +x setup.sh
./setup.sh

# Development server
./start.sh
```

### Testing Strategy
- Unit tests with pytest
- Integration tests for API endpoints
- Performance tests for AI components
- Memory leak detection

### CI/CD Pipeline
- Automated testing on pull requests
- Docker image building and scanning
- Deployment automation
- Environment promotion

## Migration Guide

### From Existing Systems
1. **Data Migration**: Export/import utilities for knowledge bases
2. **Configuration Mapping**: Environment variable translation
3. **API Compatibility**: Wrapper services for legacy endpoints
4. **Gradual Rollout**: Feature flag-based deployment

### Version Upgrade Strategy
- Backward compatibility maintenance
- Database migration scripts
- Configuration validation
- Rollback procedures

## Performance Benchmarks

### Expected Performance Metrics
- **SMS Response Time**: <10s end-to-end (95th percentile)
- **AI Routing Decision**: <100ms for provider selection
- **African Knowledge Retrieval**: <2s for complex queries
- **Memory Operations**: <50ms for SMS context retrieval
- **Concurrent SMS Sessions**: 1000+ per instance
- **Cost per Query**: ≤$0.0035 (weighted average)

### Resource Requirements
- **Minimum**: 8GB RAM, 4 CPU cores, 100GB storage
- **Recommended**: 32GB RAM, 16 CPU cores, 500GB SSD (African knowledge base)
- **Production**: 64GB RAM, 32 CPU cores, 2TB NVMe (650M user scale)

## Support & Maintenance

### Documentation Requirements
- API documentation (OpenAPI/Swagger)
- Deployment guides
- Troubleshooting runbooks
- User manuals

### Support Channels
- Technical documentation wiki
- Issue tracking system
- Community forums
- Professional support tiers

## Cost Optimization

### Infrastructure Costs
- Compute optimization strategies
- Storage tiering policies
- Network bandwidth management
- Reserved instance utilization

### Operational Costs
- Automated scaling policies
- Resource monitoring and alerts
- Maintenance automation
- Support tier structuring

## Compliance & Governance

### Data Governance
- Data retention policies
- Privacy compliance (GDPR, CCPA)
- Data classification and handling
- Audit trail maintenance

### Security Compliance
- SOC 2 Type II preparation
- OWASP security guidelines
- Penetration testing schedule
- Vulnerability management

## Future Roadmap

### Planned Enhancements
- Multi-modal AI support (vision, audio)
- Advanced analytics dashboard
- Workflow automation tools
- Third-party marketplace

### Technology Evolution
- Next-generation AI models
- Edge computing deployment
- Blockchain integration options
- IoT device connectivity

---

## Quick Start Guide

### Prerequisites
- Docker & Docker Compose
- Python 3.11+
- Git
- 8GB+ RAM

### Installation Steps
```bash
# 1. Clone repository
git clone <your-repo-url>
cd sms-ai-service

# 2. Configure environment
cp .env.example .env
# Edit .env with SMS, AI, and payment API credentials

# 3. Download African language models
./scripts/download_language_models.sh

# 4. Setup and run
chmod +x setup.sh start.sh
./setup.sh
./start.sh
```

### Verification
- SMS Webhook API: http://localhost:8000/api/v1/webhooks/sms/at
- Admin Dashboard: http://localhost:8000/admin
- ChromaDB (African Knowledge): http://localhost:8001
- RabbitMQ Management: http://localhost:15672
- Cost Analytics: http://localhost:8000/analytics

---

*This specification provides the foundation for building and deploying the SMS-Based AI Chat Service across Africa, with focus on cost optimization, multi-language support, and massive scale architecture.*