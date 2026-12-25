/**
 * 内容碎片增强富文本编辑器（零新增第三方依赖）
 *
 * 基于项目已锁定的 Tiptap 3 套件，支持：
 * - 纯文字排版（H2/H3、加粗、斜体、下划线、文字颜色、左/中/右对齐、有序/无序列表、清除格式）
 * - 纯图片与图文混排（工具栏直接上传图片 + 从素材库选择文章/商品图片）
 * - 文字与图片自由添加链接（支持小程序常用页、商品、分类快捷选择及自定义站内路径 / HTTPS 外链）
 */
import type { AssetRead, UploadScene } from "@ckcoral/api-client";
import {
  AlignCenterOutlined,
  AlignLeftOutlined,
  AlignRightOutlined,
  BoldOutlined,
  ClearOutlined,
  DisconnectOutlined,
  FolderOpenOutlined,
  ItalicOutlined,
  LinkOutlined,
  OrderedListOutlined,
  UnderlineOutlined,
  UnorderedListOutlined,
  UploadOutlined,
} from "@ant-design/icons";
import { Color } from "@tiptap/extension-color";
import Link from "@tiptap/extension-link";
import Placeholder from "@tiptap/extension-placeholder";
import { TextStyle } from "@tiptap/extension-text-style";
import Underline from "@tiptap/extension-underline";
import { EditorContent, Extension, Node, mergeAttributes, useEditor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import { Alert, App, Modal, Segmented, Upload, theme } from "antd";
import type { UploadProps } from "antd";
import { useCallback, useEffect, useRef, useState } from "react";
import type { CSSProperties, ReactNode } from "react";

import { AssetSelectModal } from "@/components/Uploader";
import { adminApi } from "@/lib/api/admin";
import { errorMessage } from "@/lib/api/http";
import { BlockLinkModal } from "./BlockLinkModal";
import "./BlockRichTextEditor.css";

const COLOR_PRESETS = [
  { label: "深红", value: "#c92a2a" },
  { label: "红色", value: "#e03131" },
  { label: "橙红", value: "#e8590c" },
  { label: "橙色", value: "#e67700" },
  { label: "黄色", value: "#e9b824" },
  { label: "金色", value: "#c49a00" },
  { label: "深绿", value: "#1e7e34" },
  { label: "绿色", value: "#2f9e44" },
  { label: "青色", value: "#0c8599" },
  { label: "深蓝", value: "#1864ab" },
  { label: "蓝色", value: "#1971c2" },
  { label: "紫色", value: "#7048e8" },
  { label: "黑色", value: "#212529" },
  { label: "深灰", value: "#495057" },
  { label: "灰色", value: "#868e96" },
  { label: "浅灰", value: "#adb5bd" },
  { label: "默认", value: "" },
];

const ALLOWED_IMAGE_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
const MAX_UPLOAD_MB = 10;

/** 自定义行内原子图片节点：天然支持被 Link Mark 包裹以实现纯图或单图超链接，同时携带 data-asset-id。 */
const BlockImage = Node.create({
  name: "blockImage",
  group: "inline",
  inline: true,
  atom: true,
  draggable: true,

  addAttributes() {
    return {
      src: { default: null },
      alt: { default: null },
      "data-asset-id": {
        default: null,
        parseHTML: (element: globalThis.HTMLElement) => element.getAttribute("data-asset-id"),
        renderHTML: (attributes: Record<string, unknown>) =>
          attributes["data-asset-id"] ? { "data-asset-id": String(attributes["data-asset-id"]) } : {},
      },
    };
  },

  parseHTML() {
    return [{ tag: "img[src]" }];
  },

  renderHTML({ HTMLAttributes }) {
    return ["img", mergeAttributes(HTMLAttributes)];
  },
});

/** 轻量段落与标题对齐扩展，输出与后端 block_html_v1 白名单一致的 text-align 样式。 */
const BlockTextAlign = Extension.create({
  name: "blockTextAlign",

  addGlobalAttributes() {
    return [
      {
        types: ["paragraph", "heading"],
        attributes: {
          textAlign: {
            default: null,
            parseHTML: (element: globalThis.HTMLElement) => {
              const align = element.style?.textAlign?.toLowerCase();
              return align === "left" || align === "center" || align === "right" ? align : null;
            },
            renderHTML: (attributes: Record<string, unknown>) => {
              const align = attributes.textAlign;
              if (align !== "left" && align !== "center" && align !== "right") {
                return {};
              }
              return { style: `text-align: ${align};` };
            },
          },
        },
      },
    ];
  },
});

export type BlockRichTextEditorProps = {
  value?: string;
  onChange?: (html: string) => void;
  placeholder?: string;
  minHeight?: number;
  disabled?: boolean;
};

export function BlockRichTextEditor({
  value,
  onChange,
  placeholder = "支持输入纯文字、直接上传/插入纯图片、图文混排，并可给文字或图片添加链接",
  minHeight = 240,
  disabled = false,
}: BlockRichTextEditorProps) {
  const { message } = App.useApp();
  const { token } = theme.useToken();
  const isInternalChange = useRef(false);
  const uploadBusyRef = useRef(false);
  const colorPanelRef = useRef<globalThis.HTMLDivElement>(null);

  const [colorOpen, setColorOpen] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string>();
  const [assetScene, setAssetScene] = useState<UploadScene>("article");
  const [assetModalOpen, setAssetModalOpen] = useState(false);
  const [scenePickerOpen, setScenePickerOpen] = useState(false);
  const [linkModalOpen, setLinkModalOpen] = useState(false);
  const [linkModalInitialHref, setLinkModalInitialHref] = useState<string | undefined>(undefined);
  const [linkModalHasSelection, setLinkModalHasSelection] = useState(false);

  const handleColorOutsideClick = useCallback((event: globalThis.MouseEvent) => {
    if (colorPanelRef.current && !colorPanelRef.current.contains(event.target as globalThis.Node)) {
      setColorOpen(false);
    }
  }, []);

  useEffect(() => {
    if (colorOpen) {
      globalThis.document.addEventListener("mousedown", handleColorOutsideClick);
    } else {
      globalThis.document.removeEventListener("mousedown", handleColorOutsideClick);
    }
    return () => {
      globalThis.document.removeEventListener("mousedown", handleColorOutsideClick);
    };
  }, [colorOpen, handleColorOutsideClick]);

  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        code: false,
        codeBlock: false,
        blockquote: false,
        horizontalRule: false,
        strike: false,
        link: false,
        underline: false,
      }),
      Underline,
      TextStyle,
      Color,
      Link.configure({
        openOnClick: false,
        autolink: false,
        HTMLAttributes: {},
        validate: (href) => href.startsWith("/") || href.toLowerCase().startsWith("https://"),
      }),
      BlockImage,
      BlockTextAlign,
      Placeholder.configure({ placeholder }),
    ],
    content: value || "",
    editable: !disabled,
    onUpdate: ({ editor: instance }) => {
      isInternalChange.current = true;
      const html = instance.getHTML();
      const isPlainEmpty = instance.isEmpty && !html.includes("<img");
      onChange?.(isPlainEmpty ? "" : html);
    },
  });

  useEffect(() => {
    if (!editor) return;
    if (isInternalChange.current) {
      isInternalChange.current = false;
      return;
    }
    const incoming = value || "";
    const rawCurrent = editor.getHTML();
    const current = editor.isEmpty && !rawCurrent.includes("<img") ? "" : rawCurrent;
    if (incoming !== current) {
      editor.commands.setContent(incoming, { emitUpdate: false });
    }
  }, [value, editor]);

  useEffect(() => {
    editor?.setEditable(!disabled);
  }, [disabled, editor]);

  const insertImageAsset = useCallback(
    (asset: AssetRead) => {
      if (!editor) return;
      editor
        .chain()
        .focus()
        .insertContent({
          type: "blockImage",
          attrs: {
            src: asset.url,
            alt: asset.original_name || "",
            "data-asset-id": asset.id,
          },
        })
        .run();
    },
    [editor],
  );

  const handleUploadImage = async (file: globalThis.File) => {
    if (disabled || uploadBusyRef.current) return;
    if (!ALLOWED_IMAGE_TYPES.has(file.type)) {
      setUploadError("仅支持 JPG、PNG 或 WebP 静态图片");
      return;
    }
    if (file.size > MAX_UPLOAD_MB * 1024 * 1024) {
      setUploadError(`图片原图大小不能超过 ${MAX_UPLOAD_MB} MB`);
      return;
    }
    uploadBusyRef.current = true;
    setUploading(true);
    setUploadError(undefined);
    try {
      const asset = await adminApi.uploadAsset(file, "article", "content_block");
      insertImageAsset(asset);
      message.success("图片已上传并插入编辑器（已自动优化为 WebP）");
    } catch (caught) {
      setUploadError(errorMessage(caught));
    } finally {
      uploadBusyRef.current = false;
      setUploading(false);
    }
  };

  const beforeUpload: UploadProps["beforeUpload"] = (file) => {
    void handleUploadImage(file as globalThis.File);
    return Upload.LIST_IGNORE;
  };

  const handleSelectAsset = (asset: AssetRead) => {
    if (asset.frame_count !== 1 || !asset.width || !asset.height) {
      setUploadError("所选素材缺少有效静态图片尺寸元数据，请重新上传图片");
      return;
    }
    setUploadError(undefined);
    insertImageAsset(asset);
    message.success("已从素材库插入图片");
  };

  const openLinkDialog = () => {
    if (!editor || disabled) return;
    const attrs = editor.getAttributes("link");
    const existingHref = typeof attrs.href === "string" ? attrs.href : undefined;
    const { from, to } = editor.state.selection;
    setLinkModalInitialHref(existingHref);
    setLinkModalHasSelection(from !== to || Boolean(existingHref));
    setLinkModalOpen(true);
  };

  const handleConfirmLink = ({ href, text }: { href: string; text?: string }) => {
    if (!editor) return;
    const { from, to } = editor.state.selection;
    if (from === to && !editor.isActive("link")) {
      const label = text || href;
      editor
        .chain()
        .focus()
        .insertContent({
          type: "text",
          text: label,
          marks: [{ type: "link", attrs: { href } }],
        })
        .run();
    } else if (from === to && editor.isActive("link")) {
      editor.chain().focus().extendMarkRange("link").setLink({ href }).run();
    } else {
      editor.chain().focus().setLink({ href }).run();
    }
    setLinkModalOpen(false);
  };

  const setParagraphAlign = (align: "left" | "center" | "right") => {
    if (!editor) return;
    const activeType = editor.isActive("heading") ? "heading" : "paragraph";
    const currentAlign = editor.getAttributes(activeType).textAlign;
    const nextAlign = currentAlign === align ? null : align;
    editor.chain().focus().updateAttributes(activeType, { textAlign: nextAlign }).run();
  };

  if (!editor) return null;

  const activeTextAlign =
    editor.getAttributes("heading").textAlign ?? editor.getAttributes("paragraph").textAlign ?? null;
  const isLinkActive = editor.isActive("link");

  const toolbarBtn = (
    active: boolean,
    onClick: () => void,
    icon: ReactNode,
    title: string,
    extra?: { label?: string; btnDisabled?: boolean },
  ) => (
    <button
      type="button"
      title={title}
      disabled={disabled || extra?.btnDisabled}
      onClick={onClick}
      className={`brte-toolbar-btn${active ? " brte-toolbar-btn--active" : ""}`}
    >
      {icon}
      {extra?.label ? <span>{extra.label}</span> : null}
    </button>
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <div
        className="brte-wrapper"
        style={
          {
            "--brte-border": token.colorBorder,
            "--brte-border-focus": token.colorPrimaryBorder,
            "--brte-radius": `${token.borderRadius}px`,
            "--brte-bg": token.colorBgContainer,
            "--brte-text": token.colorText,
            "--brte-toolbar-bg": token.colorFillAlter,
            "--brte-min-height": `${minHeight}px`,
            "--brte-placeholder": token.colorTextPlaceholder,
          } as CSSProperties
        }
      >
        <div className="brte-toolbar">
          {toolbarBtn(
            editor.isActive("heading", { level: 2 }),
            () => editor.chain().focus().toggleHeading({ level: 2 }).run(),
            <span style={{ fontWeight: 600, fontSize: 12 }}>H2</span>,
            "二级标题",
          )}
          {toolbarBtn(
            editor.isActive("heading", { level: 3 }),
            () => editor.chain().focus().toggleHeading({ level: 3 }).run(),
            <span style={{ fontWeight: 600, fontSize: 12 }}>H3</span>,
            "三级标题",
          )}

          <span className="brte-toolbar-divider" />

          {toolbarBtn(
            editor.isActive("bold"),
            () => editor.chain().focus().toggleBold().run(),
            <BoldOutlined />,
            "加粗",
          )}
          {toolbarBtn(
            editor.isActive("italic"),
            () => editor.chain().focus().toggleItalic().run(),
            <ItalicOutlined />,
            "斜体",
          )}
          {toolbarBtn(
            editor.isActive("underline"),
            () => editor.chain().focus().toggleUnderline().run(),
            <UnderlineOutlined />,
            "下划线",
          )}

          <div ref={colorPanelRef} className="brte-color-picker-wrap">
            <button
              type="button"
              title="文字颜色"
              disabled={disabled}
              className="brte-toolbar-btn"
              onClick={() => setColorOpen((prev) => !prev)}
            >
              <span className="brte-color-icon">
                <span className="brte-color-icon-a">A</span>
                <span
                  className="brte-color-icon-bar"
                  style={{ background: editor.getAttributes("textStyle").color || token.colorText }}
                />
              </span>
            </button>

            {colorOpen && (
              <div className="brte-color-panel">
                <div className="brte-color-grid">
                  {COLOR_PRESETS.map((item) =>
                    item.value ? (
                      <button
                        key={item.value}
                        type="button"
                        title={item.label}
                        className={`brte-color-swatch${editor.getAttributes("textStyle").color === item.value ? " brte-color-swatch--active" : ""}`}
                        style={{ background: item.value }}
                        onClick={() => {
                          editor.chain().focus().setColor(item.value).run();
                          setColorOpen(false);
                        }}
                      />
                    ) : (
                      <button
                        key="default"
                        type="button"
                        title="默认颜色"
                        className={`brte-color-swatch brte-color-swatch--default${!editor.getAttributes("textStyle").color ? " brte-color-swatch--active" : ""}`}
                        onClick={() => {
                          editor.chain().focus().unsetColor().run();
                          setColorOpen(false);
                        }}
                      >
                        <span className="brte-color-swatch-slash" />
                      </button>
                    ),
                  )}
                </div>
              </div>
            )}
          </div>

          <span className="brte-toolbar-divider" />

          {toolbarBtn(
            activeTextAlign === "left",
            () => setParagraphAlign("left"),
            <AlignLeftOutlined />,
            "左对齐",
          )}
          {toolbarBtn(
            activeTextAlign === "center",
            () => setParagraphAlign("center"),
            <AlignCenterOutlined />,
            "居中对齐",
          )}
          {toolbarBtn(
            activeTextAlign === "right",
            () => setParagraphAlign("right"),
            <AlignRightOutlined />,
            "右对齐",
          )}

          <span className="brte-toolbar-divider" />

          {toolbarBtn(
            editor.isActive("bulletList"),
            () => editor.chain().focus().toggleBulletList().run(),
            <UnorderedListOutlined />,
            "无序列表",
          )}
          {toolbarBtn(
            editor.isActive("orderedList"),
            () => editor.chain().focus().toggleOrderedList().run(),
            <OrderedListOutlined />,
            "有序列表",
          )}

          <span className="brte-toolbar-divider" />

          {toolbarBtn(isLinkActive, openLinkDialog, <LinkOutlined />, "插入或编辑链接（支持文字或选中图片）", {
            label: "链接",
          })}
          {toolbarBtn(
            false,
            () => editor.chain().focus().extendMarkRange("link").unsetLink().run(),
            <DisconnectOutlined />,
            "取消链接",
            { btnDisabled: !isLinkActive },
          )}

          <span className="brte-toolbar-divider" />

          <Upload
            accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
            showUploadList={false}
            beforeUpload={beforeUpload}
            disabled={disabled || uploading}
          >
            <button
              type="button"
              title="上传本地静态图片并直接插入光标位置"
              disabled={disabled || uploading}
              className="brte-toolbar-btn"
            >
              <UploadOutlined />
              <span>{uploading ? "上传中..." : "上传图片"}</span>
            </button>
          </Upload>

          {toolbarBtn(
            false,
            () => setScenePickerOpen(true),
            <FolderOpenOutlined />,
            "从文件素材库选择已有图片插入",
            { label: "素材库" },
          )}

          <span className="brte-toolbar-divider" />

          {toolbarBtn(
            false,
            () => editor.chain().focus().unsetAllMarks().run(),
            <ClearOutlined />,
            "清除文字格式",
          )}
        </div>

        <EditorContent editor={editor} className="brte-content" />

        <div className="brte-status-bar">
          <span>提示：单击选中图片后再点“链接”可给纯图或单图设置跳转；图片均走统一 WebP 压缩与防误删保护。</span>
        </div>
      </div>

      {uploadError && <Alert showIcon type="error" title={uploadError} closable onClose={() => setUploadError(undefined)} />}

      <Modal
        open={scenePickerOpen}
        title="选择素材来源"
        width={420}
        destroyOnHidden
        okText="打开素材库"
        cancelText="取消"
        onCancel={() => setScenePickerOpen(false)}
        onOk={() => {
          setScenePickerOpen(false);
          setAssetModalOpen(true);
        }}
      >
        <div style={{ marginBlock: 16 }}>
          <Segmented<UploadScene>
            block
            value={assetScene}
            onChange={(next) => setAssetScene(next)}
            options={[
              { label: "文章与碎片素材", value: "article" },
              { label: "商品与广告素材", value: "product" },
            ]}
          />
        </div>
      </Modal>

      <AssetSelectModal
        open={assetModalOpen}
        title={assetScene === "article" ? "选择文章与碎片图片素材" : "选择商品与广告图片素材"}
        scene={assetScene}
        onClose={() => setAssetModalOpen(false)}
        onSelect={handleSelectAsset}
      />

      <BlockLinkModal
        open={linkModalOpen}
        initialHref={linkModalInitialHref}
        hasSelection={linkModalHasSelection}
        onClose={() => setLinkModalOpen(false)}
        onConfirm={handleConfirmLink}
      />
    </div>
  );
}
