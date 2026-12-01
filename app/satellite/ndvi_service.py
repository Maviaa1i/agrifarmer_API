import httpx

from app.satellite.config import (
    STATISTICS_URL,
    PROCESS_URL
)

from app.satellite.copernicus_service import get_access_token


NDVI_EVALSCRIPT = """
//VERSION=3

function setup() {
    return {
        input: [{
            bands: [
                "B04",
                "B08",
                "SCL",
                "dataMask"
            ]
        }],

        output: [
            {
                id: "data",
                bands: 1,
                sampleType: "FLOAT32"
            },
            {
                id: "dataMask",
                bands: 1
            }
        ]
    };
}

function evaluatePixel(samples) {

    let red = samples.B04;
    let nir = samples.B08;

    let denominator = nir + red;

    let invalidClasses = [
        0, 1, 3, 6, 7, 8, 9, 10, 11
    ];

    let validPixel = samples.dataMask;

    if (invalidClasses.includes(samples.SCL)) {
        validPixel = 0;
    }

    if (denominator === 0) {
        validPixel = 0;
        return {
            data: [0],
            dataMask: [0]
        };
    }

    let ndvi = (nir - red) / denominator;

    return {
        data: [ndvi],
        dataMask: [validPixel]
    };
}
"""


async def calculate_ndvi_statistics(
    boundary,
    start_date,
    end_date
):

    token = await get_access_token()

    request_body = {

        "input": {

            "bounds": {
                "geometry": boundary,
                "properties": {
                    "crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
                }
            },

            "data": [
                {
                    "type": "sentinel-2-l2a",

                    "dataFilter": {
                        "mosaickingOrder": "leastCC"
                    }
                }
            ]
        },

        "aggregation": {

            "timeRange": {
                "from": f"{start_date}T00:00:00Z",
                "to": f"{end_date}T00:00:00Z"
            },

            "aggregationInterval": {
                "of": "P1D"
            },

            "evalscript": NDVI_EVALSCRIPT,

            "resx": 10,
            "resy": 10
        }
    }

    async with httpx.AsyncClient(timeout=120) as client:

        response = await client.post(
            STATISTICS_URL,
            json=request_body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
        )

        response.raise_for_status()

        return response.json()


def get_latest_valid_result(response_data):

    results = response_data.get("data", [])

    for item in reversed(results):

        stats = (
            item.get("outputs", {})
            .get("data", {})
            .get("bands", {})
            .get("B0", {})
            .get("stats", {})
        )

        if stats.get("sampleCount", 0) > 0:

            return {
                "interval": item.get("interval", {}),

                "mean": stats.get("mean"),

                "min": stats.get("min"),

                "max": stats.get("max"),

                "sample_count": stats.get("sampleCount"),

                "no_data_count": stats.get("noDataCount", 0)
            }

    return None


def get_vegetation_status(ndvi):

    if ndvi is None:
        return "No Data"

    if ndvi < 0:
        return "Non Vegetation"

    elif ndvi < 0.2:
        return "Very Low Vegetation"

    elif ndvi < 0.4:
        return "Low Vegetation"

    elif ndvi < 0.6:
        return "Moderate Vegetation"

    elif ndvi < 0.8:
        return "Healthy Vegetation"

    return "Dense Vegetation"

NDVI_IMAGE_EVALSCRIPT = """
//VERSION=3

function setup() {
    return {
        input: [{
            bands: ["B04", "B08", "SCL", "dataMask"]
        }],
        output: {
            bands: 4,
            sampleType: "UINT8"
        }
    };
}

function evaluatePixel(samples) {

    let red = samples.B04;
    let nir = samples.B08;

    let denominator = nir + red;

    let invalidClasses = [
        0, 1, 3, 6, 7, 8, 9, 10, 11
    ];

    if (
        samples.dataMask === 0 ||
        invalidClasses.includes(samples.SCL) ||
        denominator === 0
    ) {
        return [0, 0, 0, 0];
    }

    let ndvi = (nir - red) / denominator;

    if (ndvi < 0.2) {
        return [185, 28, 28, 255];
    }

    if (ndvi < 0.4) {
        return [234, 88, 12, 255];
    }

    if (ndvi < 0.6) {
        return [234, 179, 8, 255];
    }

    if (ndvi < 0.8) {
        return [101, 163, 13, 255];
    }

    return [22, 101, 52, 255];
}
"""


async def generate_ndvi_image(
    boundary,
    start_date,
    end_date,
    width=512,
    height=512
):

    token = await get_access_token()

    request_body = {

        "input": {

            "bounds": {
                "geometry": boundary,
                "properties": {
                    "crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
                }
            },

            "data": [
                {
                    "type": "sentinel-2-l2a",

                    "dataFilter": {
                        "timeRange": {
                            "from": f"{start_date}T00:00:00Z",
                            "to": f"{end_date}T00:00:00Z"
                        },

                        "mosaickingOrder": "leastCC"
                    }
                }
            ]
        },

        "output": {
            "width": width,
            "height": height,
            "responses": [
                {
                    "identifier": "default",
                    "format": {
                        "type": "image/png"
                    }
                }
            ]
        },

        "evalscript": NDVI_IMAGE_EVALSCRIPT
    }

    async with httpx.AsyncClient(timeout=120) as client:

        response = await client.post(
            PROCESS_URL,
            json=request_body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
        )

        response.raise_for_status()

        return response.content