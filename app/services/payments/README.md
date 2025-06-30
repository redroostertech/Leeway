# Payment Services Architecture

This directory (`app/services/payments/`) contains all payment-related logic for the Leeway AI platform, including integrations, handlers, and utilities for Africa's Talking, M-Pesa, and future payment providers.

## Directory Structure

- `africastalking_payment.py` — Africa's Talking and M-Pesa payment integration logic
- `payment_request_handler.py` — Handles payment requests, user confirmations, and payment status
- `cost_tracker.py` — Tracks user credits, payments, and cost events
- `...` — Add new payment provider modules here (e.g., `stripe_payment.py`, `paypal_payment.py`)

## Adding a New Payment Provider

1. **Create a new service module**
   - Example: `stripe_payment.py`
   - Implement a class (e.g., `StripePaymentService`) with methods for initiating payments, handling webhooks, and validating transactions.
   - Follow the interface and patterns used in `africastalking_payment.py` for consistency.

2. **Integrate with the Payment Request Handler**
   - Update `payment_request_handler.py` to support the new provider.
   - Add logic to route payment requests to the correct provider based on user region, payment method, or configuration.

3. **Credit Addition**
   - Use the `add_credits_to_user` method from `cost_tracker.py` to add credits after successful payment confirmation.
   - Ensure all credit logic is centralized for consistency and reporting.

4. **Webhooks**
   - Implement webhook handlers for payment confirmations in your provider module.
   - Register new webhook endpoints in the API layer (see `app/api/webhooks.py`).
   - Parse and validate incoming webhook data, then call the appropriate handler in your service.

5. **Testing**
   - Add or update test scripts (e.g., `test_payment_flow.py`) to cover the new provider.
   - Use the `test` SMS provider for all test flows to avoid real SMS charges.

## Code References

- **Africa's Talking/M-Pesa**: [`africastalking_payment.py`](./africastalking_payment.py)
- **Payment Request Handler**: [`payment_request_handler.py`](./payment_request_handler.py)
- **Credit System**: [`cost_tracker.py`](./cost_tracker.py)
- **Test Flows**: [`../../test_payment_flow.py`](../../test_payment_flow.py)

## Best Practices

- Keep all payment provider logic in this directory for maintainability.
- Use async/await for all network and database operations.
- Centralize credit addition and cost tracking in `cost_tracker.py`.
- Document all new provider modules and update this README with integration steps.
- Ensure all sensitive keys and secrets are loaded from environment variables.

## Example: Adding a New Provider

```
# stripe_payment.py
class StripePaymentService:
    async def initiate_payment(self, ...):
        ...
    async def handle_webhook(self, webhook_data):
        ...
```

Then update `payment_request_handler.py` to use `StripePaymentService` for relevant payment requests.

## Contact
For questions or contributions, contact the Leeway AI engineering team. 