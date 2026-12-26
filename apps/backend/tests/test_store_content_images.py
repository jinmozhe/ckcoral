"""运营内容与图片处理的边界测试；不访问数据库或外部网络。"""

import io

import pytest
from PIL import Image

from app.core.block_html import parse_and_sanitize_block_html, strip_block_html_for_public
from app.services.storage.images import process_image_bytes


@pytest.mark.parametrize(
    "html",
    [
        "<script>alert(1)</script>",
        '<p onclick="alert(1)">正文</p>',
        '<a href="javascript:alert(1)">链接</a>',
        '<img src="https://outside.test/pixel.png">',
        '<span style="background:url(https://outside.test)">正文</span>',
        '<iframe src="https://outside.test"></iframe>',
    ],
)
def test_content_rejects_executable_markup_and_unmanaged_images(html):
    with pytest.raises(ValueError):
        parse_and_sanitize_block_html(html)


def test_content_rewrites_asset_url_and_hides_internal_id():
    from uuid import UUID

    asset_id = UUID("01900000-0000-7000-8000-000000000001")
    parsed = parse_and_sanitize_block_html(
        f'<p>说明<img data-asset-id="{asset_id}" src="/untrusted.png" alt="商品"></p>',
        asset_url_map={asset_id: "/static/uploads/content_block/verified.webp"},
    )
    assert "/untrusted.png" not in parsed.normalized_html
    assert parsed.asset_ids == [asset_id]
    public = strip_block_html_for_public(parsed.normalized_html)
    assert "data-asset-id" not in public
    assert "/static/uploads/content_block/verified.webp" in public


def test_product_upload_preserves_original_and_generates_tiered_variants():
    image = Image.new("RGBA", (1600, 800), (10, 80, 100, 100))
    source = io.BytesIO()
    image.save(source, "PNG")
    result = process_image_bytes(source.getvalue(), "image/png", "product_gallery")
    assert result.primary is None
    assert result.original_metadata is not None
    assert (result.original_metadata.width, result.original_metadata.height) == (1600, 800)
    assert result.detail is not None
    assert (result.detail.width, result.detail.height) == (1000, 668)
    assert len(result.detail.payload) <= 200 * 1024
    assert result.thumbnail is not None
    assert (result.thumbnail.width, result.thumbnail.height) == (480, 321)
    assert len(result.thumbnail.payload) <= 80 * 1024
    with Image.open(io.BytesIO(result.detail.payload)) as decoded:
        assert decoded.format == "WEBP"
        assert decoded.mode == "RGBA"
        assert "exif" not in decoded.info


def test_excessively_tall_detail_image_requires_split_instead_of_distortion():
    source = io.BytesIO()
    Image.new("RGB", (100, 2500), "white").save(source, "PNG")
    with pytest.raises(ValueError, match="image_too_tall_for_detail"):
        process_image_bytes(source.getvalue(), "image/png", "product_detail")
