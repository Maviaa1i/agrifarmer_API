from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.auth import get_current_user
from app.satellite.model import Farm, SatelliteScan, FarmBoundaryHistory
from app.satellite.schemas import FarmCreate, FarmUpdate, NDVIScanRequest
from app.satellite.ndvi_service import (
    calculate_ndvi_statistics,
    get_latest_valid_result,
    get_vegetation_status,
    generate_ndvi_image,
)

router = APIRouter(prefix="/satellite", tags=["Satellite NDVI"])


@router.get("/test-connection")
def test_satellite_connection(
    current_user: User = Depends(get_current_user),
):
    return {
        "success": True,
        "message": "Satellite API connection is working",
        "user_id": current_user.id,
    }


def get_user_farm(db: Session, farm_id: int, user_id: int) -> Farm:
    farm = (
        db.query(Farm)
        .filter(Farm.id == farm_id, Farm.user_id == user_id)
        .first()
    )
    if not farm:
        raise HTTPException(status_code=404, detail="Farm not found")
    return farm


def _farm_payload(farm: Farm) -> dict:
    return {
        "id": farm.id,
        "user_id": farm.user_id,
        "farm_name": farm.farm_name,
        "boundary": farm.boundary,
        "created_at": farm.created_at,
        "updated_at": farm.updated_at,
    }


def _scan_payload(scan: SatelliteScan) -> dict:
    return {
        "id": scan.id,
        "farm_id": scan.farm_id,
        "status": scan.status,
        "satellite": scan.satellite,
        "acquisition_date": scan.acquisition_date,
        "cloud_coverage": scan.cloud_coverage,
        "average_ndvi": scan.average_ndvi,
        "minimum_ndvi": scan.minimum_ndvi,
        "maximum_ndvi": scan.maximum_ndvi,
        "image_url": scan.image_url,
        "error_message": scan.error_message,
        "created_at": scan.created_at,
    }


@router.post("/farms", status_code=status.HTTP_201_CREATED)
def create_farm(
    payload: FarmCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    farm = Farm(
        user_id=current_user.id,
        farm_name=payload.farm_name,
        boundary=payload.boundary,
    )
    db.add(farm)
    db.flush()

    # Version 1 records the original saved boundary.
    db.add(FarmBoundaryHistory(
        farm_id=farm.id,
        version=1,
        boundary=payload.boundary,
    ))
    db.commit()
    db.refresh(farm)
    return {"success": True, "farm": _farm_payload(farm)}


@router.get("/farms")
def list_farms(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    farms = (
        db.query(Farm)
        .filter(Farm.user_id == current_user.id)
        .order_by(Farm.updated_at.desc(), Farm.created_at.desc())
        .all()
    )
    return {
        "success": True,
        "total_farms": len(farms),
        "farms": [_farm_payload(farm) for farm in farms],
    }


@router.get("/farms/{farm_id}")
def get_farm(
    farm_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    farm = get_user_farm(db, farm_id, current_user.id)
    return {"success": True, "farm": _farm_payload(farm)}


@router.put("/farms/{farm_id}")
def edit_farm(
    farm_id: int,
    payload: FarmUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    farm = get_user_farm(db, farm_id, current_user.id)

    if payload.farm_name is not None:
        farm.farm_name = payload.farm_name

    if payload.boundary is not None and payload.boundary != farm.boundary:
        latest_version = (
            db.query(FarmBoundaryHistory.version)
            .filter(FarmBoundaryHistory.farm_id == farm.id)
            .order_by(FarmBoundaryHistory.version.desc())
            .first()
        )
        next_version = (latest_version[0] if latest_version else 0) + 1
        db.add(FarmBoundaryHistory(
            farm_id=farm.id,
            version=next_version,
            boundary=payload.boundary,
        ))
        farm.boundary = payload.boundary

    farm.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(farm)
    return {"success": True, "farm": _farm_payload(farm)}


@router.delete("/farms/{farm_id}")
def remove_farm(
    farm_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    farm = get_user_farm(db, farm_id, current_user.id)
    db.query(SatelliteScan).filter(SatelliteScan.farm_id == farm.id).delete(
        synchronize_session=False
    )
    db.query(FarmBoundaryHistory).filter(
        FarmBoundaryHistory.farm_id == farm.id
    ).delete(synchronize_session=False)
    db.delete(farm)
    db.commit()
    return {"success": True, "message": "Farm deleted successfully", "farm_id": farm_id}


@router.get("/farms/{farm_id}/boundary-history")
def get_boundary_history(
    farm_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    farm = get_user_farm(db, farm_id, current_user.id)
    versions = (
        db.query(FarmBoundaryHistory)
        .filter(FarmBoundaryHistory.farm_id == farm.id)
        .order_by(FarmBoundaryHistory.version.desc())
        .all()
    )
    return {
        "success": True,
        "farm_id": farm.id,
        "total_versions": len(versions),
        "history": [
            {
                "id": item.id,
                "farm_id": item.farm_id,
                "version": item.version,
                "boundary": item.boundary,
                "created_at": item.created_at,
            }
            for item in versions
        ],
    }


@router.get("/farms/{farm_id}/boundary-history/{history_id}")
def get_boundary_version(
    farm_id: int,
    history_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    farm = get_user_farm(db, farm_id, current_user.id)
    item = (
        db.query(FarmBoundaryHistory)
        .filter(
            FarmBoundaryHistory.farm_id == farm.id,
            FarmBoundaryHistory.id == history_id,
        )
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Boundary version not found")
    return {
        "success": True,
        "history": {
            "id": item.id,
            "farm_id": item.farm_id,
            "version": item.version,
            "boundary": item.boundary,
            "created_at": item.created_at,
        },
    }


@router.post("/farms/{farm_id}/scan")
async def scan_farm_ndvi(
    farm_id: int,
    request: NDVIScanRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    farm = get_user_farm(db, farm_id, current_user.id)
    if not farm.boundary:
        raise HTTPException(status_code=400, detail="Farm boundary is missing")

    api_end_date = request.end_date + timedelta(days=1)
    scan = SatelliteScan(farm_id=farm.id, status="processing", satellite="Sentinel-2")
    db.add(scan)
    db.commit()
    db.refresh(scan)

    try:
        satellite_response = await calculate_ndvi_statistics(
            boundary=farm.boundary,
            start_date=request.start_date.isoformat(),
            end_date=api_end_date.isoformat(),
        )
        result = get_latest_valid_result(satellite_response)
        if not result:
            scan.status = "failed"
            scan.error_message = "No valid satellite data found for this date range"
            db.commit()
            raise HTTPException(
                status_code=422,
                detail="No valid satellite imagery available for this farm and date range",
            )

        scan.average_ndvi = result["mean"]
        scan.minimum_ndvi = result["min"]
        scan.maximum_ndvi = result["max"]

        acquired = result.get("interval", {}).get("from")
        if acquired:
            # SQLAlchemy DateTime columns must receive datetime values, not strings.
            scan.acquisition_date = datetime.fromisoformat(
                acquired.replace("Z", "+00:00")
            )

        scan.status = "completed"
        db.commit()
        db.refresh(scan)

        return {
            "success": True,
            "message": "NDVI scan completed successfully",
            "farm": {"id": farm.id, "name": farm.farm_name},
            "scan": _scan_payload(scan),
            "ndvi": {
                "average": scan.average_ndvi,
                "minimum": scan.minimum_ndvi,
                "maximum": scan.maximum_ndvi,
                "vegetation_status": get_vegetation_status(scan.average_ndvi),
            },
            "pixels": {
                "valid": result["sample_count"],
                "excluded": result["no_data_count"],
            },
        }
    except HTTPException:
        raise
    except Exception as error:
        scan.status = "failed"
        scan.error_message = str(error)
        db.commit()
        raise HTTPException(
            status_code=502,
            detail=f"Satellite processing failed: {str(error)}",
        )


@router.get("/farms/{farm_id}/ndvi-map")
async def get_farm_ndvi_map(
    farm_id: int,
    start_date: str,
    end_date: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    farm = get_user_farm(db, farm_id, current_user.id)
    try:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD")

    if start > end or (end - start).days > 60:
        raise HTTPException(status_code=400, detail="Invalid date range")

    try:
        image_bytes = await generate_ndvi_image(
            boundary=farm.boundary,
            start_date=start.isoformat(),
            end_date=(end + timedelta(days=1)).isoformat(),
        )
        return Response(
            content=image_bytes,
            media_type="image/png",
            headers={"Cache-Control": "no-store"},
        )
    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=f"NDVI image generation failed: {str(error)}",
        )


@router.get("/farms/{farm_id}/health")
def get_farm_vegetation_health(
    farm_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    farm = get_user_farm(db, farm_id, current_user.id)
    scan = (
        db.query(SatelliteScan)
        .filter(
            SatelliteScan.farm_id == farm.id,
            SatelliteScan.status == "completed",
        )
        .order_by(SatelliteScan.created_at.desc())
        .first()
    )
    if not scan:
        return {
            "success": True,
            "message": "No NDVI scan available",
            "farm_id": farm.id,
            "vegetation_status": "No Data",
            "ndvi": None,
        }

    return {
        "success": True,
        "farm_id": farm.id,
        "farm_name": farm.farm_name,
        "vegetation_status": get_vegetation_status(scan.average_ndvi),
        "ndvi": {
            "average": scan.average_ndvi,
            "minimum": scan.minimum_ndvi,
            "maximum": scan.maximum_ndvi,
        },
        "last_scan": {
            "id": scan.id,
            "date": scan.acquisition_date,
            "status": scan.status,
        },
    }


@router.get("/farms/{farm_id}/scans")
def get_farm_scan_history(
    farm_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    farm = get_user_farm(db, farm_id, current_user.id)
    scans = (
        db.query(SatelliteScan)
        .filter(SatelliteScan.farm_id == farm.id)
        .order_by(SatelliteScan.created_at.desc())
        .all()
    )
    return {
        "success": True,
        "farm_id": farm.id,
        "total_scans": len(scans),
        "scans": [_scan_payload(scan) for scan in scans],
    }


@router.get("/scans")
def get_all_user_scans(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(SatelliteScan, Farm.farm_name)
        .join(Farm, Farm.id == SatelliteScan.farm_id)
        .filter(Farm.user_id == current_user.id)
        .order_by(SatelliteScan.created_at.desc())
        .all()
    )
    return {
        "success": True,
        "total_scans": len(rows),
        "scans": [
            {**_scan_payload(scan), "farm_name": farm_name}
            for scan, farm_name in rows
        ],
    }


@router.get("/scans/{scan_id}")
def get_scan_details(
    scan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = (
        db.query(SatelliteScan, Farm.farm_name)
        .join(Farm, Farm.id == SatelliteScan.farm_id)
        .filter(
            SatelliteScan.id == scan_id,
            Farm.user_id == current_user.id,
        )
        .first()
    )
    if not result:
        raise HTTPException(status_code=404, detail="Satellite scan not found")
    scan, farm_name = result
    return {
        "success": True,
        "scan": {**_scan_payload(scan), "farm_name": farm_name},
        "vegetation_status": get_vegetation_status(scan.average_ndvi),
    }
