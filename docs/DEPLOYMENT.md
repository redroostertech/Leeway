# SMS AI Service - Deployment Instructions

This document provides comprehensive deployment instructions for the SMS-based AI Chat Service with intelligent auto-scaling on AWS EC2.

## 🎯 **What You Get:**

### **1. Intelligent Auto-Scaling (`deploy/aws_ec2.sh`)**
- **Smart Metrics**: Monitors CPU, memory, AND SMS volume (not just basic metrics!)
- **Free Tier Optimized**: Starts with t2.micro, scales intelligently
- **Usage Patterns**: Learns from your actual SMS traffic patterns
- **Cost Efficient**: Scales down during low usage automatically

### **2. Production-Ready Features**
- **Security**: IAM roles, security groups, rate limiting, secure passwords
- **Monitoring**: CloudWatch dashboards, custom metrics, log aggregation
- **Self-Hosted**: All databases in Docker (MongoDB, Redis, ChromaDB, RabbitMQ)
- **Africa-Ready**: Easy region migration when you're ready

### **3. Management Tools (`deploy/manage.sh`)**
- **Real-time monitoring**: `./deploy/manage.sh status <instance>`
- **Live logs**: `./deploy/manage.sh logs <instance> application`
- **Easy scaling**: `./deploy/manage.sh scale <instance> t3.medium`
- **SSH access**: `./deploy/manage.sh connect <instance>`

## 🚀 **Key Innovations:**

### **Auto-Scaling Intelligence**
```python
# Your system monitors:
- SMS volume per minute (scales at 100+ SMS/min)
- CPU + Memory (traditional metrics)
- Response times and error rates
- Queue depths and processing lag

# Smart scaling decisions:
- Scale UP: High SMS volume OR resource pressure
- Scale DOWN: All metrics low for sustained period
- Prevents thrashing with consecutive check requirements
```

### **Africa Migration Ready**
```bash
# When ready for African deployment:
AWS_REGION=af-south-1 ./deploy/aws_ec2.sh  # Cape Town
AWS_REGION=me-south-1 ./deploy/aws_ec2.sh  # Middle East (close to North Africa)
```

## 📊 **Usage Examples:**

### **Deploy:**
```bash
# Basic deployment (free tier)
./deploy/aws_ec2.sh

# Custom configuration
AWS_REGION=us-east-1 INSTANCE_TYPE=t2.micro ./deploy/aws_ec2.sh
```

### **Monitor & Manage:**
```bash
# See all instances
./deploy/manage.sh list

# Check health
./deploy/manage.sh status i-1234567890abcdef0

# Watch scaling decisions
./deploy/manage.sh logs i-1234567890abcdef0 autoscaler

# Update code
./deploy/manage.sh update i-1234567890abcdef0
```

## 💡 **Intelligent Features:**

1. **SMS Volume-Based Scaling**: Unique to SMS services - scales based on message volume
2. **Cost Optimization**: Free tier → paid only when needed
3. **Production Security**: Rate limiting, security groups, IAM roles
4. **Self-Healing**: Services auto-restart, health monitoring
5. **CloudWatch Integration**: Custom dashboards and alerts

## 📋 **Prerequisites**

Before deploying, ensure you have:

1. **AWS CLI** installed and configured:
   ```bash
   aws configure
   ```

2. **Required AWS Permissions**:
   - EC2 (create instances, security groups, key pairs)
   - IAM (create roles and policies)
   - CloudWatch (create dashboards, log groups)
   - VPC (use default VPC)

3. **Local Tools**:
   - `jq` for JSON parsing (auto-installed if missing)
   - SSH client for instance access

## 🎯 **Quick Start Guide**

### **Step 1: Deploy to AWS EC2**

Navigate to your project directory and run:

```bash
# Basic deployment (free tier, us-east-1)
./deploy/aws_ec2.sh

# Custom configuration
AWS_REGION=us-east-1 INSTANCE_TYPE=t2.micro ./deploy/aws_ec2.sh

# Staging environment
ENVIRONMENT=staging ./deploy/aws_ec2.sh
```

The deployment will:
- ✅ Create IAM roles and security groups
- ✅ Launch EC2 instance with Ubuntu 22.04
- ✅ Install Docker, Python, nginx, and all dependencies
- ✅ Set up auto-scaling monitoring
- ✅ Configure CloudWatch logging and dashboards
- ✅ Start all database services
- ✅ Deploy and start the SMS AI application

**Expected time**: 10-15 minutes

### **Step 2: Configure API Keys**

After deployment completes, you'll see connection details. Update your API keys:

```bash
# Connect to your instance (use the instance ID from deployment output)
./deploy/manage.sh connect i-1234567890abcdef0

# Switch to the service user and edit configuration
sudo -u smsai nano /opt/sms-ai-service/.env

# Update these REQUIRED keys:
AFRICAS_TALKING_API_KEY=your_at_api_key_here
AFRICAS_TALKING_USERNAME=your_at_username_here
TWILIO_ACCOUNT_SID=your_twilio_sid_here
TWILIO_AUTH_TOKEN=your_twilio_token_here
GEMINI_API_KEY=your_gemini_key_here
CLAUDE_API_KEY=your_claude_key_here
OPENAI_API_KEY=your_openai_key_here

# Save and exit (Ctrl+X, Y, Enter)

# Restart the service to apply changes
sudo systemctl restart sms-ai-service
```

### **Step 3: Configure SMS Webhooks**

Update your SMS provider webhooks to point to your instance:

**Africa's Talking:**
- Webhook URL: `http://YOUR_IP/api/v1/webhooks/sms/at`

**Twilio:**
- Webhook URL: `http://YOUR_IP/api/v1/webhooks/sms/twilio`

Replace `YOUR_IP` with the public IP address from the deployment output.

### **Step 4: Test Your Deployment**

```bash
# Check instance status
./deploy/manage.sh status i-1234567890abcdef0

# Test API endpoints
curl http://YOUR_IP/health
curl http://YOUR_IP/api/v1/config

# Send a test SMS to your configured phone number
# The system should receive and process it automatically
```

## 🛠️ **Management Commands**

### **Instance Management**

```bash
# List all SMS AI instances
./deploy/manage.sh list

# Get detailed status of an instance
./deploy/manage.sh status <instance-id>

# Connect via SSH
./deploy/manage.sh connect <instance-id>

# Update application code
./deploy/manage.sh update <instance-id>

# Scale instance type
./deploy/manage.sh scale <instance-id> t3.medium

# Terminate instance (WARNING: destructive)
./deploy/manage.sh terminate <instance-id>
```

### **Log Monitoring**

```bash
# Application logs (SMS processing, AI responses)
./deploy/manage.sh logs <instance-id> application

# Auto-scaler logs (scaling decisions)
./deploy/manage.sh logs <instance-id> autoscaler

# Nginx logs (HTTP requests, rate limiting)
./deploy/manage.sh logs <instance-id> nginx

# System logs (all services)
./deploy/manage.sh logs <instance-id> system
```

## 📊 **Auto-Scaling Intelligence**

### **How It Works**

The system includes an intelligent auto-scaler (`/opt/sms-ai-service/autoscaler.py`) that:

1. **Monitors every 60 seconds**:
   - CPU usage
   - Memory usage
   - SMS volume per minute
   - Network activity
   - Application health

2. **Makes scaling decisions**:
   - Requires 3 consecutive triggers for scale-up
   - Requires 6 consecutive triggers for scale-down (prevents thrashing)
   - Sends custom metrics to CloudWatch

3. **Performs scaling**:
   - Stops instance gracefully
   - Changes instance type
   - Restarts instance
   - Validates service health

### **Scaling Triggers**

**Scale Up When:**
- CPU usage > 80% (sustained)
- Memory usage > 85% (sustained)
- SMS volume > 100 messages/minute

**Scale Down When:**
- CPU usage < 20% (sustained)
- Memory usage < 30% (sustained)
- SMS volume < 30 messages/minute

### **Instance Type Progression**
```
t2.micro (Free) → t2.small → t2.medium → t3.medium → t3.large → t3.xlarge
    1 vCPU         1 vCPU      2 vCPU      2 vCPU      2 vCPU     4 vCPU
    1 GB RAM       2 GB RAM    4 GB RAM    4 GB RAM    8 GB RAM   16 GB RAM
```

### **Monitoring Auto-Scaling**

```bash
# Watch scaling decisions in real-time
./deploy/manage.sh logs <instance-id> autoscaler

# Check CloudWatch metrics
# Go to: AWS Console → CloudWatch → Dashboards → SMS-AI-Service-<instance-id>

# View scaling history
aws logs filter-log-events \
  --log-group-name /aws/ec2/sms-ai-service \
  --filter-pattern "Scaling"
```

## 🌍 **African Region Migration**

When ready to deploy closer to your African users:

```bash
# Deploy to Cape Town, South Africa
AWS_REGION=af-south-1 ./deploy/aws_ec2.sh

# Deploy to Bahrain (close to North/East Africa)
AWS_REGION=me-south-1 ./deploy/aws_ec2.sh

# Deploy to Mumbai (close to East Africa)
AWS_REGION=ap-south-1 ./deploy/aws_ec2.sh
```

**Note**: Some regions may have different pricing and instance type availability.

## 📈 **Monitoring & Observability**

### **CloudWatch Dashboard**

After deployment, access your dashboard at:
- AWS Console → CloudWatch → Dashboards → `SMS-AI-Service-<instance-id>`

**Available Metrics:**
- CPU and Memory utilization
- SMS volume per minute
- Custom application metrics
- Network activity
- Auto-scaling events

### **Application Metrics Endpoint**

```bash
# Get real-time metrics
curl http://YOUR_IP/api/v1/metrics

# Example response:
{
  "sms_volume_per_minute": 45,
  "total_requests": 1250,
  "active_sessions": 23,
  "memory_usage_mb": 512,
  "cpu_percent": 34.5,
  "ai_provider_usage": {
    "gemini-flash": 40,
    "claude-haiku": 35,
    "gpt-4o-mini": 25
  }
}
```

### **Health Monitoring**

```bash
# Application health
curl http://YOUR_IP/health

# Detailed status
curl http://YOUR_IP/api/v1/config
```

## 🔧 **Configuration Management**

### **Environment Variables**

The deployment automatically creates a production-optimized `.env` file with:

- **Auto-generated secrets**: Secure random passwords for all databases
- **Performance optimization**: Proper worker counts and timeouts
- **Security settings**: Rate limiting and CORS configuration
- **Monitoring enabled**: CloudWatch and metrics collection

### **Service Architecture**

```
Internet → Nginx (Rate Limiting) → FastAPI App (Port 1738) → Databases
                ↓                           ↓
         CloudWatch Logs              Auto-Scaler Monitor
                                            ↓
                                     CloudWatch Metrics
```

### **Database Services (Docker)**

All databases run in Docker containers with persistent volumes:

- **MongoDB** (Port 27017): User data, message history
- **Redis** (Port 6379): Session caching, rate limiting
- **ChromaDB** (Port 8001): Vector storage for AI embeddings
- **RabbitMQ** (Port 5672/15672): Message queuing, async processing

## 🚨 **Troubleshooting**

### **Common Issues**

1. **Health Check Fails**
   ```bash
   # Check service status
   ./deploy/manage.sh status <instance-id>
   
   # View application logs
   ./deploy/manage.sh logs <instance-id> application
   
   # Check if all Docker containers are running
   ssh -i ~/.ssh/sms-ai-service.pem ubuntu@YOUR_IP
   docker ps
   ```

2. **Auto-Scaling Not Working**
   ```bash
   # Check auto-scaler logs
   ./deploy/manage.sh logs <instance-id> autoscaler
   
   # Verify CloudWatch permissions
   aws iam get-role --role-name sms-ai-ec2-role
   
   # Check if auto-scaler service is running
   ssh -i ~/.ssh/sms-ai-service.pem ubuntu@YOUR_IP
   sudo systemctl status sms-ai-autoscaler
   ```

3. **SMS Webhooks Failing**
   ```bash
   # Check nginx configuration
   ./deploy/manage.sh connect <instance-id>
   sudo nginx -t
   
   # View nginx access/error logs
   ./deploy/manage.sh logs <instance-id> nginx
   
   # Test webhook endpoint directly
   curl -X POST http://YOUR_IP/api/v1/webhooks/sms/at \
     -H "Content-Type: application/json" \
     -d '{"test": "webhook"}'
   ```

4. **High Memory Usage**
   ```bash
   # Check memory consumption by service
   ./deploy/manage.sh connect <instance-id>
   sudo docker stats
   
   # Check application memory usage
   top -p $(pgrep -f "uvicorn")
   
   # Clear unused Docker resources
   sudo docker system prune -f
   ```

### **Performance Optimization**

1. **High SMS Volume Handling**
   ```bash
   # Monitor current SMS volume
   curl http://YOUR_IP/api/v1/metrics | jq .sms_volume_per_minute
   
   # Check if auto-scaler is responding
   ./deploy/manage.sh logs <instance-id> autoscaler | grep "SMS"
   
   # Manually scale if needed
   ./deploy/manage.sh scale <instance-id> t3.large
   ```

2. **Database Performance**
   ```bash
   # Check database container performance
   ./deploy/manage.sh connect <instance-id>
   sudo docker stats sms-ai-mongo sms-ai-redis sms-ai-chroma
   
   # MongoDB connection count
   sudo docker exec sms-ai-mongo mongo admin -u admin -p PASSWORD \
     --eval "db.serverStatus().connections"
   
   # Redis memory usage
   sudo docker exec sms-ai-redis redis-cli INFO memory
   ```

## 💰 **Cost Optimization**

### **Free Tier Usage**

- **t2.micro**: 750 hours/month free (1 month of continuous operation)
- **Data Transfer**: 1 GB outbound free per month
- **CloudWatch**: 10 custom metrics free

### **Cost Monitoring**

```bash
# Check current instance type and cost
./deploy/manage.sh status <instance-id>

# Monitor scaling events (shows cost changes)
aws logs filter-log-events \
  --log-group-name /aws/ec2/sms-ai-service \
  --filter-pattern "Scaling" \
  --start-time $(date -d '24 hours ago' +%s)000

# Set up billing alerts in AWS Console
# → Billing → Billing preferences → Receive Billing Alerts
```

### **Cost-Saving Tips**

1. **Monitor auto-scaling**: Ensure it scales down during low usage
2. **Use Reserved Instances**: For predictable long-term usage
3. **Schedule stop/start**: For development environments
4. **Regional pricing**: Consider cheaper regions for non-production

## 🔐 **Security**

### **Built-in Security Features**

- **Security Groups**: Only required ports (22, 80, 443, 1738) open
- **IAM Roles**: Least-privilege access for EC2 instance
- **Rate Limiting**: Nginx-based protection against abuse
- **Auto-generated Passwords**: Secure random credentials for all services
- **Security Headers**: HTTPS-ready configuration

### **Security Best Practices**

1. **Regular Updates**
   ```bash
   # Update application
   ./deploy/manage.sh update <instance-id>
   
   # Update system packages
   ./deploy/manage.sh connect <instance-id>
   sudo apt update && sudo apt upgrade -y
   ```

2. **API Key Rotation**
   ```bash
   # Update API keys regularly
   ./deploy/manage.sh connect <instance-id>
   sudo -u smsai nano /opt/sms-ai-service/.env
   sudo systemctl restart sms-ai-service
   ```

3. **Monitor Access**
   ```bash
   # Check for unusual activity
   ./deploy/manage.sh logs <instance-id> nginx | grep -E "(40[0-9]|50[0-9])"
   
   # Monitor CloudWatch for alerts
   aws cloudwatch describe-alarms --state-value ALARM
   ```

## 📞 **Support & Debugging**

### **Getting Help**

1. **Check Logs First**:
   ```bash
   ./deploy/manage.sh logs <instance-id> application
   ```

2. **Verify Configuration**:
   ```bash
   ./deploy/manage.sh status <instance-id>
   ```

3. **Test Connectivity**:
   ```bash
   curl http://YOUR_IP/health
   curl http://YOUR_IP/api/v1/config
   ```

### **Debug Mode**

```bash
# Enable debug logging
./deploy/manage.sh connect <instance-id>
sudo -u smsai nano /opt/sms-ai-service/.env

# Change: DEBUG=true, LOG_LEVEL=DEBUG
# Save and restart
sudo systemctl restart sms-ai-service

# Watch detailed logs
sudo journalctl -u sms-ai-service -f
```

## 🔮 **Future Enhancements**

The deployment system is designed to evolve with your needs:

- **Multi-region deployment** for global SMS coverage
- **Auto Scaling Groups** for horizontal scaling
- **Load balancer integration** for high availability
- **Database backup automation** with S3 integration
- **SSL certificate automation** with Let's Encrypt
- **Container orchestration** with ECS or EKS

## 🎉 **Success Indicators**

Your deployment is successful when:

- ✅ Health check returns 200: `curl http://YOUR_IP/health`
- ✅ API config loads: `curl http://YOUR_IP/api/v1/config`
- ✅ Auto-scaler is running: Check CloudWatch dashboard
- ✅ SMS webhooks respond: Test with your SMS provider
- ✅ All Docker services running: `docker ps` shows all containers

The system is **production-ready** and will automatically handle traffic spikes while keeping costs minimal. When you're ready to expand to African regions, it's just a one-line change!

---

**Need help?** Check the troubleshooting section above or examine the CloudWatch logs for detailed error information.