"""内容碎片与图片资产引用仓储。"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.content_block import ContentBlock, ContentBlockAsset


class ContentBlockRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, block_id: UUID, *, for_update: bool = False) -> ContentBlock | None:
        stmt = select(ContentBlock).where(ContentBlock.id == block_id)
        if for_update:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return (await self.session.scalars(stmt)).one_or_none()

    async def get_by_code(self, code: str) -> ContentBlock | None:
        stmt = select(ContentBlock).where(ContentBlock.code == code)
        return (await self.session.scalars(stmt)).one_or_none()

    async def get_by_codes(self, codes: list[str]) -> list[ContentBlock]:
        if not codes:
            return []
        stmt = select(ContentBlock).where(ContentBlock.code.in_(codes))
        return list(await self.session.scalars(stmt))

    async def get_many_for_update(self, block_ids: list[UUID]) -> list[ContentBlock]:
        if not block_ids:
            return []
        stmt = (
            select(ContentBlock)
            .where(ContentBlock.id.in_(block_ids))
            .order_by(ContentBlock.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return list(await self.session.scalars(stmt))

    async def list_admin(
        self,
        *,
        page: int,
        page_size: int,
        search: str | None,
        delivery_status: str | None,
        now: datetime,
    ) -> tuple[list[ContentBlock], int]:
        conditions = []
        if search:
            pattern = f"%{search.strip()}%"
            conditions.append(
                or_(
                    ContentBlock.code.ilike(pattern),
                    ContentBlock.name.ilike(pattern),
                    ContentBlock.description.ilike(pattern),
                    ContentBlock.remark.ilike(pattern),
                )
            )
        if delivery_status == "disabled":
            conditions.append(ContentBlock.is_active.is_(False))
        elif delivery_status == "scheduled":
            conditions.append(
                and_(
                    ContentBlock.is_active.is_(True),
                    ContentBlock.starts_at.is_not(None),
                    ContentBlock.starts_at > now,
                )
            )
        elif delivery_status == "expired":
            conditions.append(
                and_(
                    ContentBlock.is_active.is_(True),
                    or_(ContentBlock.starts_at.is_(None), ContentBlock.starts_at <= now),
                    ContentBlock.ends_at.is_not(None),
                    ContentBlock.ends_at <= now,
                )
            )
        elif delivery_status == "live":
            conditions.append(
                and_(
                    ContentBlock.is_active.is_(True),
                    or_(ContentBlock.starts_at.is_(None), ContentBlock.starts_at <= now),
                    or_(ContentBlock.ends_at.is_(None), ContentBlock.ends_at > now),
                )
            )

        count_stmt = select(func.count(ContentBlock.id))
        items_stmt = select(ContentBlock)
        if conditions:
            where_clause = and_(*conditions)
            count_stmt = count_stmt.where(where_clause)
            items_stmt = items_stmt.where(where_clause)

        total = int((await self.session.scalar(count_stmt)) or 0)
        offset = (page - 1) * page_size
        items_stmt = items_stmt.order_by(ContentBlock.id.desc()).offset(offset).limit(page_size)
        rows = list(await self.session.scalars(items_stmt))
        return rows, total

    async def add(self, block: ContentBlock) -> None:
        self.session.add(block)
        await self.session.flush()

    async def delete(self, block: ContentBlock) -> None:
        await self.session.delete(block)
        await self.session.flush()

    async def replace_block_assets(self, block_id: UUID, asset_ids: list[UUID]) -> None:
        """原子替换内容碎片的图片资产引用集合。"""
        await self.session.execute(delete(ContentBlockAsset).where(ContentBlockAsset.block_id == block_id))
        await self.session.flush()
        for asset_id in asset_ids:
            self.session.add(ContentBlockAsset(block_id=block_id, asset_id=asset_id))
        if asset_ids:
            await self.session.flush()

    async def asset_counts_by_block_ids(self, block_ids: list[UUID]) -> dict[UUID, int]:
        if not block_ids:
            return {}
        stmt = (
            select(ContentBlockAsset.block_id, func.count(ContentBlockAsset.asset_id))
            .where(ContentBlockAsset.block_id.in_(block_ids))
            .group_by(ContentBlockAsset.block_id)
        )
        rows = (await self.session.execute(stmt)).all()
        return {row[0]: int(row[1]) for row in rows}


__all__ = ["ContentBlockRepository"]
