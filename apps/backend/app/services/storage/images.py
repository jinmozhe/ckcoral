from __future__ import annotations

import io
import warnings
from dataclasses import dataclass

from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError

_MAX_IMAGE_DECODE_SIDE = 8_192
_MAX_IMAGE_DECODE_FRAMES = 20
_MAX_IMAGE_DECODE_PIXELS = 20_000_000


@dataclass(frozen=True, slots=True)
class ImageMetadata:
    width: int
    height: int
    frame_count: int


@dataclass(frozen=True, slots=True)
class ImageProfile:
    width: int
    height: int
    max_bytes: int
    thumbnail: bool = False
    detail: bool = False
    keep_original: bool = False
    center_crop_detail: tuple[int, int] | None = None
    center_crop_thumb: tuple[int, int] | None = None


IMAGE_PROFILES = {
    # 商品主图统一保留原始高清原字节，同时按 1000:668 居中裁剪派生详情图（<=200KB）与缩略图（480x321 <=80KB）
    "product_gallery": ImageProfile(
        1000,
        668,
        200 * 1024,
        thumbnail=True,
        keep_original=True,
        center_crop_detail=(1000, 668),
        center_crop_thumb=(480, 321),
    ),
    "product_detail": ImageProfile(1200, 2400, 400 * 1024, detail=True),
    "ad_banner": ImageProfile(1440, 1440, 400 * 1024, thumbnail=True),
    "content_block": ImageProfile(1440, 2880, 500 * 1024, thumbnail=True),
    "logo_icon": ImageProfile(400, 400, 80 * 1024),
    "avatar": ImageProfile(400, 400, 60 * 1024),
}


@dataclass(frozen=True, slots=True)
class ImageVariant:
    payload: bytes
    width: int
    height: int


@dataclass(frozen=True, slots=True)
class ProcessedImage:
    primary: ImageVariant | None
    thumbnail: ImageVariant | None
    detail: ImageVariant | None = None
    original_metadata: ImageMetadata | None = None


def _webp(image: Image.Image, budget: int) -> ImageVariant:
    # 编码前清空源图元数据，方向与色彩已在像素层烘焙完成。
    image.info.clear()
    for quality in (85, 78, 70, 62, 55, 48, 42):
        buffer = io.BytesIO()
        image.save(buffer, format="WEBP", quality=quality, method=4, exif=b"", icc_profile=b"")
        payload = buffer.getvalue()
        if len(payload) <= budget:
            return ImageVariant(payload, image.width, image.height)
    raise ValueError("image_budget_exceeded")


def process_image_bytes(payload: bytes, mime_type: str, profile: str) -> ProcessedImage:
    """按受控档位处理新上传图片，保留原图或等比例/居中裁剪生成 WebP 变体。"""
    metadata = inspect_image_bytes(payload, mime_type)
    if metadata.frame_count != 1:
        raise ValueError("animated_image_not_allowed")
    spec = IMAGE_PROFILES.get(profile)
    if spec is None:
        raise ValueError("unsupported_image_profile")
    try:
        with Image.open(io.BytesIO(payload)) as opened:
            image = ImageOps.exif_transpose(opened)
            alpha = image.convert("RGBA").getchannel("A")
            icc = image.info.get("icc_profile")
            if icc:
                if not isinstance(icc, bytes):
                    raise ValueError("invalid_image_color_profile")
                color_source = image if image.mode in {"RGB", "CMYK", "L"} else image.convert("RGB")
                converted = ImageCms.profileToProfile(
                    color_source,
                    ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                    ImageCms.createProfile("sRGB"),
                    outputMode="RGB",
                )
                if converted is None:
                    raise ValueError("invalid_image_color_profile")
                image = converted
            else:
                image = image.convert("RGB")
            minimum = alpha.getextrema()[0]
            if isinstance(minimum, (int, float)) and minimum < 255:
                image.putalpha(alpha)

            if spec.keep_original and spec.center_crop_detail is not None:
                # 宽够高多裁上下、高够宽长裁左右，严格截取正中间并输出 1000x668 详情图与 480x321 缩略图
                detail_canvas = ImageOps.fit(
                    image,
                    spec.center_crop_detail,
                    method=Image.Resampling.LANCZOS,
                    centering=(0.5, 0.5),
                )
                detail_variant = _webp(detail_canvas, spec.max_bytes)
                thumbnail_variant: ImageVariant | None = None
                if spec.thumbnail and spec.center_crop_thumb is not None:
                    thumb_canvas = detail_canvas.resize(spec.center_crop_thumb, Image.Resampling.LANCZOS)
                    thumbnail_variant = _webp(thumb_canvas, 80 * 1024)
                return ProcessedImage(
                    primary=None,
                    thumbnail=thumbnail_variant,
                    detail=detail_variant,
                    original_metadata=metadata,
                )

            if spec.detail:
                if image.width > spec.width:
                    image = image.resize(
                        (spec.width, max(1, round(image.height * spec.width / image.width))),
                        Image.Resampling.LANCZOS,
                    )
                if image.height > spec.height:
                    raise ValueError("image_too_tall_for_detail")
            else:
                image.thumbnail((spec.width, spec.height), Image.Resampling.LANCZOS)
            primary = _webp(image, spec.max_bytes)
            thumbnail = None
            if spec.thumbnail and max(image.size) > 480:
                image.thumbnail((480, 480), Image.Resampling.LANCZOS)
                thumbnail = _webp(image, 80 * 1024)
            return ProcessedImage(primary=primary, thumbnail=thumbnail, detail=None, original_metadata=metadata)
    except (OSError, ImageCms.PyCMSError) as exc:
        raise ValueError("image_processing_failed") from exc


def inspect_image_bytes(payload: bytes, mime_type: str) -> ImageMetadata:
    """Validate the complete image without rewriting the immutable asset bytes."""
    formats = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}
    expected = formats.get(mime_type)
    if expected is None:
        raise ValueError("unsupported_image")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(payload), formats=[expected]) as image:
                image.verify()
            with Image.open(io.BytesIO(payload), formats=[expected]) as image:
                width, height = image.size
                frames = int(getattr(image, "n_frames", 1))
                if (
                    width <= 0
                    or height <= 0
                    or max(width, height) > _MAX_IMAGE_DECODE_SIDE
                    or frames < 1
                    or frames > _MAX_IMAGE_DECODE_FRAMES
                    or width * height * frames > _MAX_IMAGE_DECODE_PIXELS
                ):
                    raise ValueError("image_resource_limit")
                orientation = image.getexif().get(274, 1)
                if orientation not in range(1, 9):
                    raise ValueError("image_orientation_invalid")
                for index in range(frames):
                    image.seek(index)
                    if image.width * image.height > _MAX_IMAGE_DECODE_PIXELS // frames:
                        raise ValueError("image_resource_limit")
                    image.load()
                if orientation in {5, 6, 7, 8}:
                    width, height = height, width
                return ImageMetadata(width=width, height=height, frame_count=frames)
    except (
        OSError,
        EOFError,
        SyntaxError,
        UnidentifiedImageError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise ValueError("image_decode_failed") from exc
