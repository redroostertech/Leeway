import asyncio
from app.services.cost_tracker import CostTracker, CostType

async def main():
    cost_tracker = CostTracker()
    await cost_tracker.track_cost(
        user_id='test_user',
        cost_type=CostType.AI_QUERY,
        amount=0.123,
        metadata={'provider': 'gpt-4o-mini', 'tokens': 100, 'query_type': 'test'}
    )
    print('Cost event logged!')

if __name__ == '__main__':
    asyncio.run(main()) 