"""API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1.endpoints.analytics import router as analytics_router
from app.api.v1.endpoints.auction import router as auction_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.identity import router as identity_router
from app.api.v1.endpoints.ingestion import router as ingestion_router
from app.api.v1.endpoints.ml import router as ml_router
from app.api.v1.endpoints.security import router as security_router
from app.api.v1.endpoints.system import router as system_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(auth_router)
api_v1_router.include_router(security_router)
api_v1_router.include_router(system_router)
api_v1_router.include_router(ingestion_router)
api_v1_router.include_router(identity_router)
api_v1_router.include_router(analytics_router)
api_v1_router.include_router(ml_router)
api_v1_router.include_router(auction_router)
