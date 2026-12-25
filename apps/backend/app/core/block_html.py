"""内容碎片受限 HTML 规范（block_html_v1）解析、净化与图片资产提取。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Final, Literal
from urllib.parse import urlsplit
from uuid import UUID

import html5lib

from app.core.miniapp_paths import validate_https_url, validate_miniapp_path

BLOCK_HTML_FORMAT: Final[Literal["block_html_v1"]] = "block_html_v1"
MAX_BLOCK_HTML_LENGTH = 50_000
MAX_BLOCK_IMAGE_COUNT = 20

_ALLOWED_TAGS = frozenset(
    {
        "p",
        "br",
        "strong",
        "b",
        "em",
        "i",
        "u",
        "ul",
        "ol",
        "li",
        "span",
        "a",
        "img",
        *(f"h{i}" for i in range(1, 7)),
    }
)
_STYLE_TAGS = frozenset({"span", "p", "li", *(f"h{i}" for i in range(1, 7))})
_TEXT_ALIGN_VALUES = frozenset({"left", "center", "right"})
_IGNORED_ANCHOR_ATTRS = frozenset({"target", "rel"})


@dataclass(frozen=True, slots=True)
class ParsedBlockHtml:
    """内容碎片 HTML 校验与提取结果。"""

    normalized_html: str
    asset_ids: list[UUID]
    plain_text: str
    image_count: int
    has_content: bool


def _normalize_color(value: str) -> str:
    cleaned = value.strip()
    if re.fullmatch(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})", cleaned):
        return cleaned.lower()
    match = re.fullmatch(r"rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)", cleaned)
    if match and all(int(part) <= 255 for part in match.groups()):
        return "#{:02x}{:02x}{:02x}".format(*(int(part) for part in match.groups()))
    raise ValueError("文字颜色仅支持十六进制或 RGB 颜色")


def _normalize_style(raw_style: str) -> str | None:
    declarations: dict[str, str] = {}
    for segment in raw_style.split(";"):
        part = segment.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError("样式声明格式无效")
        prop, val = part.split(":", 1)
        prop_name = prop.strip().lower()
        prop_val = val.strip()
        if prop_name == "color":
            declarations["color"] = _normalize_color(prop_val)
        elif prop_name == "text-align":
            align = prop_val.lower()
            if align not in _TEXT_ALIGN_VALUES:
                raise ValueError("对齐样式仅支持左对齐、居中或右对齐")
            declarations["text-align"] = align
        else:
            raise ValueError("内容碎片仅允许文字颜色和对齐样式，请清除多余格式")
    if not declarations:
        return None
    ordered = [f"{key}: {declarations[key]};" for key in sorted(declarations)]
    return " ".join(ordered)


def _validate_link_href(raw_href: str) -> str:
    cleaned = raw_href.strip()
    if not cleaned:
        raise ValueError("链接地址不能为空")
    if cleaned.startswith("/"):
        return validate_miniapp_path(cleaned)
    parsed = urlsplit(cleaned)
    if parsed.scheme.lower() == "https":
        return validate_https_url(cleaned)
    raise ValueError("链接仅支持小程序站内页面路径（以 / 开头）或 https:// 外部链接")


def _walk_and_validate(
    node: Any,
    *,
    in_anchor: bool,
    asset_ids: list[UUID],
    seen_assets: set[UUID],
    asset_url_map: dict[UUID, str] | None,
    strip_asset_id: bool,
    text_parts: list[str],
    image_counter: list[int],
    depth: int = 0,
) -> None:
    if depth > 32:
        raise ValueError("内容嵌套层级过深，请简化排版")
    for child in list(node):
        tag = getattr(child, "tag", None)
        if not isinstance(tag, str) or tag not in _ALLOWED_TAGS:
            raise ValueError("内容碎片包含不支持的 HTML 标签，请仅使用文字排版、链接和图片")

        if tag == "a" and in_anchor:
            raise ValueError("不允许链接嵌套链接")

        if tag == "img":
            if len(child) > 0:
                raise ValueError("图片标签不能包含子节点")
            raw_asset_id = child.attrib.get("data-asset-id", "").strip()
            if not raw_asset_id:
                raise ValueError("碎片中的图片必须通过编辑器上传或从素材库选择，不支持外部图片链接")
            try:
                asset_uuid = UUID(raw_asset_id)
            except ValueError as exc:
                raise ValueError("图片资产标识格式无效，请重新插入图片") from exc
            if asset_uuid not in seen_assets:
                seen_assets.add(asset_uuid)
                asset_ids.append(asset_uuid)
                if len(asset_ids) > MAX_BLOCK_IMAGE_COUNT:
                    raise ValueError(f"单块内容碎片最多引用 {MAX_BLOCK_IMAGE_COUNT} 张不同图片")

            cleaned_alt = child.attrib.get("alt", "").strip()
            if len(cleaned_alt) > 200:
                raise ValueError("图片替代说明最多 200 个字符")

            for attr_name in list(child.attrib.keys()):
                if attr_name not in {"src", "alt", "data-asset-id"}:
                    raise ValueError("图片包含不支持的属性，请通过编辑器重新插入图片")

            if asset_url_map is not None:
                resolved_url = asset_url_map.get(asset_uuid)
                if not resolved_url:
                    raise ValueError("图片资产不存在或不可用，请重新插入图片")
                child.attrib["src"] = resolved_url
            else:
                raw_src = child.attrib.get("src", "").strip()
                if not raw_src:
                    raise ValueError("图片地址不能为空")
                child.attrib["src"] = raw_src

            if cleaned_alt:
                child.attrib["alt"] = cleaned_alt
            else:
                child.attrib.pop("alt", None)

            if strip_asset_id:
                child.attrib.pop("data-asset-id", None)
            else:
                child.attrib["data-asset-id"] = str(asset_uuid)
            image_counter[0] += 1
            if image_counter[0] > MAX_BLOCK_IMAGE_COUNT:
                raise ValueError("单块内容图片出现次数超过限制")
        elif tag == "a":
            raw_href = child.attrib.get("href", "")
            validated_href = _validate_link_href(raw_href)
            for attr_name in list(child.attrib.keys()):
                if attr_name == "href":
                    continue
                if attr_name in _IGNORED_ANCHOR_ATTRS:
                    child.attrib.pop(attr_name, None)
                    continue
                raise ValueError("链接标签仅支持 href 属性")
            child.attrib["href"] = validated_href
        else:
            for attr_name, attr_val in list(child.attrib.items()):
                if attr_name == "style" and tag in _STYLE_TAGS:
                    normalized_style = _normalize_style(attr_val)
                    if normalized_style is None:
                        child.attrib.pop(attr_name, None)
                    else:
                        child.attrib[attr_name] = normalized_style
                else:
                    raise ValueError("内容碎片包含不支持的属性，请清除多余格式后保存")

        if child.text:
            text_parts.append(child.text)
        _walk_and_validate(
            child,
            in_anchor=in_anchor or tag == "a",
            asset_ids=asset_ids,
            seen_assets=seen_assets,
            asset_url_map=asset_url_map,
            strip_asset_id=strip_asset_id,
            text_parts=text_parts,
            image_counter=image_counter,
            depth=depth + 1,
        )
        if child.tail:
            text_parts.append(child.tail)


def parse_and_sanitize_block_html(
    value: str,
    *,
    asset_url_map: dict[UUID, str] | None = None,
    strip_asset_id: bool = False,
) -> ParsedBlockHtml:
    """校验并规范化内容碎片 HTML，可选回写权威图片 URL 或剥离内部资产标识。"""
    if len(value) > MAX_BLOCK_HTML_LENGTH:
        raise ValueError(f"碎片内容最多 {MAX_BLOCK_HTML_LENGTH} 个字符")
    parser = html5lib.HTMLParser(namespaceHTMLElements=False)
    fragment = parser.parseFragment(value)
    if parser.errors:
        raise ValueError("碎片内容 HTML 格式无效，请在编辑器中修正后保存")

    asset_ids: list[UUID] = []
    seen_assets: set[UUID] = set()
    text_parts: list[str] = []
    image_counter = [0]

    if fragment.text:
        text_parts.append(fragment.text)
    _walk_and_validate(
        fragment,
        in_anchor=False,
        asset_ids=asset_ids,
        seen_assets=seen_assets,
        asset_url_map=asset_url_map,
        strip_asset_id=strip_asset_id,
        text_parts=text_parts,
        image_counter=image_counter,
    )

    plain_text = re.sub(r"\s+", " ", " ".join(text_parts)).strip()
    has_content = bool(plain_text or image_counter[0] > 0)
    if not has_content:
        return ParsedBlockHtml(
            normalized_html="",
            asset_ids=[],
            plain_text="",
            image_count=0,
            has_content=False,
        )

    serialized = html5lib.serialize(
        fragment,
        tree="etree",
        quote_attr_values="always",
        omit_optional_tags=False,
        alphabetical_attributes=True,
        escape_lt_in_attrs=True,
    )
    if not isinstance(serialized, str) or len(serialized) > MAX_BLOCK_HTML_LENGTH:
        raise ValueError("规范化后的碎片内容超出长度限制")

    return ParsedBlockHtml(
        normalized_html=serialized,
        asset_ids=asset_ids,
        plain_text=plain_text,
        image_count=image_counter[0],
        has_content=True,
    )


def strip_block_html_for_public(stored_html: str) -> str:
    """将已入库的安全碎片 HTML 去除内部 data-asset-id 属性，生成公开展示内容。"""
    if not stored_html:
        return ""
    stored_html = parse_and_sanitize_block_html(stored_html).normalized_html
    parser = html5lib.HTMLParser(namespaceHTMLElements=False)
    fragment = parser.parseFragment(stored_html)
    for node in fragment.iter():
        if node is fragment:
            continue
        if getattr(node, "tag", None) == "img":
            node.attrib.pop("data-asset-id", None)
    serialized = html5lib.serialize(
        fragment,
        tree="etree",
        quote_attr_values="always",
        omit_optional_tags=False,
        alphabetical_attributes=True,
        escape_lt_in_attrs=True,
    )
    if not isinstance(serialized, str):
        raise ValueError("内容碎片序列化失败")
    return serialized


def extract_block_preview(stored_html: str, max_length: int = 120) -> tuple[str, int]:
    """从已入库的安全 HTML 中快速提取纯文本预览与图片出现次数。"""
    if not stored_html:
        return "", 0
    parser = html5lib.HTMLParser(namespaceHTMLElements=False)
    fragment = parser.parseFragment(stored_html)
    text_parts: list[str] = []
    image_count = 0
    if fragment.text:
        text_parts.append(fragment.text)
    for node in fragment.iter():
        if node is fragment:
            continue
        if getattr(node, "tag", None) == "img":
            image_count += 1
        if node.text:
            text_parts.append(node.text)
        if node.tail:
            text_parts.append(node.tail)
    plain = re.sub(r"\s+", " ", " ".join(text_parts)).strip()
    if len(plain) > max_length:
        plain = plain[:max_length].rstrip() + "..."
    return plain, image_count


__all__ = [
    "BLOCK_HTML_FORMAT",
    "MAX_BLOCK_HTML_LENGTH",
    "MAX_BLOCK_IMAGE_COUNT",
    "ParsedBlockHtml",
    "extract_block_preview",
    "parse_and_sanitize_block_html",
    "strip_block_html_for_public",
]
