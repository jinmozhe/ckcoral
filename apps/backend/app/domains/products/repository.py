from decimal import Decimal
from typing import Literal
from uuid import UUID

from sqlalchemy import Select, and_, delete, exists, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased
from sqlalchemy.sql.selectable import ScalarSelect

from app.db.models.asset import Asset
from app.db.models.catalog import (
    ProductAttributeValue,
    ProductSkuSpecValue,
    ProductSpecAttribute,
    ProductSpecValue,
    SpecAttribute,
    SpecAttributeValue,
)
from app.db.models.product import Category, Product, ProductDetailImage, ProductImage, ProductSku

from .catalog_repository import CatalogRepository


class ProductRepository(CatalogRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def lock_catalog(self) -> None:
        await self.session.execute(text("SELECT pg_advisory_xact_lock(722341901)"))

    async def delete_unused(self, product_id: UUID) -> None:
        for model in (
            ProductSkuSpecValue,
            ProductAttributeValue,
            ProductSpecValue,
            ProductSpecAttribute,
            ProductImage,
            ProductDetailImage,
            ProductSku,
        ):
            await self.session.execute(delete(model).where(model.product_id == product_id))
        await self.session.execute(delete(Product).where(Product.id == product_id))
        await self.session.flush()

    async def categories(self) -> list[Category]:
        return list(
            await self.session.scalars(
                select(Category)
                .order_by(Category.sort_order.asc().nulls_last(), Category.id.desc())
                .execution_options(populate_existing=True)
            )
        )

    async def get(self, product_id: UUID, *, lock: bool = False) -> Product | None:
        stmt = select(Product).where(Product.id == product_id)
        if lock:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return (await self.session.scalars(stmt)).one_or_none()

    async def skus(self, product_id: UUID) -> list[ProductSku]:
        return list(
            await self.session.scalars(
                select(ProductSku)
                .where(ProductSku.product_id == product_id)
                .order_by(ProductSku.id)
                .execution_options(populate_existing=True)
            )
        )

    async def code_exists(self, code: str, exclude_id: UUID | None = None) -> bool:
        stmt = select(ProductSku.id).where(ProductSku.code == code)
        if exclude_id is not None:
            stmt = stmt.where(ProductSku.id != exclude_id)
        return await self.session.scalar(stmt.limit(1)) is not None

    async def checkout_skus(self, sku_ids: list[UUID]) -> list[tuple[ProductSku, Product]]:
        rows = await self.session.execute(
            select(ProductSku, Product)
            .join(Product, Product.id == ProductSku.product_id)
            .where(ProductSku.id.in_(sku_ids))
            .order_by(ProductSku.id)
            .execution_options(populate_existing=True)
        )
        return [(sku, product) for sku, product in rows.tuples()]

    async def image_ids(self, product_id: UUID) -> list[UUID]:
        return list(
            await self.session.scalars(
                select(ProductImage.asset_id)
                .where(ProductImage.product_id == product_id)
                .order_by(ProductImage.position)
            )
        )

    async def image_urls(self, product_id: UUID) -> list[str]:
        """只读展示查询，不把资产对象用于领域写入。"""
        return list(
            await self.session.scalars(
                select(Asset.url)
                .join(ProductImage, ProductImage.asset_id == Asset.id)
                .where(ProductImage.product_id == product_id)
                .order_by(ProductImage.position)
            )
        )

    async def image_urls_for_products(
        self, product_ids: list[UUID], *, thumbnails: bool = False
    ) -> dict[UUID, list[str]]:
        rows = await self.session.execute(
            select(ProductImage.product_id, func.coalesce(Asset.thumb_url, Asset.url) if thumbnails else Asset.url)
            .join(Asset, ProductImage.asset_id == Asset.id)
            .where(ProductImage.product_id.in_(product_ids))
            .order_by(ProductImage.product_id, ProductImage.position)
        )
        result: dict[UUID, list[str]] = {}
        for product_id, url in rows.tuples():
            result.setdefault(product_id, []).append(url)
        return result

    async def cover_images_for_products(
        self, product_ids: list[UUID]
    ) -> dict[UUID, tuple[str, str | None, str | None]]:
        """批量查询商品首张主图的原图、详情图和缩略图地址。"""
        if not product_ids:
            return {}
        rows = await self.session.execute(
            select(ProductImage.product_id, Asset.url, Asset.detail_url, Asset.thumb_url)
            .join(Asset, ProductImage.asset_id == Asset.id)
            .where(ProductImage.product_id.in_(product_ids))
            .order_by(ProductImage.product_id, ProductImage.position)
        )
        result: dict[UUID, tuple[str, str | None, str | None]] = {}
        for product_id, url, detail_url, thumb_url in rows.tuples():
            if product_id not in result:
                result[product_id] = (url, detail_url, thumb_url)
        return result

    async def sku_image_urls(self, sku_ids: list[UUID]) -> dict[UUID, tuple[str, str]]:
        rows = await self.session.execute(
            select(ProductSku.id, Asset.url, func.coalesce(Asset.thumb_url, Asset.url))
            .join(Asset, Asset.id == ProductSku.image_asset_id)
            .where(ProductSku.id.in_(sku_ids))
        )
        return {sku_id: (url, thumb) for sku_id, url, thumb in rows.tuples()}

    async def image_assets(self, product_id: UUID, *, detail: bool = False) -> list[Asset]:
        """Read-only projection of images already bound to this product."""
        relation = ProductDetailImage if detail else ProductImage
        return list(
            await self.session.scalars(
                select(Asset)
                .join(relation, relation.asset_id == Asset.id)
                .where(relation.product_id == product_id)
                .order_by(relation.position)
            )
        )

    async def replace_detail_images(self, product_id: UUID, asset_ids: list[UUID]) -> None:
        await self.session.execute(delete(ProductDetailImage).where(ProductDetailImage.product_id == product_id))
        for position, asset_id in enumerate(asset_ids):
            self.session.add(ProductDetailImage(product_id=product_id, asset_id=asset_id, position=position))
        await self.session.flush()

    async def details(
        self, product_ids: list[UUID]
    ) -> tuple[dict[UUID, list[ProductSku]], dict[UUID, list[UUID]], dict[UUID, list[str]]]:
        skus: dict[UUID, list[ProductSku]] = {key: [] for key in product_ids}
        image_ids: dict[UUID, list[UUID]] = {key: [] for key in product_ids}
        urls: dict[UUID, list[str]] = {key: [] for key in product_ids}
        if not product_ids:
            return skus, image_ids, urls
        variants = await self.session.scalars(
            select(ProductSku)
            .where(ProductSku.product_id.in_(product_ids))
            .order_by(ProductSku.product_id, ProductSku.id)
        )
        for variant in variants:
            skus[variant.product_id].append(variant)
        images = await self.session.execute(
            select(ProductImage.product_id, ProductImage.asset_id, Asset.url)
            .join(Asset, Asset.id == ProductImage.asset_id)
            .where(ProductImage.product_id.in_(product_ids))
            .order_by(ProductImage.product_id, ProductImage.position)
        )
        for product_id, asset_id, url in images:
            image_ids[product_id].append(asset_id)
            urls[product_id].append(url)
        return skus, image_ids, urls

    async def replace_images(self, product_id: UUID, asset_ids: list[UUID]) -> None:
        await self.session.execute(delete(ProductImage).where(ProductImage.product_id == product_id))
        for position, asset_id in enumerate(asset_ids):
            self.session.add(ProductImage(product_id=product_id, asset_id=asset_id, position=position))
        await self.session.flush()

    async def page(
        self,
        page: int,
        page_size: int,
        *,
        public: bool = False,
        search: str | None = None,
        category_id: UUID | None = None,
        status: str | None = None,
        product_type: str | None = None,
        is_home_recommended: bool | None = None,
        sort: Literal["price_asc", "price_desc"] | None = None,
    ) -> tuple[list[Product], int]:
        query = select(Product)
        if search:
            name_matches = Product.name.icontains(search, autoescape=True)
            if public:
                query = query.where(name_matches)
            else:
                query = query.where(
                    or_(
                        name_matches,
                        Product.id.in_(
                            select(ProductSku.product_id).where(ProductSku.code.icontains(search, autoescape=True))
                        ),
                    )
                )
        if category_id is not None and not public:
            query = query.where(Product.category_id == category_id)
        if status is not None:
            query = query.where(Product.status == status)
        if product_type is not None:
            query = query.where(Product.product_type == product_type)
        if is_home_recommended is not None:
            query = query.where(Product.is_home_recommended.is_(is_home_recommended))
        if public:
            query = self._public_query(query, category_id)
        total = int(await self.session.scalar(select(func.count()).select_from(query.subquery())) or 0)
        if public and sort is not None:
            price = self._public_lowest_price_subquery()
            query = query.order_by(price.asc().nulls_last() if sort == "price_asc" else price.desc().nulls_last())
        rows = await self.session.scalars(
            query.order_by(Product.id.desc()).offset((page - 1) * page_size).limit(page_size)
        )
        return list(rows), total

    @staticmethod
    def _public_lowest_price_subquery() -> ScalarSelect[Decimal]:
        """Match the public SKU availability checks before choosing the lowest price."""
        inactive_adoption = exists(
            select(1)
            .select_from(ProductSpecAttribute)
            .outerjoin(SpecAttribute, SpecAttribute.id == ProductSpecAttribute.attribute_id)
            .where(
                ProductSpecAttribute.product_id == Product.id,
                ProductSpecAttribute.is_current.is_(True),
                ProductSpecAttribute.attribute_id.is_not(None),
                or_(SpecAttribute.id.is_(None), SpecAttribute.is_active.is_(False)),
            )
            .correlate(Product)
        )
        inactive_selection = exists(
            select(1)
            .select_from(ProductSkuSpecValue)
            .outerjoin(ProductSpecValue, ProductSpecValue.id == ProductSkuSpecValue.spec_value_id)
            .outerjoin(SpecAttributeValue, SpecAttributeValue.id == ProductSpecValue.value_id)
            .where(
                ProductSkuSpecValue.sku_id == ProductSku.id,
                or_(
                    ProductSpecValue.id.is_(None),
                    ProductSpecValue.is_current.is_(False),
                    and_(
                        ProductSpecValue.value_id.is_not(None),
                        or_(SpecAttributeValue.id.is_(None), SpecAttributeValue.is_active.is_(False)),
                    ),
                ),
            )
            .correlate(ProductSku)
        )
        return (
            select(func.min(ProductSku.price))
            .where(
                ProductSku.product_id == Product.id,
                ProductSku.is_active.is_(True),
                ProductSku.archived_at.is_(None),
                ~inactive_adoption,
                ~inactive_selection,
            )
            .correlate(Product)
            .scalar_subquery()
        )

    @staticmethod
    def _public_query(query: Select[tuple[Product]], category_id: UUID | None = None) -> Select[tuple[Product]]:
        parent = aliased(Category)
        grandparent = aliased(Category)
        query = (
            query.join(Category, Category.id == Product.category_id)
            .outerjoin(parent, parent.id == Category.parent_id)
            .outerjoin(grandparent, grandparent.id == parent.parent_id)
            .where(
                Product.status == "on_sale",
                Category.is_active.is_(True),
                (Category.parent_id.is_(None) | parent.is_active.is_(True)),
                (parent.parent_id.is_(None) | grandparent.is_active.is_(True)),
            )
        )
        if category_id is not None:
            query = query.where(
                or_(Category.id == category_id, parent.id == category_id, grandparent.id == category_id)
            )
        return query

    async def public_recommendations(self) -> list[Product]:
        query = self._public_query(select(Product).where(Product.is_home_recommended.is_(True)))
        return list(
            await self.session.scalars(
                query.order_by(Product.home_recommend_sort.asc().nulls_last(), Product.id.desc())
            )
        )

    async def save(self, value: Category | Product | ProductSku) -> None:
        self.session.add(value)
        await self.session.flush()
