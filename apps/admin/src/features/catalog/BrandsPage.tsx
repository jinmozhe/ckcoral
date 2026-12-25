import type { BrandInput, BrandRead, BrandUpdate } from "@ckcoral/api-client";
import { EditOutlined, PlusOutlined } from "@ant-design/icons";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Form, Image, Input, Switch, Tag, App } from "antd";
import { RichTextEditor } from "@/components/RichTextEditor";
import { plainTextPreview } from "@/lib/text";
import { useState } from "react";

import { EditorModal } from "@/components/EditorModal";
import { PageFrame } from "@/components/PageFrame";
import { ResourceTable } from "@/components/ResourceTable";
import { BrandLogoPicker } from "@/components/Uploader";
import { canAccess, useCurrentAdmin } from "@/features/auth";
import { commerceApi } from "@/lib/api/commerce";

function BrandEditor({
  target,
  done,
  close,
}: {
  target: BrandRead | null;
  done: () => Promise<void>;
  close: () => void;
}) {
  const { message } = App.useApp();
  const [form] = Form.useForm();
  const [logoUrl, setLogoUrl] = useState<string | null>(target?.logo_url ?? null);

  return (
    <EditorModal
      title={target ? "编辑品牌" : "新建品牌"}
      onClose={close}
      onSave={async () => {
        const values = await form.validateFields();
        const rawLogo = values.logo_asset_id;
        const normalizedLogo =
          typeof rawLogo === "string" ? rawLogo.trim() || null : rawLogo ?? null;
        if (target) {
          const updatePayload: BrandUpdate = {
            name: values.name.trim(),
            description: values.description?.trim() || "",
            logo_asset_id: normalizedLogo,
            is_active: values.is_active ?? true,
            revision: target.revision,
            sort_order: target.sort_order,
          };
          await commerceApi.updateBrand(target.id, updatePayload);
        } else {
          const createPayload: BrandInput = {
            name: values.name.trim(),
            description: values.description?.trim() || "",
            logo_asset_id: normalizedLogo,
            is_active: values.is_active ?? true,
          };
          await commerceApi.createBrand(createPayload);
        }
        message.success("品牌资料已保存");
        await done();
        close();
      }}
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{
          name: target?.name ?? "",
          description: target?.description ?? "",
          logo_asset_id: target?.logo_asset_id ?? null,
          is_active: target?.is_active ?? true,
        }}
      >
        <Form.Item
          name="name"
          label="品牌名称"
          rules={[{ required: true, whitespace: true, max: 100 }]}
        >
          <Input maxLength={100} placeholder="例如：ckcoral 甄选" />
        </Form.Item>
        <Form.Item name="description" label="品牌描述">
          <RichTextEditor placeholder="品牌简介（选填）" minHeight={100} />
        </Form.Item>
        <Form.Item name="logo_asset_id" label="品牌 LOGO">
          <BrandLogoPicker
            url={logoUrl}
            onChange={(assetId, url) => {
              form.setFieldValue("logo_asset_id", assetId);
              setLogoUrl(url);
            }}
          />
        </Form.Item>
        <Form.Item name="is_active" label="启用状态" valuePropName="checked">
          <Switch />
        </Form.Item>
      </Form>
    </EditorModal>
  );
}

export function BrandsPage() {
  const admin = useCurrentAdmin();
  const client = useQueryClient();
  const [page, setPage] = useState(1);
  const [edit, setEdit] = useState<{ target: BrandRead | null }>();

  const allowed = canAccess(admin, "brands:read");
  const canCreate = canAccess(admin, "brands:create");
  const canUpdate = canAccess(admin, "brands:update");

  const query = useQuery({
    queryKey: ["commerce-brands", page],
    queryFn: () => commerceApi.brands(page),
    enabled: allowed,
  });

  const refresh = async () => {
    await client.invalidateQueries({ queryKey: ["commerce-brands"] });
  };

  return (
    <PageFrame title="品牌管理" description="维护商品品牌资料、LOGO 资产引用与启停状态。">
      {!allowed ? (
        <Alert type="warning" title="无权查看品牌列表" />
      ) : (
        <ResourceTable
          title="品牌列表"
          rows={query.data?.items ?? []}
          loading={query.isLoading}
          fetching={query.isFetching}
          error={query.error}
          retry={query.refetch}
          page={page}
          total={query.data?.total}
          onPage={setPage}
          toolbar={[
            canCreate && (
              <Button
                key="new"
                type="primary"
                icon={<PlusOutlined />}
                onClick={() => setEdit({ target: null })}
              >
                新建品牌
              </Button>
            ),
          ]}
          columns={[
            {
              title: "LOGO",
              dataIndex: "logo_url",
              width: 68,
              render: (_, row) =>
                row.logo_url ? (
                  <Image
                    src={row.logo_url}
                    alt={row.name}
                    width={36}
                    height={36}
                    style={{
                      objectFit: "contain",
                      borderRadius: 4,
                      border: "1px solid #f0f0f0",
                      display: "block",
                    }}
                  />
                ) : (
                  <span style={{ color: "#bbb" }}>-</span>
                ),
            },
            { title: "品牌名称", dataIndex: "name", ellipsis: true },
            {
              title: "描述",
              dataIndex: "description",
              ellipsis: true,
              render: (_, row) => plainTextPreview(row.description ?? "") || "-",
            },
            {
              title: "状态",
              render: (_, row) => (
                <Tag color={row.is_active ? "success" : "default"}>
                  {row.is_active ? "启用" : "停用"}
                </Tag>
              ),
            },
            {
              title: "版本",
              dataIndex: "revision",
              render: (v) => `v${v}`,
            },
            {
              title: "操作",
              width: "1%",
              render: (_, row) =>
                canUpdate ? (
                  <Button
                    icon={<EditOutlined />}
                    onClick={() => setEdit({ target: row })}
                  >
                    编辑
                  </Button>
                ) : null,
            },
          ]}
        />
      )}
      {edit && (
        <BrandEditor
          target={edit.target}
          close={() => setEdit(undefined)}
          done={refresh}
        />
      )}
    </PageFrame>
  );
}

export default BrandsPage;
