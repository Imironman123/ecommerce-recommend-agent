"""用户服务 - 用户画像读取与偏好更新"""
import logging
from typing import Dict
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from models import UserProfile

logger = logging.getLogger("ecom_agent.user_service")


class UserService:
    @staticmethod
    async def get_or_create_profile(db: AsyncSession, user_id) -> UserProfile:
        profile = (await db.execute(select(UserProfile).where(UserProfile.user_id == user_id))).scalar_one_or_none()
        if profile is None:
            profile = UserProfile(user_id=user_id)
            db.add(profile); await db.flush()
        return profile

    @staticmethod
    async def update_preferences(db: AsyncSession, user_id, interests: Dict = None,
                                 preferred_brands: list = None, price_range: Dict = None) -> UserProfile:
        profile = await UserService.get_or_create_profile(db, user_id)
        if interests is not None: profile.interests = interests
        if preferred_brands is not None: profile.preferred_brands = preferred_brands
        if price_range is not None: profile.price_range = price_range
        await db.flush()
        return profile
