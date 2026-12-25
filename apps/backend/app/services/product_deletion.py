"""商品删除只读预检：未知外部引用同样阻断，库存历史永远保留。"""

from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.error_codes import ErrorCode
from app.core.exceptions import AppException
from app.db.models.base import Base
from app.db.models.inventory import InventoryAccount
from app.db.models.product import Product, ProductSku

PRODUCT_OWNED_TABLES = frozenset(
    {
        "products",
        "product_skus",
        "product_images",
        "product_detail_images",
        "product_spec_attributes",
        "product_spec_values",
        "product_sku_spec_values",
        "product_attribute_values",
    }
)


class ProductDeleteBlockerRead(BaseModel):
    code: str
    message: str
    count: int


class ProductDeleteCheckRead(BaseModel):
    product_id: UUID
    product_name: str
    revision: int
    deletable: bool
    sku_ids: list[UUID]
    blockers: list[ProductDeleteBlockerRead]


class ProductDeletionQuery:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def inspect(self, product_id: UUID, *, lock: bool = False) -> ProductDeleteCheckRead:
        statement = select(Product).where(Product.id == product_id)
        if lock:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        product = (await self.session.scalars(statement)).one_or_none()
        if product is None:
            raise AppException(status_code=404, code=ErrorCode.PRODUCT_NOT_FOUND, message="商品不存在")
        sku_statement = select(ProductSku.id).where(ProductSku.product_id == product_id).order_by(ProductSku.id)
        if lock:
            sku_statement = sku_statement.with_for_update()
        sku_ids = list(await self.session.scalars(sku_statement))
        blockers = []
        if product.status == "on_sale":
            blockers.append(ProductDeleteBlockerRead(code="on_sale", message="在售商品须先下架", count=1))
        stock_statement = (
            select(InventoryAccount).where(InventoryAccount.sku_id.in_(sku_ids)).order_by(InventoryAccount.sku_id)
        )
        if lock:
            stock_statement = stock_statement.with_for_update().execution_options(populate_existing=True)
        stocks = list(await self.session.scalars(stock_statement))
        if len(stocks) != len(sku_ids):
            blockers.append(
                ProductDeleteBlockerRead(code="inventory_missing", message="库存账户不完整，请先核对", count=1)
            )
        nonzero = sum(1 for stock in stocks if stock.available or stock.reserved)
        if nonzero:
            blockers.append(
                ProductDeleteBlockerRead(
                    code="inventory_nonzero", message="存在可售或占用库存，禁止删除", count=nonzero
                )
            )
        labels = {
            "inventory_movements": "不可变库存流水",
            "inventory_reservations": "库存预占历史",
            "order_items": "订单明细",
            "cart_items": "用户购物车",
            "ads": "运营广告",
            "member_price_rules": "会员价格规则",
            "commission_amount_rules": "分佣金额规则",
            "product_purchase_limits": "限购累计",
            "product_purchase_records": "购买历史",
        }
        for table in sorted(Base.metadata.tables.values(), key=lambda value: value.name):
            if table.name in PRODUCT_OWNED_TABLES or table.name == "inventory_accounts":
                continue
            conditions = []
            for foreign_key in table.foreign_keys:
                target = foreign_key.column
                if target.table.name == "products" and target.name == "id":
                    conditions.append(foreign_key.parent == product_id)
                elif target.table.name == "product_skus" and target.name == "id":
                    conditions.append(foreign_key.parent.in_(sku_ids))
            if conditions:
                count = int(
                    await self.session.scalar(select(func.count()).select_from(table).where(or_(*conditions))) or 0
                )
                if count:
                    blockers.append(
                        ProductDeleteBlockerRead(
                            code=table.name,
                            message=f"存在{labels.get(table.name, '关联业务记录')}，必须保留或先解除允许解除的引用",
                            count=count,
                        )
                    )
        return ProductDeleteCheckRead(
            product_id=product.id,
            product_name=product.name,
            revision=product.revision,
            deletable=not blockers,
            sku_ids=sku_ids,
            blockers=blockers,
        )
