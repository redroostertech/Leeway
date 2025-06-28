# SMS AI Service - Database Scripts

This directory contains utility scripts for managing the SMS AI Service database.

## Admin User Injection Script

### `inject_admin_users.py`

Injects super admin users into the MongoDB database with proper password hashing and role assignment.

#### **Super Admin Users**

The script creates these super admin users:

| Username | Email | Role | Password |
|----------|-------|------|----------|
| `admin_west` | michael.westbrooks@redroostertec.com | SUPER_ADMIN | RedBoyz2! |
| `admin_vanpelt` | ron.vanpelt@redroostertec.com | SUPER_ADMIN | RedBoyz2! |

#### **Usage**

```bash
# Basic injection (skip if users already exist)
python scripts/inject_admin_users.py

# Force update existing users
python scripts/inject_admin_users.py --force

# Only verify existing users without injection
python scripts/inject_admin_users.py --verify --no-inject

# List all admin users in database
python scripts/inject_admin_users.py --list --no-inject

# Inject and then verify
python scripts/inject_admin_users.py --inject --verify
```

#### **Command Line Options**

- `--inject` - Inject super admin users (default action)
- `--force` - Force update existing users (overwrites existing data)
- `--verify` - Verify that injected users exist and have correct passwords
- `--list` - List all admin users in the database
- `--no-inject` - Skip injection (useful with --verify or --list)

#### **Examples**

```bash
# Standard deployment injection
python scripts/inject_admin_users.py

# Development - check what's in database
python scripts/inject_admin_users.py --list --no-inject

# Production - force update passwords
python scripts/inject_admin_users.py --force

# Troubleshooting - verify users can login
python scripts/inject_admin_users.py --verify --no-inject
```

#### **Prerequisites**

1. **MongoDB Running**: Ensure MongoDB is running and accessible
   ```bash
   # Start database services
   ./start.sh --services-only
   ```

2. **Virtual Environment**: Activate the Python virtual environment
   ```bash
   source venv/bin/activate
   ```

3. **Environment Variables**: Ensure `.env` file is configured with proper MongoDB URL

#### **Security Features**

- **bcrypt Password Hashing**: Uses secure bcrypt with salt for password storage
- **Unique Constraints**: Prevents duplicate usernames and emails
- **Role-Based Access**: Assigns SUPER_ADMIN role for full system access
- **Safe Updates**: Won't overwrite existing users unless `--force` is used

#### **Database Details**

- **Database**: `sms_ai_service`
- **Collection**: `admin_users`
- **Indexes**: Unique indexes on `username` and `email` fields
- **Connection**: Uses `settings.database.mongodb_url` from configuration

#### **Output Examples**

**Successful Injection:**
```
📱 SMS AI Service - Admin User Injection Script
==================================================
🔧 MongoDB URL: mongodb://admin:password123@localhost:27017/sms_ai_service?authSource=admin
🔑 Password: RedBoyz2!

✅ Successfully connected to MongoDB
✅ Database indexes created/verified

💉 INJECTING SUPER ADMIN USERS
-----------------------------------
✅ Created user: admin_west (michael.westbrooks@redroostertec.com) - Role: super_admin
✅ Created user: admin_vanpelt (ron.vanpelt@redroostertec.com) - Role: super_admin

📊 Injection Summary:
   Total users: 2
   Successful: 2
   Failed: 0

✅ All super admin users injected successfully!

🎉 Script completed successfully!

📌 Login Details:
   Username: admin_west
   Email: michael.westbrooks@redroostertec.com
   Password: RedBoyz2!
   Role: SUPER_ADMIN

   Username: admin_vanpelt
   Email: ron.vanpelt@redroostertec.com
   Password: RedBoyz2!
   Role: SUPER_ADMIN

🌐 Access admin panel at: http://localhost:1738/admin
```

**User Verification:**
```
🔍 VERIFYING INJECTED USERS
------------------------------
✅ admin_west: User exists with correct password and role super_admin
✅ admin_vanpelt: User exists with correct password and role super_admin
✅ All users verified successfully!
```

**Listing Users:**
```
📋 LISTING ADMIN USERS
------------------------------
   Found 2 admin user(s):
   • admin_west (michael.westbrooks@redroostertec.com)
     Role: super_admin | Status: 🟢 Active
     Created: 2025-06-28 12:34:56 | Last Login: Never

   • admin_vanpelt (ron.vanpelt@redroostertec.com)
     Role: super_admin | Status: 🟢 Active
     Created: 2025-06-28 12:34:56 | Last Login: Never
```

#### **Troubleshooting**

**Connection Issues:**
```bash
# Check if MongoDB is running
docker ps | grep mongo

# Start MongoDB if needed
./start.sh --services-only

# Check MongoDB connection manually
docker exec -it sms-ai-mongo mongo admin -u admin -p password123
```

**Permission Issues:**
```bash
# Ensure virtual environment is activated
source venv/bin/activate

# Install dependencies if needed
pip install -r requirements.txt
```

**Database Issues:**
```bash
# Check database configuration
cat .env | grep MONGODB_URL

# Test database connection
python -c "
from motor.motor_asyncio import AsyncIOMotorClient
import asyncio
async def test():
    client = AsyncIOMotorClient('mongodb://admin:password123@localhost:27017/sms_ai_service?authSource=admin')
    await client.admin.command('ping')
    print('✅ MongoDB connection successful')
asyncio.run(test())
"
```

#### **Integration with Deployment**

This script can be integrated into deployment workflows:

**Local Development:**
```bash
# After starting services
./start.sh --services-only
python scripts/inject_admin_users.py
```

**AWS EC2 Deployment:**
```bash
# SSH into deployed instance
./deploy/manage.sh connect <instance-id>

# Run injection script
sudo -u smsai bash
cd /opt/sms-ai-service
source venv/bin/activate
python scripts/inject_admin_users.py --force
```

**Docker Compose:**
```bash
# Add to docker-compose or startup script
docker-compose up -d mongodb
sleep 10  # Wait for MongoDB to start
python scripts/inject_admin_users.py
```

#### **Next Steps After Injection**

1. **Test Admin Login**: Visit `http://localhost:1738/admin` and login
2. **Change Default Passwords**: Update passwords through admin interface
3. **Configure Additional Users**: Add more admin users as needed
4. **Set Up Monitoring**: Monitor admin login attempts and access

#### **Security Recommendations**

- Change default password after first login
- Enable two-factor authentication if available
- Monitor admin access logs
- Use strong passwords in production
- Regularly rotate admin passwords
- Limit admin access to necessary personnel only