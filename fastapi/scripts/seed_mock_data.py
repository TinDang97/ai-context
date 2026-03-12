"""Create tables and seed mock data for UAT testing."""

import asyncio
import json

from db.engine import async_engine
from db.models import Base, CustomerProfile
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker


async def main() -> None:
    # Create all tables
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("Tables created.")

    # Seed mock customer profile for Chatwoot contact_id=1 (Jane Smith)
    session_factory = sessionmaker(async_engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        # Check if already seeded
        from sqlalchemy import select

        result = await session.execute(
            select(CustomerProfile).where(CustomerProfile.chatwoot_contact_id == 1)
        )
        existing = result.scalar_one_or_none()
        if existing:
            print(f"Profile already exists for contact_id=1 (id={existing.id}). Skipping.")
        else:
            profile = CustomerProfile(
                chatwoot_contact_id=1,
                name="Jane Smith",
                email="jane@example.com",
                phone="+1234567890",
                sentiment="frustrated",
                intent="resolve billing dispute — double charge on subscription",
                issue_category="billing",
                key_facts=[
                    "Premium tier customer since 2023",
                    "Charged twice for March subscription",
                    "Order #12345 delivery delayed 2 weeks",
                    "3-year customer history",
                    "Previously had positive support experiences",
                ],
                channel_history=[
                    {"channel": "web", "conversation_id": 1, "timestamp": "2026-03-12T10:00:00Z"},
                    {"channel": "email", "conversation_id": 0, "timestamp": "2026-02-15T14:30:00Z"},
                    {"channel": "web", "conversation_id": 0, "timestamp": "2026-01-20T09:15:00Z"},
                ],
                conversation_count=3,
            )
            session.add(profile)
            await session.commit()
            print(f"Seeded profile for Jane Smith (contact_id=1, id={profile.id}).")

    await async_engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
