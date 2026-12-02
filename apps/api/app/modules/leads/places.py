"""Google Places API (New) — Text Search.

POST https://places.googleapis.com/v1/places:searchText com `X-Goog-Api-Key` e `X-Goog-FieldMask`
(só os campos usados: o Google cobra pelo grupo de campos pedido). Até 20 por página, com
`nextPageToken` para as seguintes.
"""

from typing import Any

import httpx

from app.core.config import get_settings
from app.core.errors import AppError

URL = "https://places.googleapis.com/v1/places:searchText"
FIELD_MASK = ",".join(
    [
        "places.id",
        "places.displayName",
        "places.formattedAddress",
        "places.addressComponents",
        "places.nationalPhoneNumber",
        "places.internationalPhoneNumber",
        "places.websiteUri",
        "places.rating",
        "places.userRatingCount",
        "places.googleMapsUri",
        "places.types",
        "places.businessStatus",
        "nextPageToken",
    ]
)
PAGE_SIZE = 20


async def text_search(
    query: str, limit: int, *, transport: httpx.AsyncBaseTransport | None = None
) -> tuple[list[dict[str, Any]], int]:
    """Devolve (lugares, número de chamadas feitas)."""
    key = get_settings().google_places_api_key
    if not key:
        raise AppError(
            409, "places_not_configured", "Configure a GOOGLE_PLACES_API_KEY no servidor."
        )
    headers = {"X-Goog-Api-Key": key, "X-Goog-FieldMask": FIELD_MASK}
    places: list[dict[str, Any]] = []
    calls, token = 0, None
    async with httpx.AsyncClient(timeout=20, transport=transport) as client:
        while len(places) < limit and calls < 3:  # no máximo 60 resultados por busca
            body: dict[str, Any] = {
                "textQuery": query,
                "languageCode": "pt-BR",
                "regionCode": "BR",
                "pageSize": PAGE_SIZE,
            }
            if token:
                body["pageToken"] = token
            try:
                res = await client.post(URL, json=body, headers=headers)
            except httpx.HTTPError as exc:
                raise AppError(502, "places_unreachable", "Google Places fora do ar.") from exc
            calls += 1
            if res.status_code >= 400:
                message = (res.json().get("error") or {}).get("message", res.text[:200])
                raise AppError(502, "places_error", f"Google Places: {message}")
            data = res.json()
            places.extend(
                p for p in data.get("places", []) if p.get("businessStatus") != "CLOSED_PERMANENTLY"
            )
            token = data.get("nextPageToken")
            if not token:
                break
    return places[:limit], calls
