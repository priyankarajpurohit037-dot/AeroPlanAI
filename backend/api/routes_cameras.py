"""
AeroPlan-Agent :: Camera Management & Live Stream Endpoints
"""
import io
import cv2
from typing import List, Dict, Any
from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel

from backend.models.schemas import CameraCreate, CameraOut, CameraUpdate
from backend.services.camera_service import camera_service
from backend.core.database import get_db_session
from backend.models.db_models import Camera

router = APIRouter(prefix="/api/cameras", tags=["cameras"])


@router.get("", response_model=List[Dict[str, Any]])
def list_cameras():
    """Returns list of registered CCTV / webcam / stream sources with live operational status."""
    return camera_service.list_cameras()


@router.post("", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
def register_camera(payload: CameraCreate):
    """Registers a new camera or video stream source."""
    data = payload.model_dump()
    cam = camera_service.register_camera(data)
    if not cam:
        raise HTTPException(status_code=500, detail="Failed to register camera.")
    return cam


@router.get("/{camera_id}", response_model=Dict[str, Any])
def get_camera(camera_id: str):
    """Retrieves metadata and status for a specific camera."""
    cam = camera_service.get_camera(camera_id)
    if not cam:
        raise HTTPException(status_code=404, detail=f"Camera '{camera_id}' not found.")
    return cam


@router.post("/{camera_id}/start")
def start_camera(camera_id: str):
    """Starts background ingestion worker for the camera."""
    ok = camera_service.start_camera(camera_id)
    if not ok:
        raise HTTPException(status_code=400, detail=f"Unable to start camera '{camera_id}'.")
    return {"status": "started", "camera_id": camera_id}


@router.post("/{camera_id}/stop")
def stop_camera(camera_id: str):
    """Stops background ingestion worker for the camera."""
    ok = camera_service.stop_camera(camera_id)
    if not ok:
        raise HTTPException(status_code=400, detail=f"Unable to stop camera '{camera_id}'.")
    return {"status": "stopped", "camera_id": camera_id}


@router.post("/{camera_id}/restart")
def restart_camera(camera_id: str):
    """Restarts background ingestion worker for the camera."""
    ok = camera_service.restart_camera(camera_id)
    if not ok:
        raise HTTPException(status_code=400, detail=f"Unable to restart camera '{camera_id}'.")
    return {"status": "restarted", "camera_id": camera_id}


@router.get("/{camera_id}/frame")
def get_camera_frame(camera_id: str):
    """
    Returns the latest captured frame as JPEG binary.
    If camera worker is not yet started, automatically begins ingestion.
    """
    success, frame, ts, err = camera_service.get_latest_frame(camera_id)
    if not success or frame is None:
        raise HTTPException(status_code=503, detail=f"Frame unavailable: {err}")

    # Encode to JPEG
    ret, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ret:
        raise HTTPException(status_code=500, detail="Failed to encode frame as JPEG.")

    headers = {
        "Cache-Control": "no-cache, no-store, must-revalidate",
        "Pragma": "no-cache",
        "Expires": "0",
        "X-Camera-Timestamp": ts.isoformat() if ts else "",
    }
    return Response(content=jpeg.tobytes(), media_type="image/jpeg", headers=headers)


@router.delete("/{camera_id}")
def delete_camera(camera_id: str):
    """Removes a camera registration and terminates its background worker."""
    camera_service.stop_camera(camera_id)
    with get_db_session() as db:
        cam = db.query(Camera).filter(Camera.id == camera_id).first()
        if not cam:
            raise HTTPException(status_code=404, detail="Camera not found.")
        db.delete(cam)
        db.commit()
    return {"status": "deleted", "camera_id": camera_id}

