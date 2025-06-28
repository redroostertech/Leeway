import asyncio
from app.services.cost_tracker import CostTracker, CostType

async def main():
    user_id = 'limit_test_user'
    cost_tracker = CostTracker()
    # Set a very low daily and monthly limit
    await cost_tracker.set_user_limit(user_id, daily_limit=0.20, monthly_limit=0.50, is_active=True)
    print('User limit set.')

    # Simulate cost events
    for i in range(5):
        can_afford = await cost_tracker.can_user_afford_query(user_id, 0.10)
        print(f'Event {i+1}: Can afford? {can_afford}')
        if can_afford:
            await cost_tracker.track_cost(user_id, CostType.AI_QUERY, 0.10, {'provider': 'gpt-4o-mini', 'tokens': 100, 'query_type': 'test'})
            print(f'  -> Cost event {i+1} logged.')
        else:
            print(f'  -> BLOCKED: User exceeded limit!')
            break

if __name__ == '__main__':
    asyncio.run(main()) 