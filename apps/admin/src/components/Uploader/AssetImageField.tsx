import { DeleteOutlined, FolderOpenOutlined } from "@ant-design/icons";
import { Button, Image, Space, Typography } from "antd";
import { useState } from "react";
import { StandardConfirmModal } from "@/components/StandardConfirmModal";
import { AssetSelectModal } from "./AssetSelectModal";

export function AssetImageField({ value, onChange, initialUrl, disabled = false }: {
  value?: string | null;
  onChange?: (value: string | null) => void;
  initialUrl?: string | null;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [remove, setRemove] = useState(false);
  const [preview, setPreview] = useState<{ id: string; url: string }>();
  const url = preview && preview.id === value ? preview.url : initialUrl;
  return <Space orientation="vertical" size={4}>
    {value && (url ? <Image src={url} width={48} height={48} alt="所选商品图片" /> : <Typography.Text>已绑定图片</Typography.Text>)}
    <Space>
      <Button size="small" icon={<FolderOpenOutlined />} disabled={disabled} onClick={() => setOpen(true)}>选择图片</Button>
      {value && <Button size="small" danger icon={<DeleteOutlined />} disabled={disabled} onClick={() => setRemove(true)}>移除</Button>}
    </Space>
    {open && <AssetSelectModal open scene="product" selectedAssetId={value} onClose={() => setOpen(false)} onSelect={(asset) => {
      setPreview({ id: asset.id, url: asset.thumb_url ?? asset.url }); onChange?.(asset.id);
    }} />}
    <StandardConfirmModal open={remove} title="移除图片关联" description="保存后解除图片关联，素材文件仍保留；取消保留当前草稿。" loading={false} onCancel={() => setRemove(false)} onConfirm={async () => {
      onChange?.(null); setPreview(undefined); setRemove(false);
    }} />
  </Space>;
}
