# 📚 Virtual Assistant Documentation Index

Welcome to the Virtual Assistant Outbound Sales Manager documentation. This index helps you find the right documentation for your needs.

## 🚀 Getting Started

### **New Users**
1. **[README.md](README.md)** - Project overview and quick start
2. **[SETUP_GUIDE.md](SETUP_GUIDE.md)** - Complete installation guide
3. **Setup UI** - http://localhost:8000/api/v1/setup (after installation)

### **Experienced Users**
1. **[API Documentation](http://localhost:8000/docs)** - Interactive API reference
2. **[Admin Dashboard](http://localhost:8000/api/v1/admin/dashboard)** - System monitoring
3. **Health Check** - `./scripts/health_check.sh`

## 📖 Core Documentation

### **[SETUP_GUIDE.md](SETUP_GUIDE.md)**
**Purpose**: Complete installation and configuration guide
**When to use**: First-time setup, troubleshooting installation issues
**Key sections**:
- Web UI setup (beginner-friendly)
- Command line setup (advanced users)
- Gmail OAuth configuration
- Troubleshooting common issues

### **[OAUTH_MANAGEMENT.md](OAUTH_MANAGEMENT.md)**
**Purpose**: Google OAuth token lifecycle and maintenance
**When to use**: Understanding token refresh, troubleshooting authentication issues
**Key sections**:
- Token lifespan and automatic refresh
- Re-authentication procedures
- Production monitoring recommendations
- Troubleshooting authentication failures

### **[HEALTH_MONITORING.md](HEALTH_MONITORING.md)**
**Purpose**: Comprehensive health monitoring guide (Web UI + Command Line)
**When to use**: System monitoring, troubleshooting, setting up alerts
**Key sections**:
- Health Monitor Web UI features and usage
- Command-line health check script
- Comparison and when to use each method
- Advanced monitoring integrations

### **[FEATURE_REQUESTS.md](FEATURE_REQUESTS.md)**
**Purpose**: Planned enhancements and feature roadmap
**When to use**: Understanding future capabilities, contributing ideas
**Key sections**:
- Upcoming features
- Enhancement priorities
- Community contributions

## 🛠️ Technical Resources

### **API Documentation**
- **URL**: http://localhost:8000/docs
- **Purpose**: Interactive API reference with examples
- **Features**: Test endpoints, view schemas, authentication details

### **Health Monitor UI**
- **URL**: http://localhost:8000/api/v1/health-monitor
- **Purpose**: Real-time system health monitoring dashboard
- **Features**: Visual status indicators, auto-refresh, component health, rate limits

### **Admin Dashboard**
- **URL**: http://localhost:8000/api/v1/admin/dashboard
- **Purpose**: Real-time system monitoring and management
- **Features**: System health, queue statistics, rate limits, Gmail status

### **Setup UI**
- **URL**: http://localhost:8000/api/v1/setup
- **Purpose**: Guided setup wizard for new installations
- **Features**: Step-by-step configuration, OAuth flow, testing

## 🔧 Utilities and Scripts

### **Health Check Script**
- **Location**: `./scripts/health_check.sh`
- **Purpose**: Automated system health monitoring
- **Usage**: 
  ```bash
  ./scripts/health_check.sh
  ALERT_EMAIL=admin@example.com ./scripts/health_check.sh
  ```

### **Setup Script**
- **Location**: `./setup.sh`
- **Purpose**: Automated initial installation
- **Usage**: `./setup.sh`

### **Development Scripts**
- **Location**: `./dev.sh`
- **Purpose**: Development environment management
- **Usage**: `./dev.sh` (interactive menu)

## 📊 Monitoring and Maintenance

### **Daily Operations**
1. **Health Monitor UI**: http://localhost:8000/api/v1/health-monitor
2. **Health Check Script**: `./scripts/health_check.sh`
3. **Admin Dashboard**: http://localhost:8000/api/v1/admin/dashboard
4. **System Logs**: `docker logs va_backend`

### **Weekly Maintenance**
1. **Review authentication logs**: Check for token refresh issues
2. **Queue analysis**: Monitor email queue patterns
3. **Rate limit review**: Ensure optimal sending rates

### **Monthly Tasks**
1. **Token expiry check**: Verify OAuth token health
2. **Performance review**: Analyze system metrics
3. **Backup verification**: Ensure credential backups are current

## 🎯 Quick Reference by Use Case

### **"I'm setting up for the first time"**
1. [SETUP_GUIDE.md](SETUP_GUIDE.md) - Complete installation
2. http://localhost:8000/api/v1/setup - Web UI setup
3. [OAUTH_MANAGEMENT.md](OAUTH_MANAGEMENT.md) - Understanding tokens

### **"Gmail authentication is failing"**
1. [OAUTH_MANAGEMENT.md](OAUTH_MANAGEMENT.md) - Token troubleshooting
2. `./scripts/health_check.sh` - Check current status
3. http://localhost:8000/api/v1/setup - Re-authenticate via UI

### **"I want to monitor the system"**
1. http://localhost:8000/api/v1/health-monitor - Visual health dashboard
2. `./scripts/health_check.sh` - Automated health checks
3. http://localhost:8000/api/v1/admin/dashboard - Real-time dashboard
4. [OAUTH_MANAGEMENT.md](OAUTH_MANAGEMENT.md) - Production monitoring

### **"Something is broken"**
1. http://localhost:8000/api/v1/health-monitor - Visual problem identification
2. `./scripts/health_check.sh` - Detailed issue analysis
3. [SETUP_GUIDE.md](SETUP_GUIDE.md) - Troubleshooting section
4. `docker logs va_backend` - Check detailed logs

### **"I want to integrate with the API"**
1. http://localhost:8000/docs - Interactive API documentation
2. [SETUP_GUIDE.md](SETUP_GUIDE.md) - Configuration options
3. http://localhost:8000/api/v1/admin/dashboard - System status

## 🔍 Troubleshooting Decision Tree

```
Is the system running?
├─ NO → Follow SETUP_GUIDE.md installation
└─ YES → Is Gmail working?
    ├─ NO → Check OAUTH_MANAGEMENT.md
    └─ YES → Is email queuing working?
        ├─ NO → Run ./scripts/health_check.sh
        └─ YES → Check admin dashboard for details
```

## 🌐 External Resources

### **Google OAuth Documentation**
- [OAuth 2.0 for Web Server Applications](https://developers.google.com/identity/protocols/oauth2/web-server)
- [Gmail API Scopes](https://developers.google.com/gmail/api/auth/scopes)
- [Google Cloud Console](https://console.cloud.google.com/)

### **Docker Documentation**
- [Docker Compose](https://docs.docker.com/compose/)
- [Container Logs](https://docs.docker.com/engine/reference/commandline/logs/)

### **RabbitMQ Resources**
- [RabbitMQ Management](http://localhost:15672) (admin/password123)
- [Delayed Message Plugin](https://github.com/rabbitmq/rabbitmq-delayed-message-exchange)

## 📝 Documentation Maintenance

### **Keeping Documentation Current**
- Update version numbers after releases
- Add new troubleshooting scenarios as they arise
- Review OAuth documentation for Google API changes
- Update monitoring recommendations based on production experience

### **Contributing to Documentation**
- Follow existing formatting and structure
- Include practical examples
- Test all commands and URLs
- Consider different user skill levels

---

## 🎯 Quick Commands Reference

```bash
# System health
./scripts/health_check.sh

# Service status
docker-compose ps

# View logs
docker logs va_backend

# Restart services
docker-compose restart

# Complete reset
docker-compose down && docker-compose up -d

# Access health monitor
open http://localhost:8000/api/v1/health-monitor

# Access admin dashboard
open http://localhost:8000/api/v1/admin/dashboard

# Access setup UI
open http://localhost:8000/api/v1/setup

# View API docs
open http://localhost:8000/docs
```

---

**💡 Pro Tip**: Bookmark the admin dashboard (http://localhost:8000/api/v1/admin/dashboard) for quick access to system status and monitoring information. 