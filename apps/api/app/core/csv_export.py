"""Exportação CSV no formato que o Excel em pt-BR abre direto: `;` como separador,
UTF-8 com BOM (acentos corretos) e números com vírgula decimal."""

import csv
import io
from collections.abc import Iterable, Sequence
from datetime import date, datetime
from typing import Any

from fastapi.responses import Response

from app.core.clock import business_tz


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "sim" if value else "não"
    if isinstance(value, datetime):
        return value.astimezone(business_tz()).strftime("%d/%m/%Y %H:%M")
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, float):
        return f"{value:.2f}".replace(".", ",")
    if isinstance(value, list):
        return ", ".join(_cell(v) for v in value)
    text = str(value)
    # Evita "injeção de fórmula" ao abrir no Excel (=HYPERLINK(...), +, -, @).
    if text[:1] in ("=", "+", "-", "@") and not text[1:2].isdigit():
        text = "'" + text
    return text


def csv_response(filename: str, header: Sequence[str], rows: Iterable[Sequence[Any]]) -> Response:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow([_cell(v) for v in row])
    return Response(
        content="﻿" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
