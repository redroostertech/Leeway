# Test Plan: User-Specific Cost/Usage Limit Enforcement

## Overview
This test plan verifies that user-specific daily and monthly cost/usage limits are enforced correctly using Redis for real-time tracking and MongoDB for persistence.

---

## 1. Setup

- Ensure MongoDB and Redis are running and accessible.
- The following collections should exist in MongoDB:
  - `cost_events`
  - `user_cost_limits`
- The `CostTracker` service should be configured with correct MongoDB and Redis URLs.

---

## 2. Test Cases

### **Test Case 1: Enforce Daily Limit**

**Steps:**
1. Set a low daily and monthly limit for a test user (e.g., daily: $0.20, monthly: $0.50).
2. Simulate cost events (e.g., $0.10 per event) for the user.
3. After two events, the user should be blocked from further spending that day.

**Expected Result:**
- The first two events are allowed and logged.
- The third event is blocked, and a warning is logged.

---

### **Test Case 2: Enforce Monthly Limit**

**Steps:**
1. Set a low monthly limit for a test user (e.g., $0.25).
2. Simulate cost events across multiple days (e.g., $0.10 per event).
3. After three events, the user should be blocked for the rest of the month.

**Expected Result:**
- The first two events are allowed.
- The third event is blocked, and a warning is logged.

---

### **Test Case 3: Redis Caching**

**Steps:**
1. Set a user limit in MongoDB.
2. Trigger a cost event for the user.
3. Check that the limit and usage are cached in Redis.

**Expected Result:**
- Redis contains keys for `user_limit:{user_id}` and `user_usage:{user_id}:{YYYYMMDD}`.

---

### **Test Case 4: Default Limit Fallback**

**Steps:**
1. Use a user with no explicit limit set in MongoDB.
2. Trigger a cost event.

**Expected Result:**
- The system creates a default limit for the user and enforces it.

---

## 3. How to Run

- Use the provided `test_user_limit_enforcement.py` script to simulate cost events and verify enforcement.
- Check MongoDB for `cost_events` and `user_cost_limits` documents.
- Check Redis for user limit and usage keys.
- Review logs for enforcement warnings.

---

## 4. Notes

- Limits and usage are cached in Redis for performance.
- All cost events are persisted in MongoDB for compliance and reporting.
- Enforcement logic is in `CostTracker.can_user_afford_query()`.

--- 