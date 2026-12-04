from fastapi import APIRouter, Depends

from app.auth import get_current_user
from app.dependencies import get_device_service
from app.models import DeviceAnalytics
from app.services.device_service import DeviceService


router = APIRouter(
	prefix="/analytics",
	tags=["analytics"],
	dependencies=[Depends(get_current_user)],
)


@router.get("/devices", response_model=DeviceAnalytics)
def get_device_analytics(
	service: DeviceService = Depends(get_device_service),
) -> DeviceAnalytics:
	return service.get_device_analytics()