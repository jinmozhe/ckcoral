import type { AssetRead } from "@ckcoral/api-client";
import {
  DeleteOutlined,
  FolderOpenOutlined,
  PictureOutlined,
  UploadOutlined,
} from "@ant-design/icons";
import { Alert, App, Button, Flex, Image, Space, Typography, Upload, theme } from "antd";
import type { UploadProps } from "antd";
import { useRef, useState } from "react";

import { StandardConfirmModal } from "@/components/StandardConfirmModal";
import { AssetSelectModal } from "@/components/Uploader";
import { adminApi } from "@/lib/api/admin";
import { errorMessage } from "@/lib/api/http";

export type AdImagePickerProps = {
  value?: string | null;
  url?: string | null;
  width?: number | null;
  height?: number | null;
  recommendedSizeText?: string;
  onChange?: (assetId: string | null, url: string | null, width?: number | null, height?: number | null) => void;
  disabled?: boolean;
};

const ALLOWED_IMAGE_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
const MAX_UPLOAD_MB = 10;

export function AdImagePicker({
  value,
  url,
  width,
  height,
  recommendedSizeText,
  onChange,
  disabled = false,
}: AdImagePickerProps) {
  const { message } = App.useApp();
  const { token } = theme.useToken();
  const [uploading, setUploading] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [confirmRemove, setConfirmRemove] = useState(false);
  const [error, setError] = useState<string>();
  const busyRef = useRef(false);

  const handleUpload = async (file: globalThis.File) => {
    if (disabled || busyRef.current) return;
    if (!ALLOWED_IMAGE_TYPES.has(file.type)) {
      setError("仅支持 JPG、PNG 或 WebP 静态图片");
      return;
    }
    if (file.size > MAX_UPLOAD_MB * 1024 * 1024) {
      setError(`图片原图大小不能超过 ${MAX_UPLOAD_MB} MB`);
      return;
    }
    busyRef.current = true;
    setUploading(true);
    setError(undefined);
    try {
      const asset = await adminApi.uploadAsset(file, "product", "ad_banner");
      onChange?.(asset.id, asset.url, asset.width ?? null, asset.height ?? null);
      message.success("广告图片上传成功，已自动优化为 WebP");
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      busyRef.current = false;
      setUploading(false);
    }
  };

  const beforeUpload: UploadProps["beforeUpload"] = (file) => {
    void handleUpload(file as globalThis.File);
    return Upload.LIST_IGNORE;
  };

  const handleSelectAsset = (asset: AssetRead) => {
    if (asset.frame_count !== 1 || !asset.width || !asset.height) {
      setError("所选素材缺少有效静态图片尺寸元数据，请重新上传广告图片");
      return;
    }
    setError(undefined);
    onChange?.(asset.id, asset.url, asset.width, asset.height);
    message.success("已从素材库选择广告图片");
  };

  return (
    <Flex vertical gap={8}>
      <Flex align="center" gap={16} wrap="wrap">
        <div
          style={{
            width: 220,
            height: 92,
            borderRadius: token.borderRadiusLG,
            border: `1px dashed ${token.colorBorder}`,
            background: token.colorFillAlter,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            overflow: "hidden",
            flexShrink: 0,
          }}
        >
          {url ? (
            <Image
              src={url}
              alt="广告图片预览"
              width={220}
              height={92}
              style={{ objectFit: "cover", display: "block" }}
            />
          ) : (
            <Flex vertical align="center" gap={4}>
              <PictureOutlined style={{ fontSize: 22, color: token.colorTextQuaternary }} />
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                暂未选择广告图
              </Typography.Text>
            </Flex>
          )}
        </div>

        <Flex vertical gap={8}>
          <Space wrap>
            <Upload
              accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
              showUploadList={false}
              beforeUpload={beforeUpload}
              disabled={disabled || uploading}
            >
              <Button icon={<UploadOutlined />} loading={uploading} disabled={disabled}>
                {url ? "重新上传" : "上传图片"}
              </Button>
            </Upload>
            <Button
              icon={<FolderOpenOutlined />}
              disabled={disabled || uploading}
              onClick={() => setModalOpen(true)}
            >
              从素材库选择
            </Button>
            {url && !disabled && (
              <Button
                danger
                icon={<DeleteOutlined />}
                disabled={uploading}
                onClick={() => setConfirmRemove(true)}
              >
                移除
              </Button>
            )}
          </Space>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            支持 JPG、PNG、WebP 静态图，服务端自动优化至 1440px / 400KB 内。
            {recommendedSizeText ? ` ${recommendedSizeText}` : ""}
            {width && height ? ` 当前图尺寸：${width}×${height} px` : ""}
          </Typography.Text>
        </Flex>
      </Flex>

      {error && <Alert showIcon type="error" title={error} />}

      <AssetSelectModal
        open={modalOpen}
        title="选择广告图片素材"
        scene="product"
        selectedAssetId={value}
        onClose={() => setModalOpen(false)}
        onSelect={handleSelectAsset}
      />

      <StandardConfirmModal
        open={confirmRemove}
        title="确认移除广告图片"
        description="移除后当前广告草稿将清空已选图片（需重新选择图片后才能保存）；原图片文件仍保留在资产库。取消将保留当前已选图片。"
        loading={false}
        onCancel={() => setConfirmRemove(false)}
        onConfirm={async () => {
          onChange?.(null, null, null, null);
          setConfirmRemove(false);
        }}
      />
    </Flex>
  );
}
