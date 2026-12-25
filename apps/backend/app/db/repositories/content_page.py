"""独立单页与协议内容（content_pages）数据仓储。"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.content_page import ContentPage


class ContentPageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def add(self, page: ContentPage) -> None:
        self.session.add(page)

    async def delete(self, page: ContentPage) -> None:
        await self.session.delete(page)

    async def get(self, page_id: UUID, *, for_update: bool = False) -> ContentPage | None:
        statement = select(ContentPage).where(ContentPage.id == page_id)
        if for_update:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def get_many(self, page_ids: list[UUID], *, for_update: bool = False) -> list[ContentPage]:
        if not page_ids:
            return []
        statement = select(ContentPage).where(ContentPage.id.in_(page_ids)).order_by(ContentPage.id)
        if for_update:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        return list((await self.session.scalars(statement)).all())

    async def get_by_slug(self, slug: str, *, for_update: bool = False) -> ContentPage | None:
        statement = select(ContentPage).where(ContentPage.slug == slug)
        if for_update:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def list_public(self, *, category_code: str | None = None) -> list[ContentPage]:
        statement = select(ContentPage).where(ContentPage.is_active.is_(True))
        if category_code is not None:
            statement = statement.where(ContentPage.category_code == category_code)
        statement = statement.order_by(ContentPage.sort_order.asc().nulls_last(), ContentPage.id.desc())
        return list((await self.session.scalars(statement)).all())

    async def list_admin(
        self,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        category_code: str | None = None,
        is_active: bool | None = None,
    ) -> tuple[list[ContentPage], int]:
        filters = []
        if search:
            pattern = f"%{search}%"
            filters.append(
                or_(
                    ContentPage.slug.ilike(pattern),
                    ContentPage.title.ilike(pattern),
                    ContentPage.remark.ilike(pattern),
                )
            )
        if category_code is not None:
            filters.append(ContentPage.category_code == category_code)
        if is_active is not None:
            filters.append(ContentPage.is_active.is_(is_active))
        total = int((await self.session.scalar(select(func.count()).select_from(ContentPage).where(*filters))) or 0)
        statement = (
            select(ContentPage)
            .where(*filters)
            .order_by(ContentPage.sort_order.asc().nulls_last(), ContentPage.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list((await self.session.scalars(statement)).all()), total


__all__ = ["ContentPageRepository"]
