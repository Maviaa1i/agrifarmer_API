
from datetime import datetime
from typing import Optional, Literal

from pydantic import BaseModel, Field, field_validator
from shapely.geometry import shape


def validate_geojson(value: dict):

    if not isinstance(value, dict):
        raise ValueError("Boundary must be a GeoJSON object")

    if value.get("type") not in ["Polygon", "MultiPolygon"]:
        raise ValueError("Only Polygon and MultiPolygon are supported")

    try:
        geometry = shape(value)

        if geometry.is_empty:
            raise ValueError("Boundary cannot be empty")

        if not geometry.is_valid:
            raise ValueError("Invalid polygon geometry")

        if geometry.area <= 0:
            raise ValueError("Polygon area must be greater than zero")

        min_x, min_y, max_x, max_y = geometry.bounds

        if (
            min_x < -180 or max_x > 180
            or min_y < -90 or max_y > 90
        ):
            raise ValueError("Coordinates must use WGS84 longitude/latitude")

        return value

    except (TypeError, ValueError, KeyError) as e:
        raise ValueError(f"Invalid GeoJSON: {str(e)}")


class FarmCreate(BaseModel):

    farm_name: str = Field(min_length=1, max_length=100)

    boundary: dict

    @field_validator("farm_name")
    @classmethod
    def validate_name(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Farm name cannot be empty")

        return value

    @field_validator("boundary")
    @classmethod
    def validate_boundary(cls, value):
        return validate_geojson(value)


class FarmUpdate(BaseModel):

    farm_name: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=100,
    )

    boundary: Optional[dict] = None

    @field_validator("farm_name")
    @classmethod
    def validate_name(cls, value):
        if value is not None:
            value = value.strip()

            if not value:
                raise ValueError("Farm name cannot be empty")

        return value

    @field_validator("boundary")
    @classmethod
    def validate_boundary(cls, value):
        if value is not None:
            return validate_geojson(value)

        return value


class FarmOut(BaseModel):

    id: int
    user_id: int
    farm_name: str
    boundary: dict
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ScanOut(BaseModel):

    id: int
    farm_id: int
    status: Literal["pending", "processing", "completed", "failed"]
    satellite: str

    acquisition_date: Optional[datetime] = None
    cloud_coverage: Optional[float] = None

    average_ndvi: Optional[float] = None
    minimum_ndvi: Optional[float] = None
    maximum_ndvi: Optional[float] = None

    image_url: Optional[str] = None
    error_message: Optional[str] = None

    created_at: datetime

    model_config = {"from_attributes": True}





    
from datetime import date

from pydantic import BaseModel, model_validator


class NDVIScanRequest(BaseModel):

    start_date: date
    end_date: date

    @model_validator(mode="after")
    def validate_dates(self):

        if self.start_date > self.end_date:
            raise ValueError(
                "Start date cannot be after end date"
            )

        if (self.end_date - self.start_date).days > 60:
            raise ValueError(
                "Maximum scan range is 60 days"
            )

        return self