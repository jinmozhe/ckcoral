from fastapi import APIRouter

from app.api.advertising_router import router as advertising_router
from app.api.catalog_router import router as catalog_router
from app.api.commerce_reporting_router import router as commerce_reporting_router
from app.api.commerce_router import router as commerce_router
from app.api.commissioning_router import router as commissioning_router
from app.api.content_block_router import router as content_block_router
from app.api.content_page_router import router as content_page_router
from app.api.customer_admin_router import router as customer_admin_router
from app.api.direct_commerce_router import router as direct_commerce_router
from app.api.direct_excel_router import router as direct_excel_router
from app.api.distribution_router import router as distribution_router
from app.api.lifecycle_router import router as lifecycle_router
from app.api.member_engagement_router import router as member_engagement_router
from app.api.membership_router import router as membership_router
from app.api.transaction_router import router as transaction_router
from app.api.web_auth_router import router as web_auth_router
from app.api.wechat_pay_router import router as wechat_pay_router
from app.domains.admin.auth_router import router as admin_auth_router
from app.domains.admin.management_router import router as admin_management_router
from app.domains.assets.router import router as assets_router
from app.domains.auth.router import router as auth_router
from app.domains.settings.router import admin_router as admin_settings_router
from app.domains.settings.router import public_router as public_settings_router
from app.domains.system.router import router as system_router
from app.domains.users.router import router as users_router

api_router = APIRouter()
api_router.include_router(advertising_router)
api_router.include_router(content_block_router)
api_router.include_router(content_page_router)
api_router.include_router(direct_commerce_router)
api_router.include_router(direct_excel_router)
api_router.include_router(member_engagement_router)
api_router.include_router(customer_admin_router)
api_router.include_router(catalog_router)
api_router.include_router(commerce_reporting_router)
api_router.include_router(commerce_router)
api_router.include_router(commissioning_router)
api_router.include_router(distribution_router)
api_router.include_router(transaction_router)
api_router.include_router(lifecycle_router)
api_router.include_router(wechat_pay_router)
api_router.include_router(membership_router)
api_router.include_router(auth_router)
api_router.include_router(web_auth_router)
api_router.include_router(assets_router)
api_router.include_router(users_router)
api_router.include_router(admin_auth_router)
api_router.include_router(admin_management_router)
api_router.include_router(admin_settings_router)
api_router.include_router(public_settings_router)
api_router.include_router(system_router)
