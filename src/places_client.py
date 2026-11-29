from __future__ import annotations

import json
import time
from typing import Iterator, Optional

import requests


PLACES_ENDPOINT = "https://places.googleapis.com/v1/places:searchText"

FIELD_MASK = ",".join([
    "places.id",
    "places.displayName",
    "places.formattedAddress",
    "places.internationalPhoneNumber",
    "places.nationalPhoneNumber",
    "places.websiteUri",
    "places.rating",
    "places.userRatingCount",
    "places.location",
    "places.types",
    "places.primaryType",
    "places.businessStatus",
    "nextPageToken",
])


class PlacesClient:
    def __init__(
        self,
        api_key: str,
        *,
        page_size: int = 20,
        max_pages_per_job: int = 3,
        sleep_between_pages: float = 2.0,
    ) -> None:
        self.api_key = api_key
        self.page_size = page_size
        self.max_pages_per_job = max_pages_per_job
        self.sleep_between_pages = sleep_between_pages

    def search(
        self,
        query: str,
        lat: float,
        lng: float,
        radius: int,
        *,
        page_token: Optional[str] = None,
        max_retries: int = 3,
    ) -> dict:
        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self.api_key,
            "X-Goog-FieldMask": FIELD_MASK,
        }
        body = {
            "textQuery": query,
            "pageSize": self.page_size,
            "locationBias": {
                "circle": {
                    "center": {"latitude": lat, "longitude": lng},
                    "radius": radius,
                }
            },
        }
        if page_token:
            body["pageToken"] = page_token

        for attempt in range(max_retries):
            resp = requests.post(
                PLACES_ENDPOINT,
                headers=headers,
                data=json.dumps(body),
                timeout=30,
            )
            if resp.status_code == 200:
                return resp.json()
            if 400 <= resp.status_code < 500:
                raise RuntimeError(f"{resp.status_code} {resp.text[:300]}")
            time.sleep(2 ** attempt)
        raise RuntimeError(
            f"Failed after {max_retries} retries; last status {resp.status_code}"
        )

    def fetch_all_pages(
        self, query: str, lat: float, lng: float, radius: int
    ) -> Iterator[tuple[int, list[dict], dict]]:
        page_token: Optional[str] = None
        for page_num in range(1, self.max_pages_per_job + 1):
            data = self.search(query, lat, lng, radius, page_token=page_token)
            places = data.get("places", [])
            yield page_num, places, data
            page_token = data.get("nextPageToken")
            if not page_token:
                break
            time.sleep(self.sleep_between_pages)
