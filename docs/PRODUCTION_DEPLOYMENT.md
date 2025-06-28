# Production Deployment Guide

This guide covers the complete production deployment process for the SMS-Based AI Chat Service.

## Prerequisites

### System Requirements
- **CPU**: 4+ cores recommended
- **RAM**: 8GB+ minimum, 16GB+ recommended
- **Storage**: 50GB+ available space
- **Network**: Stable internet connection for AI API calls

### Software Requirements
- Docker 20.10+
- Docker Compose 2.0+
- Git
- curl (for health checks)

### External Services
- MongoDB database (Atlas or self-hosted)
- Redis instance (ElastiCache or self-hosted)
- Africa's Talking account
- AI provider API keys (Gemini, Claude, OpenAI)

## Security Checklist

Before deployment, ensure you have:

- [ ] Generated strong, unique passwords for admin users
- [ ] Created secure API keys for all external services
- [ ] Configured proper CORS origins for your domains
- [ ] Set up SSL/TLS certificates for HTTPS
- [ ] Configured firewall rules
- [ ] Set up monitoring and alerting
- [ ] Created backup strategies for databases

## Step-by-Step Deployment

### 1. Environment Configuration

```bash
# Copy the production template
cp env.production.template .env.production

# Edit the configuration file
nano .env.production
```

**Required Environment Variables:**

```bash
# Database Configuration
MONGODB_URL=mongodb://username:password@your-mongodb-host:27017/sms_ai_service
REDIS_URL=redis://username:password@your-redis-host:6379/0

# SMS Gateway Configuration
AFRICAS_TALKING_API_KEY=your_actual_api_key
AFRICAS_TALKING_USERNAME=your_actual_username
SMS_WEBHOOK_SECRET=your_secure_webhook_secret

# Security
SECRET_KEY=your_super_secure_secret_key
JWT_SECRET_KEY=your_jwt_secret_key
ADMIN_PASSWORD=your_secure_admin_password
SUPER_ADMIN_PASSWORD=your_secure_super_admin_password

# AI Provider API Keys
GEMINI_API_KEY=your_gemini_api_key
CLAUDE_API_KEY=your_claude_api_key
OPENAI_API_KEY=your_openai_api_key

# CORS Configuration
CORS_ORIGINS=["https://your-domain.com","https://admin.your-domain.com"]
```

### 2. Database Setup

Ensure your MongoDB and Redis instances are running and accessible:

```bash
# Test MongoDB connection
mongosh "your-mongodb-url" --eval "db.runCommand('ping')"

# Test Redis connection
redis-cli -u "your-redis-url" ping
```

### 3. Deploy the Service

```bash
# Make the deployment script executable
chmod +x deploy-production.sh

# Run the deployment
./deploy-production.sh
```

The deployment script will:
- Validate your environment configuration
- Build and start all services
- Perform health checks
- Verify service readiness

### 4. Verify Deployment

```bash
# Check service health
curl http://localhost:1738/health

# Check detailed health
curl http://localhost:1738/health/detailed

# Check service readiness
curl http://localhost:1738/health/ready
```

### 5. Configure Webhooks

Set up webhook URLs in your SMS provider dashboards:

- **Africa's Talking**: `https://your-domain.com/api/v1/webhooks/sms/at`
- **Twilio**: `https://your-domain.com/api/v1/webhooks/sms/twilio`

## Monitoring and Maintenance

### Health Monitoring

The service provides several health check endpoints:

- `/health` - Basic health status
- `/health/detailed` - Comprehensive system status
- `/health/ready` - Kubernetes readiness probe
- `/health/live` - Kubernetes liveness probe

### Log Monitoring

```bash
# View service logs
docker-compose logs -f

# View specific service logs
docker-compose logs -f app

# View error logs only
docker-compose logs | grep ERROR
```

### Performance Monitoring

Monitor these key metrics:

- **Response Time**: API endpoint response times
- **Memory Usage**: System and application memory
- **CPU Usage**: System CPU utilization
- **Database Connections**: Active database connections
- **SMS Success Rate**: SMS delivery success rate
- **AI Query Costs**: Cost per AI query

### Backup Strategy

#### Database Backups

```bash
# MongoDB backup
mongodump --uri="your-mongodb-url" --out=/backup/$(date +%Y%m%d)

# Redis backup (if using RDB)
redis-cli -u "your-redis-url" BGSAVE
```

#### Configuration Backups

```bash
# Backup environment configuration
cp .env.production /backup/env.production.$(date +%Y%m%d)
```

## Troubleshooting

### Common Issues

#### Service Won't Start
```bash
# Check logs
docker-compose logs app

# Check environment variables
docker-compose config

# Restart services
docker-compose restart
```

#### Database Connection Issues
```bash
# Test database connectivity
docker-compose exec app python -c "
import motor.motor_asyncio
import asyncio
async def test():
    client = motor.motor_asyncio.AsyncIOMotorClient('your-mongodb-url')
    await client.admin.command('ping')
    print('MongoDB connection successful')
asyncio.run(test())
"
```

#### SMS Delivery Issues
```bash
# Check SMS provider configuration
curl http://localhost:1738/api/v1/config

# Test SMS processing
curl -X POST http://localhost:1738/api/v1/webhooks/sms/at \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "from=+254712345678&text=test&to=+254712345678"
```

### Performance Issues

#### High Memory Usage
```bash
# Check memory usage
curl http://localhost:1738/health/detailed | jq '.components.services.memory_manager'

# Restart memory-intensive services
docker-compose restart memory-manager
```

#### Slow Response Times
```bash
# Check AI provider status
curl http://localhost:1738/health/detailed | jq '.components.services.ai_router'

# Check database performance
docker-compose exec mongodb mongosh --eval "db.stats()"
```

## Security Best Practices

### Network Security
- Use HTTPS for all external communications
- Configure firewall rules to restrict access
- Use VPN for admin access
- Implement rate limiting

### Data Security
- Encrypt data at rest
- Use secure API keys
- Implement proper access controls
- Regular security audits

### Application Security
- Keep dependencies updated
- Monitor for security vulnerabilities
- Implement proper logging
- Regular backup testing

## Scaling Considerations

### Horizontal Scaling
- Use load balancers for multiple instances
- Configure shared Redis for session management
- Use MongoDB replica sets for high availability

### Vertical Scaling
- Increase CPU and memory resources
- Optimize database queries
- Implement caching strategies

## Support and Maintenance

### Regular Maintenance Tasks
- [ ] Weekly: Review logs and performance metrics
- [ ] Monthly: Update dependencies and security patches
- [ ] Quarterly: Review and update retention policies
- [ ] Annually: Security audit and penetration testing

### Emergency Procedures
- [ ] Service outage response plan
- [ ] Data breach response plan
- [ ] Backup restoration procedures
- [ ] Rollback procedures

## Contact Information

For production support:
- **Technical Issues**: tech-support@leeway.ai
- **Security Issues**: security@leeway.ai
- **Emergency**: +1-XXX-XXX-XXXX

---

**Last Updated**: January 2025
**Version**: 1.0.0 