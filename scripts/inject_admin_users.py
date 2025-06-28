#!/usr/bin/env python3
"""
SMS AI Service - Admin User Database Injection Script
Injects super admin users into the MongoDB database
"""

import asyncio
import sys
import os
from datetime import datetime
from typing import Optional

# Add the project root to Python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import ValidationError

# Import models and configuration
from app.models.admin import AdminUser, AdminRole
from app.core.config import settings
from app.core.logging import logger
from app.services.auth_service import AuthService

class AdminUserInjector:
    """Handles injection of admin users into the database."""
    
    def __init__(self):
        self.client: Optional[AsyncIOMotorClient] = None
        self.db = None
        self.collection = None
        # Allow password to be set via environment variable
        self.password = os.getenv("ADMIN_PASSWORD", "RedBoyz2!")
        self._validate_password()
        # Initialize auth service for password hashing
        self.auth_service = AuthService()
        
    def _validate_password(self):
        """Validate that the password meets security requirements."""
        if len(self.password) < 8:
            raise ValueError("Password must be at least 8 characters long")
        if not any(c.isupper() for c in self.password):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.islower() for c in self.password):
            raise ValueError("Password must contain at least one lowercase letter")
        if not any(c.isdigit() for c in self.password):
            raise ValueError("Password must contain at least one digit")
        if not any(c in "!@#$%^&*()_+-=[]{}|;:,.<>?" for c in self.password):
            raise ValueError("Password must contain at least one special character")
    
    async def connect_database(self):
        """Connect to MongoDB database."""
        try:
            # Validate MongoDB URL format
            if not settings.database.mongodb_url.startswith(('mongodb://', 'mongodb+srv://')):
                raise ValueError("Invalid MongoDB URL format. Must start with 'mongodb://' or 'mongodb+srv://'")
            
            logger.info(f"Connecting to MongoDB: {settings.database.mongodb_url}")
            self.client = AsyncIOMotorClient(settings.database.mongodb_url)
            self.db = self.client.sms_ai_service
            self.collection = self.db.admin_users
            
            # Test connection
            await self.client.admin.command('ping')
            logger.info("✅ Successfully connected to MongoDB")
            
            # Create indexes for better performance
            await self.collection.create_index("username", unique=True)
            await self.collection.create_index("email", unique=True)
            logger.info("✅ Database indexes created/verified")
            
        except Exception as e:
            logger.error(f"❌ Failed to connect to MongoDB: {e}")
            raise
    
    async def disconnect_database(self):
        """Disconnect from MongoDB."""
        if self.client:
            self.client.close()
            logger.info("✅ Disconnected from MongoDB")
    
    async def user_exists(self, username: str, email: str) -> bool:
        """Check if user already exists by username or email."""
        try:
            existing_user = await self.collection.find_one({
                "$or": [
                    {"username": username},
                    {"email": email}
                ]
            })
            return existing_user is not None
        except Exception as e:
            logger.error(f"❌ Failed to check if user exists: {e}")
            # Re-raise the exception to maintain consistency with other methods
            raise
    
    async def create_admin_user(self, username: str, email: str, role: AdminRole, force_update: bool = False) -> bool:
        """Create or update an admin user."""
        try:
            # Check if user already exists
            if await self.user_exists(username, email) and not force_update:
                logger.warning(f"⚠️  User {username} ({email}) already exists. Use --force to update.")
                return False
            
            # Hash the password
            password_hash = self.auth_service.hash_password(self.password)
            
            # Create AdminUser model
            admin_user = AdminUser(
                username=username,
                email=email,
                role=role,
                password_hash=password_hash,
                is_active=True,
                created_at=datetime.utcnow()
            )
            
            # Convert to dictionary for MongoDB
            user_dict = admin_user.model_dump()
            
            if force_update:
                # Update existing user
                result = await self.collection.update_one(
                    {"$or": [{"username": username}, {"email": email}]},
                    {"$set": user_dict},
                    upsert=True
                )
                
                if result.matched_count > 0:
                    logger.info(f"✅ Updated existing user: {username} ({email}) - Role: {role.value}")
                else:
                    logger.info(f"✅ Created new user: {username} ({email}) - Role: {role.value}")
            else:
                # Insert new user
                result = await self.collection.insert_one(user_dict)
                logger.info(f"✅ Created user: {username} ({email}) - Role: {role.value} - ID: {result.inserted_id}")
            
            return True
            
        except ValidationError as e:
            logger.error(f"❌ Validation error for user {username}: {e}")
            return False
        except Exception as e:
            logger.error(f"❌ Failed to create user {username}: {e}")
            return False
    
    async def inject_super_admins(self, force_update: bool = False) -> bool:
        """Inject the super admin users."""
        try:
            logger.info("🚀 Starting super admin user injection...")
            
            success_count = 0
            total_count = 2
            
            # Super Admin 1: Michael Westbrooks
            if await self.create_admin_user(
                username="admin_west",
                email="michael.westbrooks@redroostertec.com",
                role=AdminRole.SUPER_ADMIN,
                force_update=force_update
            ):
                success_count += 1
            
            # Super Admin 2: Ron Van Pelt
            if await self.create_admin_user(
                username="admin_vanpelt",
                email="ron.vanpelt@redroostertec.com",
                role=AdminRole.SUPER_ADMIN,
                force_update=force_update
            ):
                success_count += 1
            
            logger.info(f"📊 Injection Summary:")
            logger.info(f"   Total users: {total_count}")
            logger.info(f"   Successful: {success_count}")
            logger.info(f"   Failed: {total_count - success_count}")
            
            if success_count == total_count:
                logger.info("✅ All super admin users injected successfully!")
                return True
            elif success_count > 0:
                logger.warning(f"⚠️  Partially successful: {success_count}/{total_count} users injected")
                return True
            else:
                logger.error("❌ Failed to inject any users")
                return False
                
        except Exception as e:
            logger.error(f"❌ Failed during super admin injection: {e}")
            return False
    
    async def verify_injection(self) -> bool:
        """Verify that the users were injected correctly."""
        try:
            logger.info("🔍 Verifying injected users...")
            
            expected_users = [
                ("admin_west", "michael.westbrooks@redroostertec.com"),
                ("admin_vanpelt", "ron.vanpelt@redroostertec.com")
            ]
            
            all_verified = True
            
            for username, email in expected_users:
                user = await self.collection.find_one({"username": username})
                
                if user:
                    # Verify password hash using auth service
                    stored_hash = user.get("password_hash", "")
                    if self.auth_service.verify_password(self.password, stored_hash):
                        logger.info(f"✅ {username}: User exists with correct password and role {user.get('role')}")
                    else:
                        logger.error(f"❌ {username}: Password verification failed")
                        all_verified = False
                else:
                    logger.error(f"❌ {username}: User not found in database")
                    all_verified = False
            
            if all_verified:
                logger.info("✅ All users verified successfully!")
            else:
                logger.error("❌ User verification failed")
            
            return all_verified
            
        except Exception as e:
            logger.error(f"❌ Failed during verification: {e}")
            return False
    
    async def list_admin_users(self) -> bool:
        """List all admin users in the database."""
        try:
            logger.info("📋 Listing all admin users...")
            
            users = await self.collection.find({}).to_list(length=None)
            
            if not users:
                logger.info("   No admin users found in database")
                return True
            
            logger.info(f"   Found {len(users)} admin user(s):")
            
            for user in users:
                username = user.get("username", "Unknown")
                email = user.get("email", "Unknown")
                role = user.get("role", "Unknown")
                is_active = user.get("is_active", False)
                created_at = user.get("created_at", "Unknown")
                last_login = user.get("last_login", "Never")
                
                status = "🟢 Active" if is_active else "🔴 Inactive"
                
                logger.info(f"   • {username} ({email})")
                logger.info(f"     Role: {role} | Status: {status}")
                logger.info(f"     Created: {created_at} | Last Login: {last_login}")
                logger.info("")
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to list admin users: {e}")
            return False
    
    async def clear_admin_users(self) -> bool:
        """Clear all admin users from the database."""
        try:
            logger.info("🗑️  Clearing all admin users from database...")
            
            # Count users before deletion
            user_count = await self.collection.count_documents({})
            
            if user_count == 0:
                logger.info("   No admin users found to clear")
                return True
            
            # Delete all admin users
            result = await self.collection.delete_many({})
            
            logger.info(f"✅ Cleared {result.deleted_count} admin user(s) from database")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to clear admin users: {e}")
            return False

async def main():
    """Main function to handle command line arguments and execute injection."""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Inject super admin users into SMS AI Service database",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/inject_admin_users.py                    # Inject users (skip if exists)
  python scripts/inject_admin_users.py --force            # Force update existing users
  python scripts/inject_admin_users.py --verify          # Only verify existing users
  python scripts/inject_admin_users.py --list            # List all admin users
  python scripts/inject_admin_users.py --clear           # Clear all admin users
  python scripts/inject_admin_users.py --inject --verify # Inject and verify
  python scripts/inject_admin_users.py --clear --inject  # Clear then inject

Super Admin Users:
  • admin_west (michael.westbrooks@redroostertec.com) - SUPER_ADMIN
  • admin_vanpelt (ron.vanpelt@redroostertec.com) - SUPER_ADMIN
  
Password: RedBoyz2! (or set ADMIN_PASSWORD environment variable)
        """
    )
    
    parser.add_argument(
        "--inject", 
        action="store_true", 
        help="Inject super admin users (default action)"
    )
    parser.add_argument(
        "--force", 
        action="store_true", 
        help="Force update existing users"
    )
    parser.add_argument(
        "--verify", 
        action="store_true", 
        help="Verify injected users"
    )
    parser.add_argument(
        "--list", 
        action="store_true", 
        help="List all admin users"
    )
    parser.add_argument(
        "--clear", 
        action="store_true", 
        help="Clear all admin users from database"
    )
    parser.add_argument(
        "--no-inject", 
        action="store_true", 
        help="Skip injection (only run other actions)"
    )
    
    args = parser.parse_args()
    
    # Handle conflicting arguments
    if args.no_inject:
        args.inject = False
    
    # Default to inject if no other action specified
    if not (args.verify or args.list or args.clear):
        args.inject = True
    
    logger.info("📱 SMS AI Service - Admin User Injection Script")
    logger.info("=" * 50)
    logger.info(f"🔧 MongoDB URL: {settings.database.mongodb_url}")
    logger.info(f"🔑 Password: RedBoyz2!")
    logger.info("")
    
    injector = AdminUserInjector()
    
    try:
        # Connect to database
        await injector.connect_database()
        
        success = True
        
        # List users if requested
        if args.list:
            logger.info("📋 LISTING ADMIN USERS")
            logger.info("-" * 30)
            success &= await injector.list_admin_users()
        
        # Clear users if requested
        if args.clear:
            logger.info("🗑️  CLEARING ADMIN USERS")
            logger.info("-" * 30)
            success &= await injector.clear_admin_users()
        
        # Inject users if requested
        if args.inject:
            logger.info("💉 INJECTING SUPER ADMIN USERS")
            logger.info("-" * 35)
            success &= await injector.inject_super_admins(force_update=args.force)
        
        # Verify users if requested
        if args.verify:
            logger.info("🔍 VERIFYING INJECTED USERS")
            logger.info("-" * 30)
            success &= await injector.verify_injection()
        
        if success:
            logger.info("")
            logger.info("🎉 Script completed successfully!")
            logger.info("")
            logger.info("📌 Login Details:")
            logger.info("   Username: admin_west")
            logger.info("   Email: michael.westbrooks@redroostertec.com")
            logger.info("   Password: RedBoyz2!")
            logger.info("   Role: SUPER_ADMIN")
            logger.info("")
            logger.info("   Username: admin_vanpelt")
            logger.info("   Email: ron.vanpelt@redroostertec.com")
            logger.info("   Password: RedBoyz2!")
            logger.info("   Role: SUPER_ADMIN")
            logger.info("")
            logger.info("🌐 Access admin panel at: http://localhost:1738/admin")
            
        else:
            logger.error("❌ Script completed with errors!")
            sys.exit(1)
            
    except KeyboardInterrupt:
        logger.info("\n⚠️  Script interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"❌ Unexpected error: {e}")
        sys.exit(1)
    finally:
        await injector.disconnect_database()

if __name__ == "__main__":
    asyncio.run(main())