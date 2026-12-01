
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.satellite.model import Farm, SatelliteScan


def get_farm_scans(db: Session, farm_id: int) -> list[SatelliteScan]:
    return (
        db.query(SatelliteScan)
        .filter(SatelliteScan.farm_id == farm_id)
        .order_by(SatelliteScan.created_at.desc())
        .all()
    )


def get_user_farms(db: Session, user_id: int) -> list[Farm]:
    return (
        db.query(Farm)
        .filter(Farm.user_id == user_id)
        .order_by(Farm.created_at.desc())
        .all()
    )


def get_user_farm(db: Session, farm_id: int, user_id: int) -> Farm:
    farm = (
        db.query(Farm)
        .filter(
            Farm.id == farm_id,
            Farm.user_id == user_id,
        )
        .first()
    )

    if not farm:
        raise HTTPException(
            status_code=404,
            detail="Farm not found",
        )

    return farm


def create_farm(db: Session, user_id: int, farm_name: str, boundary: dict) -> Farm:
    farm = Farm(
        user_id=user_id,
        farm_name=farm_name,
        boundary=boundary,
    )

    db.add(farm)
    db.commit()
    db.refresh(farm)

    return farm


def update_farm(
    db: Session,
    farm: Farm,
    farm_name: str | None = None,
    boundary: dict | None = None,
) -> Farm:
    if farm_name is not None:
        farm.farm_name = farm_name

    if boundary is not None:
        farm.boundary = boundary

    db.commit()
    db.refresh(farm)

    return farm


def delete_farm(db: Session, farm: Farm) -> None:
    db.query(SatelliteScan).filter(
        SatelliteScan.farm_id == farm.id
    ).delete(synchronize_session=False)
    db.delete(farm)
    db.commit()
