"""广告分类与广告内容数据仓储（只负责持久化查询与写入准备，不提交事务）。"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.advertising import Ad, AdCategory
from app.db.models.asset import Asset
from app.db.models.product import Category, Product


@dataclass(frozen=True, slots=True)
class AdReferenceSnapshot:
    """一次性批量查询得到的广告关联快照，消除列表与投放 N+1 查询。"""

    categories: dict[UUID, AdCategory]
    assets: dict[UUID, Asset]
    products: dict[UUID, Product]
    product_categories: dict[UUID, Category]
    visible_product_category_ids: frozenset[UUID]


class AdvertisingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_categories(
        self,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        is_active: bool | None = None,
    ) -> tuple[list[AdCategory], int]:
        stmt = select(AdCategory)
        count_stmt = select(func.count(AdCategory.id))
        if search:
            pattern = f"%{search}%"
            condition = or_(AdCategory.name.ilike(pattern), AdCategory.code.ilike(pattern))
            stmt = stmt.where(condition)
            count_stmt = count_stmt.where(condition)
        if is_active is not None:
            stmt = stmt.where(AdCategory.is_active.is_(is_active))
            count_stmt = count_stmt.where(AdCategory.is_active.is_(is_active))
        total = int(await self.session.scalar(count_stmt) or 0)
        rows = list(
            await self.session.scalars(
                stmt.order_by(AdCategory.sort_order.asc().nulls_last(), AdCategory.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return rows, total

    async def all_categories(self) -> list[AdCategory]:
        return list(
            await self.session.scalars(
                select(AdCategory).order_by(AdCategory.sort_order.asc().nulls_last(), AdCategory.id.desc())
            )
        )

    async def get_category(self, category_id: UUID, *, for_update: bool = False) -> AdCategory | None:
        stmt = select(AdCategory).where(AdCategory.id == category_id)
        if for_update:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return (await self.session.scalars(stmt)).one_or_none()

    async def get_category_by_code(self, code: str) -> AdCategory | None:
        return (await self.session.scalars(select(AdCategory).where(AdCategory.code == code))).one_or_none()

    async def get_categories_by_codes(self, codes: list[str]) -> list[AdCategory]:
        if not codes:
            return []
        return list(await self.session.scalars(select(AdCategory).where(AdCategory.code.in_(codes))))

    async def get_categories_for_update(self, ids: list[UUID]) -> list[AdCategory]:
        if not ids:
            return []
        return list(
            await self.session.scalars(
                select(AdCategory)
                .where(AdCategory.id.in_(ids))
                .order_by(AdCategory.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        )

    async def count_ads_in_category(self, category_id: UUID) -> int:
        return int(await self.session.scalar(select(func.count(Ad.id)).where(Ad.category_id == category_id)) or 0)

    async def list_ads_by_category_ids(
        self, category_ids: list[UUID], *, offset: int = 0, limit: int = 200
    ) -> list[Ad]:
        if not category_ids:
            return []
        return list(
            await self.session.scalars(
                select(Ad)
                .where(Ad.category_id.in_(category_ids))
                .order_by(Ad.sort_order.asc().nulls_last(), Ad.id.desc())
                .offset(offset)
                .limit(limit)
            )
        )

    async def list_ads_filtered(
        self,
        *,
        category_id: UUID | None = None,
        link_type: str | None = None,
        search: str | None = None,
        offset: int = 0,
        limit: int = 200,
    ) -> list[Ad]:
        stmt = select(Ad)
        if category_id is not None:
            stmt = stmt.where(Ad.category_id == category_id)
        if link_type is not None:
            stmt = stmt.where(Ad.link_type == link_type)
        if search:
            pattern = f"%{search}%"
            stmt = stmt.where(or_(Ad.title.ilike(pattern), Ad.subtitle.ilike(pattern), Ad.remark.ilike(pattern)))
        return list(
            await self.session.scalars(
                stmt.order_by(Ad.sort_order.asc().nulls_last(), Ad.id.desc()).offset(offset).limit(limit)
            )
        )

    async def get_ad(self, ad_id: UUID, *, for_update: bool = False) -> Ad | None:
        stmt = select(Ad).where(Ad.id == ad_id)
        if for_update:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return (await self.session.scalars(stmt)).one_or_none()

    async def get_ads_for_update(self, ids: list[UUID]) -> list[Ad]:
        if not ids:
            return []
        return list(
            await self.session.scalars(
                select(Ad)
                .where(Ad.id.in_(ids))
                .order_by(Ad.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        )

    async def product_exists(self, product_id: UUID) -> bool:
        return await self.session.scalar(select(Product.id).where(Product.id == product_id).limit(1)) is not None

    async def product_category_exists(self, category_id: UUID) -> bool:
        return await self.session.scalar(select(Category.id).where(Category.id == category_id).limit(1)) is not None

    async def load_reference_snapshot(self, ads: list[Ad]) -> AdReferenceSnapshot:
        category_ids = sorted({ad.category_id for ad in ads})
        asset_ids = sorted({ad.image_asset_id for ad in ads})
        product_ids = sorted({ad.target_product_id for ad in ads if ad.target_product_id is not None})
        need_product_categories = bool(product_ids) or any(ad.target_category_id is not None for ad in ads)

        ad_categories: dict[UUID, AdCategory] = {}
        if category_ids:
            rows = await self.session.scalars(select(AdCategory).where(AdCategory.id.in_(category_ids)))
            ad_categories = {row.id: row for row in rows}

        assets: dict[UUID, Asset] = {}
        if asset_ids:
            rows_assets = await self.session.scalars(select(Asset).where(Asset.id.in_(asset_ids)))
            assets = {row.id: row for row in rows_assets}

        products: dict[UUID, Product] = {}
        if product_ids:
            rows_products = list(await self.session.scalars(select(Product).where(Product.id.in_(product_ids))))
            products = {row.id: row for row in rows_products}

        product_categories: dict[UUID, Category] = {}
        visible_ids: set[UUID] = set()
        if need_product_categories:
            all_product_categories = list(await self.session.scalars(select(Category)))
            product_categories = {row.id: row for row in all_product_categories}
            for row in all_product_categories:
                current: Category | None = row
                visible = True
                seen: set[UUID] = set()
                while current is not None:
                    if not current.is_active or current.id in seen:
                        visible = False
                        break
                    seen.add(current.id)
                    parent_id = current.parent_id
                    current = product_categories.get(parent_id) if parent_id is not None else None
                    if parent_id is not None and current is None:
                        visible = False
                if visible:
                    visible_ids.add(row.id)

        return AdReferenceSnapshot(
            categories=ad_categories,
            assets=assets,
            products=products,
            product_categories=product_categories,
            visible_product_category_ids=frozenset(visible_ids),
        )

    async def save_category(self, row: AdCategory) -> AdCategory:
        self.session.add(row)
        await self.session.flush()
        return row

    async def delete_category(self, row: AdCategory) -> None:
        await self.session.delete(row)
        await self.session.flush()

    async def save_ad(self, row: Ad) -> Ad:
        self.session.add(row)
        await self.session.flush()
        return row

    async def delete_ad(self, row: Ad) -> None:
        await self.session.delete(row)
        await self.session.flush()


__all__ = ["AdReferenceSnapshot", "AdvertisingRepository"]
