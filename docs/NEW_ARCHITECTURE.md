# New Architecture: Message Classification & Queue-Based Processing

## Overview

The new architecture implements an intelligent message classification system with queue-based AI processing to provide a better user experience and handle message interruptions gracefully.

## Key Features

### 1. AI-Powered Message Classification
- **Intelligent Routing**: Uses AI to classify incoming messages into appropriate action categories
- **JSON Schema Response**: Returns structured classification results with confidence scores
- **Fallback Support**: Keyword-based classification when AI is unavailable

### 2. Non-Blocking Webhooks
- **Immediate Response**: Returns "Thinking..." message instantly
- **Background Processing**: AI processing happens asynchronously via RabbitMQ
- **No Timeouts**: Prevents Twilio webhook timeouts

### 3. Message Interruption Handling
- **Conversation Tracking**: Detects when users send multiple messages quickly
- **Request Cancellation**: Cancels previous AI processing when interruption detected
- **Context Preservation**: Maintains conversation context for better responses

### 4. Free System Feedback
- **No Cost Tracking**: System messages (Thinking..., errors, etc.) are free
- **User-Friendly**: Immediate feedback without charging users
- **Transparent**: Clear distinction between paid AI responses and free system messages

## Architecture Flow

```mermaid
graph TD
    A[SMS Received] --> B[Message Classification]
    B --> C{Classification Result}
    
    C -->|AI Query| D[Send 'Thinking...']
    C -->|Privacy/Consent| E[Handle Immediately]
    C -->|Spam/Error| F[Send Free Response]
    
    D --> G[Enqueue AI Request]
    G --> H[RabbitMQ Queue]
    H --> I[AI Processing]
    I --> J[Send Response]
    
    E --> K[Send Free Response]
    F --> L[Send Free Response]
    J --> M[Track Costs]
    
    N[Interruption Detected] --> O[Cancel Previous Request]
    O --> P[Send Interruption Notice]
    P --> G
```

## Message Classification Categories

### 1. `process_ai`
- **Description**: User is asking a question or requesting information
- **Action**: Queue for AI processing
- **Example**: "What is the price of maize in Nairobi?"

### 2. `interruption`
- **Description**: User is interrupting a previous conversation
- **Action**: Cancel previous request, queue new request with context
- **Example**: "Actually, what about tomorrow?" (sent after weather query)

### 3. `privacy_command`
- **Description**: User is managing privacy settings
- **Action**: Handle immediately, send free response
- **Example**: "HELP", "PRIVACY", "STATUS"

### 4. `consent_command`
- **Description**: User is managing consent preferences
- **Action**: Handle immediately, send free response
- **Example**: "ANALYTICS ON", "HEALTH OFF"

### 5. `spam`
- **Description**: Message appears to be spam or marketing
- **Action**: Send minimal free response
- **Example**: "BUY NOW! LIMITED TIME OFFER!"

### 6. `error`
- **Description**: Message is malformed or too short
- **Action**: Send error message (free)
- **Example**: "Hi" (too short)

### 7. `unsupported`
- **Description**: Message is in unsupported language/format
- **Action**: Send unsupported message (free)
- **Example**: Arabic text

## Cost Management

### Free Messages (No Cost Tracking)
- **Thinking...** responses
- **Interruption notifications**
- **Error messages**
- **Spam responses**
- **Privacy/consent responses**
- **System feedback**

### Paid Messages (Cost Tracking)
- **AI-generated responses**
- **Actual SMS costs** (only for AI responses)

## Interruption Handling

### Detection Logic
- **Time Window**: 5 minutes from last message
- **Phone Number**: Tracked per user
- **Context Preservation**: Maintains conversation history

### Interruption Flow
1. **Detect Interruption**: New message within 5 minutes
2. **Cancel Previous**: Stop ongoing AI processing
3. **Send Notice**: "Processing your new message..." (free)
4. **Combine Context**: Include previous message context
5. **Restart Processing**: Queue new request with enhanced context

## Queue Processing

### RabbitMQ Setup
- **Queue**: `ai.processing` (durable)
- **Exchange**: `sms.direct`
- **Routing**: `ai.process`

### Processing Steps
1. **Receive Request**: From queue
2. **Check Interruption**: Cancel if needed
3. **Cost Validation**: Check user limits
4. **AI Processing**: Route to appropriate provider
5. **Response Formatting**: Format for SMS
6. **Send Response**: Via SMS queue
7. **Track Costs**: Only for AI processing
8. **Cleanup**: Clear conversation context

## Database Schema Updates

### Message Classification Fields
```json
{
  "classification": {
    "success": true,
    "message": "AI processing required",
    "reasoning": "Message appears to be a legitimate query",
    "confidence": 0.85,
    "next_action": "process_ai",
    "summary": "Standard AI query",
    "is_interruption": false
  }
}
```

### Status History
```json
{
  "status_history": [
    {
      "status": "received",
      "timestamp": "2024-01-01T12:00:00Z",
      "metadata": {
        "provider": "twilio",
        "classification": {...}
      }
    }
  ]
}
```

## Configuration

### Environment Variables
```bash
# RabbitMQ
RABBITMQ_URL=amqp://admin:password123@localhost:5672/sms_ai_service

# Classification
CLASSIFICATION_CONFIDENCE_THRESHOLD=0.7
INTERRUPTION_TIME_WINDOW=300  # 5 minutes
```

### Service Dependencies
```python
# New services
from app.services.message_classifier import message_classifier
from app.services.queue_processor import queue_processor

# Required packages
aio-pika>=9.3.0  # Async RabbitMQ client
```

## Testing

### Test Scenarios
1. **Basic Classification**: Test all classification categories
2. **Interruption Detection**: Multiple messages within time window
3. **Free System Messages**: Verify no cost tracking
4. **Queue Processing**: End-to-end AI processing
5. **Interruption Processing**: Cancel and restart logic

### Run Tests
```bash
python -m tests.test_message_classification
```

## Benefits

### User Experience
- **Immediate Feedback**: "Thinking..." message
- **No Timeouts**: Non-blocking webhooks
- **Interruption Support**: Natural conversation flow
- **Free System Messages**: No charges for feedback

### System Performance
- **Scalability**: Queue-based processing
- **Reliability**: Durable message queues
- **Cost Control**: Only charge for AI responses
- **Context Awareness**: Better conversation handling

### Developer Experience
- **Structured Responses**: JSON schema classification
- **Clear Separation**: Free vs paid messages
- **Easy Testing**: Comprehensive test suite
- **Monitoring**: Detailed logging and analytics

## Migration Notes

### Breaking Changes
- **Webhook Response**: Now returns immediately
- **Cost Tracking**: Only AI responses are charged
- **Message Flow**: Classification step added

### Backward Compatibility
- **Existing APIs**: Maintained
- **Database**: Enhanced with new fields
- **SMS Gateway**: Unchanged

### Deployment Steps
1. **Update Dependencies**: Add `aio-pika`
2. **Deploy New Services**: Message classifier and queue processor
3. **Update Webhooks**: New processing flow
4. **Monitor**: Check queue processing and classification accuracy
5. **Optimize**: Tune classification confidence thresholds

## Future Enhancements

### Planned Features
- **Multi-language Classification**: Support for African languages
- **Advanced Interruption**: Smart conversation merging
- **Cost Optimization**: Dynamic provider selection
- **Analytics**: Classification accuracy tracking

### Performance Optimizations
- **Caching**: Classification result caching
- **Batch Processing**: Multiple message handling
- **Load Balancing**: Queue distribution
- **Auto-scaling**: Dynamic queue workers 