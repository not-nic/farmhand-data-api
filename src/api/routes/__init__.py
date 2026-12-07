"""
Module for the FastAPI routes and the routers
each set of routes should be appended too.
"""

from fastapi import APIRouter

from src.api.routes import (
    asset_routes,
    crop_routes,
    data_routes,
    map_routes,
    scrape_routes,
    stat_routes,
    vehicle_routes,
)

api_router = APIRouter()
api_router.include_router(scrape_routes.router)
api_router.include_router(map_routes.router)
api_router.include_router(data_routes.router)
api_router.include_router(stat_routes.router)
api_router.include_router(asset_routes.router)
api_router.include_router(vehicle_routes.router)
api_router.include_router(crop_routes.router)
