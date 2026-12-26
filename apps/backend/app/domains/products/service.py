from typing import Literal, cast
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.batch import ActiveStatusBatch, BatchCompleted
from app.core.error_codes import ErrorCode
from app.core.exceptions import AppException
from app.core.identifiers import new_uuid7
from app.core.pagination import PageResult
from app.core.restricted_html import restricted_html
from app.db.models.product import Category, Product, ProductSku

from .catalog_repository import CatalogSnapshot
from .catalog_schemas import CandidateAppend, DescriptionSet, DescriptionUpdate, SpecificationConversion
from .catalog_service import catalog_conflict
from .repository import ProductRepository
from .schemas import (
    CategoryInput,
    CategoryRead,
    CategoryUpdate,
    CheckoutSku,
    ProductCreate,
    ProductDetailRead,
    ProductImageRead,
    ProductRead,
    ProductRecommendationBatch,
    ProductRecommendationUpdate,
    ProductStatusUpdate,
    ProductUpdate,
    PublicDetailImageRead,
    PublicProductDetailRead,
    PublicProductRead,
    PublicSkuRead,
    SkuInput,
    SkuRead,
    SkuStatusBatch,
    SkuUpdate,
    validate_category_tree,
)
from .specification_service import SpecificationService


class ProductService(SpecificationService):
    def __init__(self, repository: ProductRepository) -> None:
        self.repository = repository

    @classmethod
    def for_session(cls, session: AsyncSession) -> "ProductService":
        return cls(ProductRepository(session))

    async def lock_changes(self) -> None:
        await self.repository.lock_catalog()

    async def delete_unused_in_open_transaction(self, product_id: UUID, revision: int) -> None:
        product = await self.repository.get(product_id, lock=True)
        if product is None or product.revision != revision or product.status == "on_sale":
            raise AppException(
                status_code=409, code=ErrorCode.PRODUCT_REVISION_CONFLICT, message="商品状态已变更，请重新预检"
            )
        await self.repository.delete_unused(product_id)

    async def available_sku_ids(self, sku_ids: list[UUID]) -> set[UUID]:
        categories = {row.id: row for row in await self.repository.categories()}
        grouped: dict[UUID, list[UUID]] = {}
        rows = await self.repository.checkout_skus(sku_ids)
        for sku, product in rows:
            grouped.setdefault(product.id, []).append(sku.id)
        available: set[UUID] = set()
        for product_id in grouped:
            product_rows = [(sku, product) for sku, product in rows if product.id == product_id]
            product = product_rows[0][1]
            if product.status != "on_sale":
                continue
            category_id: UUID | None = product.category_id
            visible = True
            while category_id is not None:
                category = categories.get(category_id)
                if category is None or not category.is_active:
                    visible = False
                    break
                category_id = category.parent_id
            if not visible:
                continue
            adoptions = await self.repository.adoptions(product_id)
            selections = await self.repository.sku_selections(product_id)
            for sku, _ in product_rows:
                if await self.sku_is_available(sku, adoptions, selections):
                    available.add(sku.id)
        return available

    async def checkout_skus(self, sku_ids: list[UUID]) -> list[CheckoutSku]:
        rows = await self.repository.checkout_skus(sorted(set(sku_ids), key=lambda item: item.hex))
        if len(rows) != len(set(sku_ids)):
            raise AppException(status_code=404, code=ErrorCode.SKU_NOT_FOUND, message="SKU 不存在")
        categories = {category.id: category for category in await self.repository.categories()}
        result: list[CheckoutSku] = []
        for sku, product in rows:
            if product.status != "on_sale":
                raise AppException(status_code=409, code=ErrorCode.CHECKOUT_INVALID, message="SKU 当前不可销售")
            category_id: UUID | None = product.category_id
            while category_id is not None:
                category = categories.get(category_id)
                if category is None or not category.is_active:
                    raise AppException(
                        status_code=409, code=ErrorCode.CATEGORY_UNAVAILABLE, message="商品分类当前不可用"
                    )
                category_id = category.parent_id
            if not await self.sku_is_available(
                sku, await self.repository.adoptions(product.id), await self.repository.sku_selections(product.id)
            ):
                raise AppException(status_code=409, code=ErrorCode.CHECKOUT_INVALID, message="SKU 当前不可销售")
            result.append(
                CheckoutSku(
                    id=sku.id,
                    product_id=product.id,
                    code=sku.code,
                    specifications=sku.specifications,
                    price=sku.price,
                    weight_grams=sku.weight_grams,
                    product_name=product.name,
                    product_type=cast(Literal["physical", "virtual"], product.product_type),
                    product_revision=product.revision,
                )
            )
        return result

    async def categories(self, *, public: bool = False) -> list[CategoryRead]:
        rows = await self.repository.categories()
        by_id = {row.id: row for row in rows}
        result: list[CategoryRead] = []
        for row in rows:
            if public:
                current: Category | None = row
                visible = True
                while current is not None:
                    if not current.is_active:
                        visible = False
                        break
                    current = by_id.get(current.parent_id) if current.parent_id is not None else None
                if not visible:
                    continue
            # 联查图标资产 URL
            icon_url = await self.repository.asset_url(row.icon_asset_id)
            result.append(CategoryRead.model_validate(row).model_copy(update={"icon_url": icon_url}))
        return result

    async def save_category(self, data: CategoryInput, category_id: UUID | None = None) -> CategoryRead:
        await self.repository.lock_catalog()
        rows = await self.repository.categories()
        if category_id is None:
            if len(rows) >= 1000:
                raise AppException(status_code=409, code=ErrorCode.CATEGORY_LIMIT, message="分类数量达到上限")
            row = Category(id=new_uuid7(), revision=1)
        else:
            found = next((item for item in rows if item.id == category_id), None)
            if found is None:
                raise AppException(status_code=404, code=ErrorCode.CATEGORY_NOT_FOUND, message="分类不存在")
            if not isinstance(data, CategoryUpdate) or found.revision != data.revision:
                raise AppException(status_code=409, code=ErrorCode.CATEGORY_REVISION_CONFLICT, message="分类已变更")
            row = found
            row.revision += 1
        parents = {item.id: item.parent_id for item in rows}
        parents[row.id] = data.parent_id
        try:
            validate_category_tree(parents)
        except ValueError as exc:
            raise AppException(status_code=409, code=ErrorCode.CATEGORY_TREE_REJECTED, message=str(exc)) from exc
        row.name, row.parent_id, row.sort_order, row.is_active = (
            data.name,
            data.parent_id,
            data.sort_order,
            data.is_active,
        )
        row.icon_asset_id = data.icon_asset_id
        row.description = data.description
        row.purchase_mode = data.purchase_mode
        row.points_earn_ratio = data.points_earn_ratio
        await self.repository.save(row)
        # 联查图标 URL 后返回
        icon_url = await self.repository.asset_url(row.icon_asset_id)
        return CategoryRead.model_validate(row).model_copy(update={"icon_url": icon_url})

    async def _category(self, category_id: UUID) -> None:
        categories = {row.id: row for row in await self.repository.categories()}
        current: UUID | None = category_id
        while current is not None:
            category = categories.get(current)
            if category is None or not category.is_active:
                raise AppException(
                    status_code=409, code=ErrorCode.CATEGORY_UNAVAILABLE, message="分类或上级分类不存在或已停用"
                )
            current = category.parent_id

    async def _get(self, product_id: UUID, *, lock: bool = False) -> Product:
        row = await self.repository.get(product_id, lock=lock)
        if row is None:
            raise AppException(status_code=404, code=ErrorCode.PRODUCT_NOT_FOUND, message="商品不存在")
        return row

    async def read(
        self,
        product_id: UUID,
        *,
        cover: tuple[str, str | None, str | None] | None = None,
        cover_loaded: bool = False,
    ) -> ProductRead:
        row = await self._get(product_id)
        if not cover_loaded:
            cover = (await self.repository.cover_images_for_products([row.id])).get(row.id)
        cover_image_url, cover_detail_url, cover_thumb_url = cover if cover is not None else (None, None, None)
        return ProductRead(
            id=row.id,
            name=row.name,
            description=row.description,
            description_format="restricted_html_v1" if row.description_version == 1 else "legacy",
            product_type=cast(Literal["physical", "virtual"], row.product_type),
            category_id=row.category_id,
            brand_id=row.brand_id,
            purchase_limit_quantity=row.purchase_limit_quantity,
            status=cast(Literal["draft", "on_sale", "off_sale"], row.status),
            revision=row.revision,
            image_asset_ids=await self.repository.image_ids(row.id),
            cover_image_url=cover_image_url,
            cover_detail_url=cover_detail_url,
            cover_thumb_url=cover_thumb_url,
            is_home_recommended=row.is_home_recommended,
            home_recommend_sort=row.home_recommend_sort,
            skus=await self._sku_reads(row.id),
            attributes=await self.adoption_reads(row.id),
        )

    async def detail_read(self, product_id: UUID) -> ProductDetailRead:
        product = await self.read(product_id)
        images = await self._image_reads(product_id, detail=False)
        details = await self._image_reads(product_id, detail=True)
        return ProductDetailRead(
            **product.model_dump(),
            image_assets=images,
            detail_image_asset_ids=[image.asset_id for image in details],
            detail_images=details,
        )

    async def _image_reads(self, product_id: UUID, *, detail: bool) -> list[ProductImageRead]:
        return [
            ProductImageRead(
                asset_id=asset.id,
                url=asset.url,
                detail_url=asset.detail_url,
                thumb_url=asset.thumb_url,
                original_name=asset.original_name,
                file_size=asset.file_size,
                width=asset.width,
                height=asset.height,
                frame_count=asset.frame_count,
            )
            for asset in await self.repository.image_assets(product_id, detail=detail)
        ]

    async def public_detail_read(self, product_id: UUID) -> PublicProductDetailRead:
        product = await self.public_read(product_id)
        details = await self._image_reads(product_id, detail=True)
        images: list[PublicDetailImageRead] = []
        for image in details:
            if image.width is None or image.height is None or image.frame_count != 1:
                raise AppException(
                    status_code=409,
                    code=ErrorCode.PRODUCT_IMAGE_REJECTED,
                    message="商品详情图片元数据无效，请联系管理员",
                )
            images.append(PublicDetailImageRead(url=image.url, width=image.width, height=image.height))
        return PublicProductDetailRead(**product.model_dump(), detail_images=images)

    async def public_read(self, product_id: UUID) -> PublicProductRead:
        row = await self._get(product_id)
        visible_categories = await self._public_category_ids()
        if row.status != "on_sale" or row.category_id not in visible_categories:
            raise AppException(status_code=404, code=ErrorCode.PRODUCT_NOT_FOUND, message="商品不存在")
        snapshot = await self.repository.catalog_snapshot([row.id])
        skus, _, images = await self.repository.details([row.id])
        sku_images = await self.repository.sku_image_urls([sku.id for sku in skus[row.id]])
        thumbnails = await self.repository.image_urls_for_products([row.id], thumbnails=True)
        return await self._public_read(
            row, visible_categories, snapshot, skus[row.id], images[row.id], sku_images, thumbnails.get(row.id, [])
        )

    async def _public_category_ids(self) -> set[UUID]:
        # Product visibility needs category status only, not each category's icon URL.
        rows = await self.repository.categories()
        by_id = {row.id: row for row in rows}
        visible = set()
        for row in rows:
            current = row
            while current.is_active and current.parent_id in by_id:
                current = by_id[current.parent_id]
            if current.is_active:
                visible.add(row.id)
        return visible

    async def _public_read(
        self,
        row: Product,
        visible_categories: set[UUID],
        snapshot: CatalogSnapshot,
        skus: list[ProductSku],
        images: list[str],
        sku_images: dict[UUID, tuple[str, str]],
        thumbnails: list[str],
    ) -> PublicProductRead:
        if row.status != "on_sale":
            raise AppException(status_code=404, code=ErrorCode.PRODUCT_NOT_FOUND, message="商品不存在")
        if row.category_id not in visible_categories:
            raise AppException(status_code=404, code=ErrorCode.PRODUCT_NOT_FOUND, message="商品不存在")
        adoptions = snapshot.adoptions.get(row.id, [])
        selections = snapshot.selections.get(row.id, [])
        visible_skus = [
            PublicSkuRead.model_validate(sku).model_copy(
                update={
                    "image_url": sku_images[sku.id][0] if sku.id in sku_images else None,
                    "thumb_url": sku_images[sku.id][1] if sku.id in sku_images else None,
                }
            )
            for sku in skus
            if await self.sku_is_available(sku, adoptions, selections, snapshot=snapshot)
        ]
        return PublicProductRead(
            id=row.id,
            name=row.name,
            description=restricted_html(row.description) if row.description_version == 1 else "",
            description_format="restricted_html_v1" if row.description_version == 1 else "legacy",
            product_type=cast(Literal["physical", "virtual"], row.product_type),
            category_id=row.category_id,
            brand_id=row.brand_id,
            images=images,
            thumbnail_images=thumbnails,
            skus=visible_skus,
            attributes=await self.adoption_reads(row.id, current_only=True, snapshot=snapshot),
        )

    async def page(
        self,
        page: int,
        page_size: int,
        *,
        search: str | None = None,
        category_id: UUID | None = None,
        status: str | None = None,
        product_type: str | None = None,
        is_home_recommended: bool | None = None,
    ) -> PageResult[ProductRead]:
        rows, total = await self.repository.page(
            page,
            page_size,
            search=search,
            category_id=category_id,
            status=status,
            product_type=product_type,
            is_home_recommended=is_home_recommended,
        )
        covers = await self.repository.cover_images_for_products([row.id for row in rows])
        return PageResult[ProductRead].create(
            items=[await self.read(row.id, cover=covers.get(row.id), cover_loaded=True) for row in rows],
            page=page,
            page_size=page_size,
            total=total,
        )

    async def public_page(
        self,
        page: int,
        page_size: int,
        *,
        category_id: UUID | None = None,
        search: str | None = None,
        sort: Literal["price_asc", "price_desc"] | None = None,
    ) -> PageResult[PublicProductRead]:
        keyword = search.strip() if search is not None else None
        rows, total = await self.repository.page(
            page, page_size, public=True, category_id=category_id, search=keyword, sort=sort
        )
        return PageResult[PublicProductRead].create(
            items=await self._public_reads(rows), page=page, page_size=page_size, total=total
        )

    async def public_recommendations(self) -> list[PublicProductRead]:
        return await self._public_reads(await self.repository.public_recommendations())

    async def _public_reads(self, rows: list[Product]) -> list[PublicProductRead]:
        product_ids = [row.id for row in rows]
        visible_categories = await self._public_category_ids() if rows else set()
        snapshot = await self.repository.catalog_snapshot(product_ids)
        skus, _, images = await self.repository.details(product_ids)
        sku_images = await self.repository.sku_image_urls([sku.id for values in skus.values() for sku in values])
        thumbnails = await self.repository.image_urls_for_products(product_ids, thumbnails=True)
        return [
            await self._public_read(
                row, visible_categories, snapshot, skus[row.id], images[row.id], sku_images, thumbnails.get(row.id, [])
            )
            for row in rows
        ]

    async def set_recommendation(self, product_id: UUID, data: ProductRecommendationUpdate) -> ProductRead:
        await self.repository.lock_catalog()
        row = await self._get(product_id, lock=True)
        self._check_revision(row, data.revision)
        row.is_home_recommended = data.is_home_recommended
        row.home_recommend_sort = data.home_recommend_sort
        row.revision += 1
        await self.repository.save(row)
        return await self.read(product_id)

    async def set_recommendations(self, data: ProductRecommendationBatch) -> BatchCompleted:
        await self.repository.lock_catalog()
        rows: list[Product] = []
        for target in sorted(data.targets, key=lambda item: item.id):
            row = await self._get(target.id, lock=True)
            self._check_revision(row, target.revision)
            rows.append(row)
        for row in rows:
            row.is_home_recommended = data.is_home_recommended
            row.revision += 1
            await self.repository.save(row)
        return BatchCompleted(completed_count=len(rows))

    async def create(self, data: ProductCreate) -> ProductRead:
        await self.repository.lock_catalog()
        await self._category(data.category_id)
        await self._brand(data.brand_id)
        row = Product(
            id=new_uuid7(),
            **data.model_dump(
                exclude={"skus", "image_asset_ids", "detail_image_asset_ids", "attributes", "category_revision"}
            ),
            status="draft",
            revision=1,
        )
        await self.repository.save(row)
        await self.build_specifications(row, data)
        await self.repository.replace_images(row.id, data.image_asset_ids)
        await self.repository.replace_detail_images(row.id, data.detail_image_asset_ids)
        return await self.read(row.id)

    async def set_categories_active(self, data: ActiveStatusBatch) -> BatchCompleted:
        await self.repository.lock_catalog()
        categories = {row.id: row for row in await self.repository.categories()}
        for target in sorted(data.targets, key=lambda item: item.id):
            row = categories.get(target.id)
            if row is None:
                raise AppException(status_code=404, code=ErrorCode.CATEGORY_NOT_FOUND, message="分类不存在")
            if row.revision != target.revision:
                raise AppException(
                    status_code=409, code=ErrorCode.CATEGORY_REVISION_CONFLICT, message="分类已变更，请刷新后重试"
                )
            row.is_active = data.is_active
            row.revision += 1
            await self.repository.save(row)
        return BatchCompleted(completed_count=len(data.targets))

    async def update(self, product_id: UUID, data: ProductUpdate) -> ProductRead:
        await self.repository.lock_catalog()
        row = await self._get(product_id, lock=True)
        self._check_revision(row, data.revision)
        await self._category(data.category_id)
        if data.product_type != row.product_type:
            raise AppException(status_code=409, code=ErrorCode.PRODUCT_TYPE_IMMUTABLE, message="商品类型创建后不能改变")
        if data.category_id != row.category_id:
            template = await self.repository.template(data.category_id)
            adoptions = {
                item.attribute_id: item
                for item in await self.repository.adoptions(row.id)
                if item.is_current and item.attribute_id is not None
            }
            if any(item.is_required and item.attribute_id not in adoptions for item in template) or any(
                item.attribute_id in adoptions
                and (
                    item.is_variant != adoptions[item.attribute_id].is_variant
                    or item.is_required != adoptions[item.attribute_id].is_required
                    or item.allow_custom_value != adoptions[item.attribute_id].allow_custom_value
                )
                for item in template
            ):
                raise catalog_conflict("新分类模板与当前采用不符，请先调整规格采用")
        if data.brand_id != row.brand_id:
            await self._brand(data.brand_id)
        row.name, row.description, row.category_id = data.name, data.description, data.category_id
        row.description_version = 1
        row.brand_id, row.purchase_limit_quantity = data.brand_id, data.purchase_limit_quantity
        row.revision += 1
        await self.repository.replace_images(product_id, data.image_asset_ids)
        await self.repository.replace_detail_images(product_id, data.detail_image_asset_ids)
        await self.repository.save(row)
        if row.status == "on_sale":
            await self.validate_publish(product_id)
        return await self.read(product_id)

    async def write_sku(self, product_id: UUID, data: SkuUpdate, sku_id: UUID | None) -> ProductRead:
        await self.repository.lock_catalog()
        row = await self._get(product_id, lock=True)
        self._check_revision(row, data.revision)
        await self._write_sku(product_id, data, sku_id)
        row.revision += 1
        await self.repository.save(row)
        if row.status == "on_sale":
            await self.validate_publish(product_id)
        return await self.read(product_id)

    async def _write_sku(self, product_id: UUID, data: SkuInput, sku_id: UUID | None = None) -> None:
        rows = [row for row in await self.repository.skus(product_id) if row.archived_at is None]
        if await self.repository.code_exists(data.code, sku_id):
            raise AppException(status_code=409, code=ErrorCode.SKU_CODE_CONFLICT, message="SKU 编码已使用")
        key, _, candidates = await self.combination(product_id, data.spec_value_ids)
        if any(row.id != sku_id and row.specification_key == key for row in rows):
            raise AppException(status_code=409, code=ErrorCode.SKU_SPEC_CONFLICT, message="规格组合已存在")
        if sku_id is None:
            if len(rows) >= 100:
                raise AppException(status_code=409, code=ErrorCode.SKU_LIMIT, message="每商品最多一百个 SKU")
            await self.insert_sku(
                product_id,
                data,
                data.spec_value_ids,
                max((row.sku_no for row in rows), default=0) + 1 if candidates else 0,
            )
            return
        else:
            found = next((row for row in rows if row.id == sku_id), None)
            if found is None:
                raise AppException(status_code=404, code=ErrorCode.SKU_NOT_FOUND, message="SKU 不属于此商品")
            row = found
            if row.specification_key != key:
                raise catalog_conflict("货品规格身份不可原位修改，请使用规格转换")
        self.set_sku_fields(row, data)
        await self.repository.save(row)

    async def validate_publish(self, product_id: UUID) -> None:
        row = await self._get(product_id)
        await self._category(row.category_id)
        all_skus = [sku for sku in await self.repository.skus(product_id) if sku.archived_at is None]
        adoptions = await self.repository.adoptions(product_id)
        selections = await self.repository.sku_selections(product_id)
        variants = [item for item in adoptions if item.is_current and item.is_variant]
        if (not variants and (len(all_skus) != 1 or all_skus[0].sku_no != 0)) or (
            variants and (not all_skus or any(sku.sku_no <= 0 for sku in all_skus))
        ):
            raise catalog_conflict("默认 SKU 与多规格集合不符合当前采用")
        for sku in all_skus:
            key, display, _ = await self.combination(
                product_id, [item.spec_value_id for item in selections if item.sku_id == sku.id]
            )
            if key != sku.specification_key or display != sku.specifications:
                raise catalog_conflict("SKU 规格关系与展示快照不一致")
        skus = [sku for sku in all_skus if await self.sku_is_available(sku, adoptions, selections)]
        if not skus or not await self.repository.image_ids(product_id):
            raise AppException(
                status_code=409, code=ErrorCode.PRODUCT_NOT_PUBLISHABLE, message="上架需要启用 SKU 和商品图片"
            )

    async def set_skus_active(self, product_id: UUID, data: SkuStatusBatch) -> ProductRead:
        await self.repository.lock_catalog()
        product = await self._get(product_id, lock=True)
        self._check_revision(product, data.revision)
        rows = {sku.id: sku for sku in await self.repository.skus(product_id) if sku.archived_at is None}
        if any(sku_id not in rows for sku_id in data.sku_ids):
            raise AppException(status_code=404, code=ErrorCode.SKU_NOT_FOUND, message="SKU 不属于此商品")
        for sku_id in sorted(data.sku_ids):
            rows[sku_id].is_active = data.is_active
            await self.repository.save(rows[sku_id])
        if product.status == "on_sale":
            await self.validate_publish(product_id)
        product.revision += 1
        await self.repository.save(product)
        return await self.read(product_id)

    async def set_status(self, product_id: UUID, data: ProductStatusUpdate) -> ProductRead:
        await self.repository.lock_catalog()
        row = await self._get(product_id, lock=True)
        self._check_revision(row, data.revision)
        if data.status == "on_sale":
            await self.validate_publish(product_id)
        row.status = data.status
        row.revision += 1
        await self.repository.save(row)
        return await self.read(product_id)

    @staticmethod
    def _check_revision(row: Product, revision: int) -> None:
        if row.revision != revision:
            raise AppException(
                status_code=409, code=ErrorCode.PRODUCT_REVISION_CONFLICT, message="商品已变更，请重新读取"
            )

    async def _sku_reads(self, product_id: UUID) -> list[SkuRead]:
        selections = await self.repository.sku_selections(product_id)
        result: list[SkuRead] = []
        skus = await self.repository.skus(product_id)
        images = await self.repository.sku_image_urls([sku.id for sku in skus])
        for sku in skus:
            item = SkuRead.model_validate(sku)
            if sku.id in images:
                item.image_url, item.thumb_url = images[sku.id]
            item.spec_value_ids = [row.spec_value_id for row in selections if row.sku_id == sku.id]
            result.append(item)
        return result

    async def _brand(self, brand_id: UUID | None) -> None:
        if brand_id is not None:
            brand = await self.repository.brand(brand_id)
            if brand is None or not brand.is_active:
                raise catalog_conflict("新关联品牌必须存在且启用")

    async def convert_specifications(
        self, product_id: UUID, data: SpecificationConversion
    ) -> tuple[ProductRead, list[UUID]]:
        await self.repository.lock_catalog()
        product = await self._get(product_id, lock=True)
        self._check_revision(product, data.revision)
        await self._category(product.category_id)
        retired = await self.retire_specifications(product_id)
        await self.build_specifications(product, data)
        product.revision += 1
        await self.repository.save(product)
        if product.status == "on_sale":
            await self.validate_publish(product_id)
        return await self.read(product_id), retired

    async def save_descriptions(self, product_id: UUID, data: DescriptionSet) -> ProductRead:
        await self.repository.lock_catalog()
        product = await self._get(product_id, lock=True)
        self._check_revision(product, data.revision)
        await self.set_descriptions(product, data)
        product.revision += 1
        await self.repository.save(product)
        if product.status == "on_sale":
            await self.validate_publish(product_id)
        return await self.read(product_id)

    async def add_candidates(self, product_id: UUID, adoption_id: UUID, data: CandidateAppend) -> ProductRead:
        await self.repository.lock_catalog()
        product = await self._get(product_id, lock=True)
        self._check_revision(product, data.revision)
        await self.append_candidates(product, adoption_id, data)
        product.revision += 1
        await self.repository.save(product)
        return await self.read(product_id)

    async def update_description(self, product_id: UUID, adoption_id: UUID, data: DescriptionUpdate) -> ProductRead:
        await self.repository.lock_catalog()
        product = await self._get(product_id, lock=True)
        self._check_revision(product, data.revision)
        await self.replace_description(product, adoption_id, data)
        product.revision += 1
        await self.repository.save(product)
        if product.status == "on_sale":
            await self.validate_publish(product_id)
        return await self.read(product_id)

    async def require_current_sku(self, sku_id: UUID) -> None:
        await self.repository.lock_catalog()
        rows = await self.repository.checkout_skus([sku_id])
        if not rows or rows[0][0].archived_at is not None:
            raise catalog_conflict("SKU 不存在或已归档，不能人工调整库存")

    async def archived_sku_ids(self, sku_ids: list[UUID]) -> set[UUID]:
        await self.repository.lock_catalog()
        return {sku.id for sku, _ in await self.repository.checkout_skus(sku_ids) if sku.archived_at is not None}
