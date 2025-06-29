"""
WebSocket Manager for real-time communication.
Handles WebSocket connections and message broadcasting.
"""

import json
import asyncio
from typing import Dict, List, Set, Optional
from fastapi import WebSocket, WebSocketDisconnect
from datetime import datetime, timezone

from ..core.logging import logger


class WebSocketManager:
    """Manages WebSocket connections and message broadcasting."""
    
    def __init__(self):
        # Store active connections by session type
        self.active_connections: Dict[str, Set[WebSocket]] = {
            "webhook_tester": set(),
            "admin_dashboard": set(),
            "general": set()
        }
        
        # Store connection metadata
        self.connection_metadata: Dict[WebSocket, Dict] = {}
    
    async def connect(self, websocket: WebSocket, session_type: str = "general", user_id: str = None):
        """Accept a WebSocket connection and add it to the appropriate session."""
        try:
            await websocket.accept()
            
            # Add to appropriate session
            if session_type not in self.active_connections:
                self.active_connections[session_type] = set()
            
            self.active_connections[session_type].add(websocket)
            
            # Store metadata
            self.connection_metadata[websocket] = {
                "session_type": session_type,
                "user_id": user_id,
                "connected_at": datetime.now(timezone.utc),
                "last_activity": datetime.now(timezone.utc)
            }
            
            logger.info(f"WebSocket connected: session_type={session_type}, user_id={user_id}")
            
            # Send connection confirmation
            await self.send_personal_message(websocket, {
                "type": "connection_confirmed",
                "session_type": session_type,
                "timestamp": datetime.now(timezone.utc).isoformat()
            })
            
        except Exception as e:
            logger.error(f"Error connecting WebSocket: {e}")
            raise
    
    def disconnect(self, websocket: WebSocket):
        """Remove a WebSocket connection."""
        try:
            # Find and remove from all sessions
            for session_type, connections in self.active_connections.items():
                if websocket in connections:
                    connections.remove(websocket)
                    logger.info(f"WebSocket disconnected from {session_type}")
                    break
            
            # Remove metadata
            if websocket in self.connection_metadata:
                metadata = self.connection_metadata.pop(websocket)
                logger.info(f"Removed connection metadata for user_id={metadata.get('user_id')}")
                
        except Exception as e:
            logger.error(f"Error disconnecting WebSocket: {e}")
    
    async def send_personal_message(self, websocket: WebSocket, message: dict):
        """Send a message to a specific WebSocket connection."""
        try:
            # Update last activity
            if websocket in self.connection_metadata:
                self.connection_metadata[websocket]["last_activity"] = datetime.now(timezone.utc)
            
            await websocket.send_text(json.dumps(message, default=str))
            
        except WebSocketDisconnect:
            logger.info("WebSocket disconnected during send_personal_message")
            self.disconnect(websocket)
        except Exception as e:
            logger.error(f"Error sending personal message: {e}")
            self.disconnect(websocket)
    
    async def broadcast_to_session(self, session_type: str, message: dict):
        """Broadcast a message to all connections in a specific session type."""
        if session_type not in self.active_connections:
            logger.warning(f"Session type '{session_type}' not found")
            return
        
        connections = self.active_connections[session_type].copy()
        message_json = json.dumps(message, default=str)
        
        logger.info(f"📡 [WEBSOCKET] Broadcasting to {session_type}: {len(connections)} connections")
        
        # Send to all connections, removing failed ones
        failed_connections = set()
        
        for connection in connections:
            try:
                await connection.send_text(message_json)
                
                # Update last activity
                if connection in self.connection_metadata:
                    self.connection_metadata[connection]["last_activity"] = datetime.now(timezone.utc)
                    
            except WebSocketDisconnect:
                logger.info(f"WebSocket disconnected during broadcast to {session_type}")
                failed_connections.add(connection)
            except Exception as e:
                logger.error(f"Error broadcasting to {session_type}: {e}")
                failed_connections.add(connection)
        
        # Clean up failed connections
        for connection in failed_connections:
            self.disconnect(connection)
        
        logger.info(f"📡 [WEBSOCKET] Broadcast completed to {session_type}: {len(connections) - len(failed_connections)} successful, {len(failed_connections)} failed")
    
    async def broadcast_to_all(self, message: dict):
        """Broadcast a message to all active connections."""
        for session_type in self.active_connections.keys():
            await self.broadcast_to_session(session_type, message)
    
    def get_active_connections_count(self, session_type: str = None) -> int:
        """Get the number of active connections."""
        if session_type:
            return len(self.active_connections.get(session_type, set()))
        else:
            return sum(len(connections) for connections in self.active_connections.values())
    
    def get_connection_info(self) -> Dict:
        """Get information about all active connections."""
        info = {
            "total_connections": self.get_active_connections_count(),
            "sessions": {}
        }
        
        for session_type, connections in self.active_connections.items():
            info["sessions"][session_type] = {
                "count": len(connections),
                "connections": []
            }
            
            for connection in connections:
                metadata = self.connection_metadata.get(connection, {})
                info["sessions"][session_type]["connections"].append({
                    "user_id": metadata.get("user_id"),
                    "connected_at": metadata.get("connected_at"),
                    "last_activity": metadata.get("last_activity")
                })
        
        return info
    
    async def handle_message(self, websocket: WebSocket, message_data: dict):
        """Handle incoming WebSocket messages."""
        try:
            message_type = message_data.get("type")
            
            if message_type == "subscribe":
                # Handle subscription to specific channels
                channel = message_data.get("channel", "general")
                logger.info(f"WebSocket subscribed to channel: {channel}")
                
                # Send confirmation
                await self.send_personal_message(websocket, {
                    "type": "subscription_confirmed",
                    "channel": channel,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                })
            
            elif message_type == "request_paginated_messages":
                # Handle request for paginated messages
                await self._handle_paginated_message_request(websocket, message_data)
            
            elif message_type == "ping":
                # Handle ping for keep-alive
                await self.send_personal_message(websocket, {
                    "type": "pong",
                    "timestamp": datetime.now(timezone.utc).isoformat()
                })
            
            else:
                logger.warning(f"Unknown WebSocket message type: {message_type}")
                
        except Exception as e:
            logger.error(f"Error handling WebSocket message: {e}")
    
    async def _handle_paginated_message_request(self, websocket: WebSocket, message_data: dict):
        """Handle paginated message requests via WebSocket."""
        try:
            from ..services.sms_gateway import sms_gateway
            from datetime import timedelta
            import math
            
            # Extract pagination parameters
            page = message_data.get("page", 1)
            limit = message_data.get("limit", 20)
            filters = message_data.get("filters", {})
            
            # Get test provider
            test_provider = sms_gateway.get_test_provider()
            if not test_provider:
                await self.send_personal_message(websocket, {
                    "type": "error",
                    "message": "Test provider not available"
                })
                return
            
            messages = test_provider.get_test_messages()
            
            # Apply date filtering
            date_filter = filters.get("date_filter", "today")
            if date_filter == "today":
                today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
                today_end = today_start + timedelta(days=1)
                messages = [
                    msg for msg in messages 
                    if today_start <= msg.get("timestamp", datetime.now(timezone.utc)) < today_end
                ]
            elif date_filter == "yesterday":
                yesterday_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
                yesterday_end = yesterday_start + timedelta(days=1)
                messages = [
                    msg for msg in messages 
                    if yesterday_start <= msg.get("timestamp", datetime.now(timezone.utc)) < yesterday_end
                ]
            elif date_filter == "week":
                week_start = datetime.now(timezone.utc) - timedelta(days=7)
                messages = [
                    msg for msg in messages 
                    if msg.get("timestamp", datetime.now(timezone.utc)) >= week_start
                ]
            
            # Apply other filters
            if filters.get("phone_number"):
                phone_number = filters["phone_number"]
                if not phone_number.startswith('+'):
                    phone_number = '+' + phone_number
                messages = [msg for msg in messages if msg.get("phone_number") == phone_number]
            
            if filters.get("provider"):
                messages = [msg for msg in messages if msg.get("provider") == filters["provider"]]
            
            if filters.get("status"):
                messages = [msg for msg in messages if msg.get("status") == filters["status"]]
            
            if filters.get("search"):
                search_lower = filters["search"].lower()
                messages = [
                    msg for msg in messages 
                    if search_lower in msg.get("message", "").lower() or 
                       search_lower in msg.get("phone_number", "").lower()
                ]
            
            # Calculate pagination
            total_count = len(messages)
            total_pages = math.ceil(total_count / limit) if total_count > 0 else 1
            
            # Calculate today's messages (unfiltered)
            today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
            today_end = today_start + timedelta(days=1)
            all_messages = test_provider.get_test_messages()
            messages_today = len([
                msg for msg in all_messages 
                if today_start <= msg.get("timestamp", datetime.now(timezone.utc)) < today_end
            ])
            
            # Apply pagination
            start_idx = (page - 1) * limit
            end_idx = start_idx + limit
            paginated_messages = messages[start_idx:end_idx]
            
            # Send response
            await self.send_personal_message(websocket, {
                "type": "paginated_messages",
                "messages": paginated_messages,
                "total_count": total_count,
                "messages_today": messages_today,
                "page": page,
                "total_pages": total_pages,
                "limit": limit,
                "timestamp": datetime.now(timezone.utc).isoformat()
            })
            
        except Exception as e:
            logger.error(f"Error handling paginated message request: {e}")
            await self.send_personal_message(websocket, {
                "type": "error",
                "message": f"Failed to get messages: {str(e)}"
            })
    
    async def notify_new_message(self, message_data: dict):
        """Notify all webhook tester connections of a new message."""
        logger.info(f"🔔 [WEBSOCKET] Broadcasting new message to webhook_tester: {message_data.get('phone_number', 'unknown')}")
        
        try:
            await self.broadcast_to_session("webhook_tester", {
                "type": "new_message",
                "message": message_data,
                "timestamp": datetime.now(timezone.utc).isoformat()
            })
            logger.info(f"✅ [WEBSOCKET] Successfully broadcasted new message to {len(self.active_connections.get('webhook_tester', set()))} webhook_tester connections")
        except Exception as e:
            logger.error(f"❌ [WEBSOCKET] Failed to broadcast new message: {e}")
            raise
    
    async def notify_message_update(self, message_data: dict):
        """Notify all webhook tester connections of a message update."""
        await self.broadcast_to_session("webhook_tester", {
            "type": "message_update",
            "message": message_data,
            "timestamp": datetime.now(timezone.utc).isoformat()
        })
    
    async def notify_stats_update(self, stats_data: dict):
        """Notify all connections of stats updates."""
        await self.broadcast_to_all({
            "type": "stats_update",
            "stats": stats_data,
            "timestamp": datetime.now(timezone.utc).isoformat()
        })


# Global WebSocket manager instance
websocket_manager = WebSocketManager()