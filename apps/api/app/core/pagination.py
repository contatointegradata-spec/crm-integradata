"""Paginação por cursor (keyset).

Em vez de "página 37" (OFFSET, que fica lento e pula/duplica itens quando a lista muda),
o cliente recebe um `next_cursor` opaco com o valor da última linha vista. A próxima
página pede "itens depois deste valor". O `id` entra como desempate, porque vários
registros podem ter o mesmo nome ou a mesma data.
"""

import base64
import json
import uuid
from datetime import datetime
from typing import Any, TypeVar

from pydantic import BaseModel
from sqlalchemy import Select, and_, or_
from sqlalchemy.orm import InstrumentedAttribute

from app.core.errors import AppError

T = TypeVar("T")


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None = None


def _encode(value: Any, row_id: uuid.UUID) -> str:
    if isinstance(value, datetime):
        payload = {"t": "dt", "v": value.isoformat(), "id": str(row_id)}
    else:
        payload = {"t": "s", "v": value, "id": str(row_id)}
    return base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")


def _decode(cursor: str) -> tuple[Any, uuid.UUID]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded))
        value = datetime.fromisoformat(payload["v"]) if payload["t"] == "dt" else payload["v"]
        return value, uuid.UUID(payload["id"])
    except (ValueError, KeyError, TypeError) as exc:
        raise AppError(400, "invalid_cursor", "Cursor de paginação inválido.") from exc


def paginate(
    stmt: Select[Any],
    *,
    sort_col: InstrumentedAttribute[Any],
    id_col: InstrumentedAttribute[Any],
    descending: bool,
    cursor: str | None,
    limit: int,
) -> Select[Any]:
    """Ordena, filtra "depois do cursor" e limita (pede 1 a mais para saber se há próxima)."""
    if cursor:
        value, last_id = _decode(cursor)
        if descending:
            stmt = stmt.where(or_(sort_col < value, and_(sort_col == value, id_col < last_id)))
        else:
            stmt = stmt.where(or_(sort_col > value, and_(sort_col == value, id_col > last_id)))
    order = (sort_col.desc(), id_col.desc()) if descending else (sort_col.asc(), id_col.asc())
    return stmt.order_by(*order).limit(limit + 1)


def build_page(rows: list[Any], *, limit: int, sort_attr: str) -> tuple[list[Any], str | None]:
    """Corta a linha extra e monta o cursor da próxima página a partir da última linha."""
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = _encode(getattr(rows[-1], sort_attr), rows[-1].id) if has_more else None
    return rows, next_cursor
