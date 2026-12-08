"""Central router that includes all v1 API modules."""
from fastapi import APIRouter
from app.api.v1.endpoints import (
    auth, passengers, captains, admin, cities, zones,
    rides, fare, financial, support, notifications, maps, locations, site_settings, vehicle_categories,
    rental_public, rental_provider, rental_admin, ws
)

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(passengers.router, prefix="/passengers", tags=["Passengers"])
api_router.include_router(captains.router, prefix="/captains", tags=["Captains"])
api_router.include_router(admin.router, prefix="/admin", tags=["Admin"])
api_router.include_router(rental_admin.router, prefix="/admin/rentals", tags=["Admin Rent a Car"])
api_router.include_router(rental_public.router, prefix="/rentals", tags=["Rent a Car"])
api_router.include_router(rental_provider.router, prefix="/provider", tags=["Car Rental Provider"])
api_router.include_router(cities.router, prefix="/cities", tags=["Cities"])
api_router.include_router(zones.router, prefix="/zones", tags=["Zones"])
api_router.include_router(rides.router, prefix="/rides", tags=["Rides"])
api_router.include_router(fare.router, prefix="/fare", tags=["Fare"])
api_router.include_router(vehicle_categories.router, prefix="/vehicle-categories", tags=["Vehicle Categories"])
api_router.include_router(financial.router, prefix="/financial", tags=["Financial"])
api_router.include_router(support.router, prefix="/support", tags=["Support"])
api_router.include_router(notifications.router, prefix="/notifications", tags=["Notifications"])
api_router.include_router(maps.router, prefix="/maps", tags=["Maps"])
api_router.include_router(locations.locations_router, prefix="/locations", tags=["Locations"])
api_router.include_router(locations.routes_router, prefix="/routes", tags=["Routes"])
api_router.include_router(site_settings.router, prefix="/public", tags=["Site & Analytics"])
api_router.include_router(ws.router, tags=["WebSocket"])
