"""Imagens e vídeos do CRM para publicações e anúncios.

Vídeos (MP4/MOV, só para anúncios) são gravados como vieram, sem conversão, em
`{token}.mp4`, depois de conferir a assinatura do arquivo (caixa `ftyp` do formato MP4/QuickTime).

Toda imagem é validada com o Pillow, convertida para JPEG (o Instagram só aceita JPEG),
reduzida para no máximo 2048 px no lado maior (sem perder qualidade visível) e gravada em
`MEDIA_DIR`. A URL pública usa um token aleatório: a Meta precisa baixar a imagem dela.
"""

import io
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import generate_token
from app.modules.marketing import accounts
from app.modules.marketing.models import MediaAsset

MAX_SIDE = 2048
# O Instagram aceita proporções de 4:5 (retrato) a 1.91:1 (paisagem) no feed.
IG_MIN_RATIO, IG_MAX_RATIO = 0.8, 1.91


def media_dir() -> Path:
    path = Path(get_settings().media_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _ext(asset: MediaAsset) -> str:
    return "mp4" if asset.kind == "video" else "jpg"


def public_url(asset: MediaAsset) -> str:
    return get_settings().public_url.rstrip("/") + f"/api/v1/media/{asset.token}.{_ext(asset)}"


def file_path(asset: MediaAsset) -> Path:
    return media_dir() / f"{asset.token}.{_ext(asset)}"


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
        account_id=await accounts.current_account_id(db),
    )
    file_path(asset).write_bytes(jpeg)
    db.add(asset)
    await db.flush()
    return asset


def is_video(head: bytes) -> bool:
    """MP4 e MOV começam com uma caixa cujo tipo (bytes 4..8) é `ftyp`."""
    return len(head) >= 12 and head[4:8] == b"ftyp"


async def save_video(
    db: AsyncSession, chunks: AsyncIterator[bytes], filename: str, user_id: uuid.UUID | None
) -> MediaAsset:
    """Grava o vídeo em disco aos pedaços (sem carregar tudo na memória)."""
    limit = get_settings().media_video_max_mb * 1024 * 1024
    asset = MediaAsset(
        token=generate_token(24),
        filename=(filename or "video.mp4")[:200],
        kind="video",
        width=0,
        height=0,
        size_bytes=0,
        created_by_id=user_id,
        account_id=await accounts.current_account_id(db),
    )
    path = file_path(asset)
    size = 0
    head = b""
    try:
        with path.open("wb") as out:
            async for chunk in chunks:
                if len(head) < 12:
                    head += chunk[: 12 - len(head)]
                size += len(chunk)
                if size > limit:
                    raise AppError(
                        413, "file_too_large", f"Vídeo maior que {limit // 1024 // 1024} MB."
                    )
                out.write(chunk)
        if size == 0:
            raise AppError(422, "empty_file", "Arquivo vazio.")
        if not is_video(head):
            raise AppError(422, "invalid_video", "Envie um vídeo MP4 ou MOV válido.")
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    asset.size_bytes = size
    db.add(asset)
    await db.flush()
    return asset


def instagram_ratio_ok(asset: MediaAsset) -> bool:
    if asset.kind == "video":
        return True  # a Meta confere a proporção do vídeo ao criar o anúncio
    ratio = asset.width / asset.height if asset.height else 0
    return IG_MIN_RATIO <= ratio <= IG_MAX_RATIO
