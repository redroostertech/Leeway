"""
WebSocket API endpoints for real-time communication.
Handles WebSocket connections for admin dashboard and webhook testing.
"""

import json
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, HTTPException
from typing import Optional

from ..core.logging import logger
from ..services.websocket_manager import websocket_manager
from ..services.auth_service import AdminUser
from .dependencies import get_current_admin_user_websocket


router = APIRouter()


@router.websocket("/ws/webhook_tester")
async def websocket_webhook_tester(websocket: WebSocket):
    """WebSocket endpoint for webhook tester real-time updates."""
    await websocket_manager.connect(websocket, session_type="webhook_tester")
    
    try:
        while True:
            # Receive message from client
            data = await websocket.receive_text()
            
            try:
                message_data = json.loads(data)
                await websocket_manager.handle_message(websocket, message_data)
                
            except json.JSONDecodeError:
                logger.error(f"Invalid JSON received from WebSocket: {data}")
                await websocket_manager.send_personal_message(websocket, {
                    "type": "error",
                    "message": "Invalid JSON format"
                })
            except Exception as e:
                logger.error(f"Error processing WebSocket message: {e}")
                await websocket_manager.send_personal_message(websocket, {
                    "type": "error",
                    "message": f"Error processing message: {str(e)}"
                })
                
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected from webhook_tester")
    except Exception as e:
        logger.error(f"WebSocket error in webhook_tester: {e}")
    finally:
        websocket_manager.disconnect(websocket)


@router.websocket("/ws/admin_dashboard")
async def websocket_admin_dashboard(websocket: WebSocket):
    """WebSocket endpoint for admin dashboard real-time updates."""
    await websocket_manager.connect(websocket, session_type="admin_dashboard")
    
    try:
        while True:
            # Receive message from client
            data = await websocket.receive_text()
            
            try:
                message_data = json.loads(data)
                await websocket_manager.handle_message(websocket, message_data)
                
            except json.JSONDecodeError:
                logger.error(f"Invalid JSON received from admin dashboard WebSocket: {data}")
                await websocket_manager.send_personal_message(websocket, {
                    "type": "error",
                    "message": "Invalid JSON format"
                })
            except Exception as e:
                logger.error(f"Error processing admin dashboard WebSocket message: {e}")
                await websocket_manager.send_personal_message(websocket, {
                    "type": "error",
                    "message": f"Error processing message: {str(e)}"
                })
                
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected from admin_dashboard")
    except Exception as e:
        logger.error(f"WebSocket error in admin_dashboard: {e}")
    finally:
        websocket_manager.disconnect(websocket)


@router.websocket("/ws/{session_id}")
async def websocket_session(websocket: WebSocket, session_id: str):
    """Generic WebSocket endpoint for session-based connections."""
    await websocket_manager.connect(websocket, session_type="general", user_id=session_id)
    
    try:
        while True:
            # Receive message from client
            data = await websocket.receive_text()
            
            try:
                message_data = json.loads(data)
                
                # Add session_id to message data
                message_data["session_id"] = session_id
                
                await websocket_manager.handle_message(websocket, message_data)
                
            except json.JSONDecodeError:
                logger.error(f"Invalid JSON received from session {session_id}: {data}")
                await websocket_manager.send_personal_message(websocket, {
                    "type": "error",
                    "message": "Invalid JSON format"
                })
            except Exception as e:
                logger.error(f"Error processing session {session_id} WebSocket message: {e}")
                await websocket_manager.send_personal_message(websocket, {
                    "type": "error",
                    "message": f"Error processing message: {str(e)}"
                })
                
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected from session {session_id}")
    except Exception as e:
        logger.error(f"WebSocket error in session {session_id}: {e}")
    finally:
        websocket_manager.disconnect(websocket)


# HTTP endpoint to get WebSocket connection info (for debugging)
@router.get("/ws/info")
async def websocket_info():
    """Get information about active WebSocket connections."""
    try:
        return websocket_manager.get_connection_info()
    except Exception as e:
        logger.error(f"Error getting WebSocket info: {e}")
        raise HTTPException(status_code=500, detail="Failed to get WebSocket info")


# HTTP endpoint to broadcast a message to all connections (for testing)
@router.post("/ws/broadcast")
async def broadcast_message(
    message: dict,
    session_type: Optional[str] = None
):
    """Broadcast a message to WebSocket connections (for testing)."""
    try:
        if session_type:
            await websocket_manager.broadcast_to_session(session_type, message)
        else:
            await websocket_manager.broadcast_to_all(message)
        
        return {"status": "Message broadcasted successfully"}
        
    except Exception as e:
        logger.error(f"Error broadcasting message: {e}")
        raise HTTPException(status_code=500, detail="Failed to broadcast message")