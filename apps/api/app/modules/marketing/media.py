"""Imagens do CRM para publicações e anúncios.

Toda imagem é validada com o Pillow, convertida para JPEG (o Instagram só aceita JPEG),
reduzida para no máximo 2048 px no lado maior (sem perder qualidade visível) e gravada em
`MEDIA_DIR`. A URL pública usa um token aleatório: a Meta precisa baixar a imagem dela.
"""

import io
import uuid
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import generate_token
from app.modules.marketing.models import MediaAsset

MAX_SIDE = 2048
# O Instagram aceita proporções de 4:5 (retrato) a 1.91:1 (paisagem) no feed.
IG_MIN_RATIO, IG_MAX_RATIO = 0.8, 1.91


def media_dir() -> Path:
    path = Path(get_settings().media_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def public_url(asset: MediaAsset) -> str:
    return get_settings().public_url.rstrip("/") + f"/api/v1/media/{asset.token}.jpg"


def file_path(asset: MediaAsset) -> Path:
    return media_dir() / f"{asset.token}.jpg"


def to_jpeg(data: bytes) -> tuple[bytes, int, int]:
    try:
        with Image.open(io.BytesIO(data)) as source:
            source.load()
            img: Image.Image = ImageOps.exif_transpose(source)  # respeita a rotação da câmera
            if img.mode not in ("RGB", "L"):
                background = Image.new("RGB", img.size, "white")  # PNG transparente → fundo branco
                rgba = img.convert("RGBA")
                background.paste(rgba, mask=rgba.split()[-1])
                img = background
            img = img.convert("RGB")
            img.thumbnail((MAX_SIDE, MAX_SIDE))
            out = io.BytesIO()
            img.save(out, "JPEG", quality=88, optimize=True, progressive=True)
            return out.getvalue(), img.width, img.height
    except (UnidentifiedImageError, OSError) as exc:
        raise AppError(422, "invalid_image", "Envie uma imagem JPG, PNG ou WebP válida.") from exc


async def save_upload(
    db: AsyncSession, data: bytes, filename: str, user_id: uuid.UUID | None
) -> MediaAsset:
    limit = get_settings().media_max_mb * 1024 * 1024
    if not data:
        raise AppError(422, "empty_file", "Arquivo vazio.")
    if len(data) > limit:
        raise AppError(413, "file_too_large", f"Imagem maior que {limit // 1024 // 1024} MB.")
    jpeg, width, height = to_jpeg(data)
    asset = MediaAsset(
        token=generate_token(24),
        filename=(filename or "imagem.jpg")[:200],
        width=width,
        height=height,
        size_bytes=len(jpeg),
        created_by_id=user_id,
    )
    file_path(asset).write_bytes(jpeg)
    db.add(asset)
    await db.flush()
    return asset


def instagram_ratio_ok(asset: MediaAsset) -> bool:
    ratio = asset.width / asset.height if asset.height else 0
    return IG_MIN_RATIO <= ratio <= IG_MAX_RATIO
