import type { CategoryInput, CategoryRead } from "@ckcoral/api-client";
import { EditOutlined, PlusOutlined, PoweroffOutlined, SettingOutlined } from "@ant-design/icons";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Form, Image, Input, InputNumber, Select, Space, Switch, Tag, Tooltip, App } from "antd";
import { useState } from "react";

import { CategoryTemplateDrawer } from "./CategoryTemplateDrawer";
import { PageFrame } from "@/components/PageFrame";
import { ResourceTable } from "@/components/ResourceTable";
import { EditorModal } from "@/components/EditorModal";
import { BrandLogoPicker } from "@/components/Uploader";
import { RichTextEditor } from "@/components/RichTextEditor";
import { canAccess, useCurrentAdmin } from "@/features/auth";
import { commerceApi } from "@/lib/api/commerce";
import { errorMessage } from "@/lib/api/http";
import { useLockedMutation } from "@/lib/useLockedMutation";
import { plainTextPreview } from "@/lib/text";

type CategoryPurchaseMode = NonNullable<CategoryInput["purchase_mode"]>;

const PURCHASE_MODE_OPTIONS: { label: string; value: CategoryPurchaseMode }[] = [
  { label: "单件直购（一物一拍，拍下自动下架）", value: "single_direct" },
  { label: "正常物品（多件库存，售罄显示 0 不下架，补货自动可买）", value: "normal_goods" },
];

function formatPointsEarnRatio(value: string | number | undefined): string {
  const parsed = Number(value ?? 0);
  if (!Number.isFinite(parsed) || parsed <= 0) return "不赠分";
  return `${Number(parsed.toFixed(4))}`;
}

function CategoryEditor({
  target,
  rows,
  done,
  close,
}: {
  target: CategoryRead | null;
  rows: CategoryRead[];
  done: () => Promise<void>;
  close: () => void;
}) {
  const { message } = App.useApp();
  const [form] = Form.useForm<CategoryInput>();
  // 图标预览 URL（仅用于 Picker 显示，不存入 Form）
  const [iconUrl, setIconUrl] = useState<string | null>(target?.icon_url ?? null);

  return (
    <EditorModal
      title={target ? "编辑商品分类" : "新建商品分类"}
      onClose={close}
      onSave={async () => {
        const values = await form.validateFields();
        const ratio = Number(values.points_earn_ratio ?? 0);
        const input: CategoryInput = {
          ...values,
          parent_id: values.parent_id ?? null,
          icon_asset_id: values.icon_asset_id ?? null,
          description: values.description ?? "",
          purchase_mode: values.purchase_mode ?? "single_direct",
          points_earn_ratio: Number.isFinite(ratio) ? ratio.toFixed(4) : "0.0000",
        };
        if (target) await commerceApi.updateCategory(target.id, { ...input, revision: target.revision });
        else await commerceApi.createCategory(input);
        message.success("分类已保存");
        await done();
        close();
      }}
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{
          name: target?.name ?? "",
          parent_id: target?.parent_id ?? null,
          icon_asset_id: target?.icon_asset_id ?? null,
          description: target?.description ?? "",
          purchase_mode: target?.purchase_mode ?? "single_direct",
          points_earn_ratio: target?.points_earn_ratio ? Number(target.points_earn_ratio) : 0,
          sort_order: target?.sort_order ?? null,
          is_active: target?.is_active ?? true,
        }}
      >
        <Form.Item name="name" label="分类名称" rules={[{ required: true, whitespace: true, max: 100 }]}>
          <Input maxLength={100} />
        </Form.Item>
        <Form.Item name="parent_id" label="上级分类">
          <Select
            allowClear
            placeholder="顶级分类"
            options={rows
              .filter((row) => row.id !== target?.id)
              .map((row) => ({ value: row.id, label: row.name }))}
            onChange={(parentId: string | undefined) => {
              // 新建子分类时默认带出父分类销售类型与积分比率，允许管理员独立调整
              if (!target && parentId) {
                const parent = rows.find((item) => item.id === parentId);
                if (parent) {
                  form.setFieldsValue({
                    purchase_mode: parent.purchase_mode ?? "single_direct",
                    points_earn_ratio: parent.points_earn_ratio ? Number(parent.points_earn_ratio) : 0,
                  });
                }
              }
            }}
          />
        </Form.Item>
        <Form.Item
          name="purchase_mode"
          label="商品类型"
          rules={[{ required: true, message: "请选择分类商品类型" }]}
          extra="以商品主分类设置为准，子分类可独立配置；从正常物品切回单件直购前需先清理多件库存与多件待交易单。"
        >
          <Select options={PURCHASE_MODE_OPTIONS} />
        </Form.Item>
        <Form.Item
          name="points_earn_ratio"
          label="积分兑换比率"
          rules={[{ required: true, message: "请填写积分兑换比率" }]}
          extra="成交实付每 1 HKD 赠送的积分数（如 0.1 表示实付 100 HKD 赠 10 积分，0 表示不赠分）。"
        >
          <InputNumber min={0} max={10} step={0.01} precision={4} style={{ width: "100%" }} />
        </Form.Item>
        {/* 分类图标 */}
        <Form.Item name="icon_asset_id" label="分类图标" extra="建议上传正方形图标，推荐尺寸 80×80px">
          <BrandLogoPicker
            url={iconUrl}
            onChange={(assetId, url) => {
              form.setFieldValue("icon_asset_id", assetId);
              setIconUrl(url);
            }}
          />
        </Form.Item>
        {/* 分类简述 */}
        <Form.Item name="description" label="分类简述">
          <RichTextEditor placeholder="分类简要说明（选填）" minHeight={100} />
        </Form.Item>
        <Form.Item name="sort_order" label="排序权重" extra="值越小越靠前，不填则自动排最后">
          <InputNumber min={0} precision={0} style={{ width: "100%" }} />
        </Form.Item>
        <Form.Item name="is_active" label="启用" valuePropName="checked">
          <Switch />
        </Form.Item>
        <Alert type="info" title="分类最多三级；停用上级分类会使其下商品不可售。" />
      </Form>
    </EditorModal>
  );
}

export function CategoriesPage() {
  const { message } = App.useApp();
  const admin = useCurrentAdmin();
  const client = useQueryClient();
  const allowed = canAccess(admin, "product-categories:read");
  const write = canAccess(admin, "product-categories:update");
  const canReadAttributes = canAccess(admin, "spec-attributes:read");
  const query = useQuery({ queryKey: ["commerce-categories"], queryFn: commerceApi.categories, enabled: allowed });
  const [edit, setEdit] = useState<{ target: CategoryRead | null }>();
  const [templateCategory, setTemplateCategory] = useState<CategoryRead>();
  const [selected, setSelected] = useState<CategoryRead[]>([]);
  const refresh = async () => { await client.invalidateQueries({ queryKey: ["commerce-categories"] }); };
  const batch = useLockedMutation({
    mutationFn: (active: boolean) =>
      commerceApi.categoriesStatus({ targets: selected.map(({ id, revision }) => ({ id, revision })), is_active: active }),
    onSuccess: async () => { message.success("分类状态已更新"); setSelected([]); await refresh(); },
    onError: (error) => message.error(errorMessage(error)),
  });

  return (
    <PageFrame title="商品分类" description="维护分类层级、商品类型（单件直购/正常物品）、积分兑换比率、图标、简述、排序与可售状态。">
      {!allowed ? (
        <Alert type="warning" title="无权查看商品分类" />
      ) : (
        <ResourceTable
          title="商品分类"
          rows={query.data ?? []}
          loading={query.isLoading}
          fetching={query.isFetching}
          error={query.error}
          retry={query.refetch}
          selection={
            write
              ? { keys: selected.map((row) => row.id), onChange: (_, rows) => setSelected(rows), disabled: batch.isPending }
              : undefined
          }
          toolbar={[
            write && (
              <Space key="batch">
                <Button icon={<PoweroffOutlined />} disabled={!selected.length || batch.isPending} onClick={() => batch.mutate(true)}>批量启用</Button>
                <Button icon={<PoweroffOutlined />} disabled={!selected.length || batch.isPending} onClick={() => batch.mutate(false)}>批量停用</Button>
              </Space>
            ),
            canAccess(admin, "product-categories:create") && (
              <Button key="new" type="primary" icon={<PlusOutlined />} onClick={() => setEdit({ target: null })}>新建分类</Button>
            ),
          ]}
          columns={[
            {
              title: "图标",
              dataIndex: "icon_url",
              width: 60,
              render: (_, row) =>
                row.icon_url ? (
                  <Image src={row.icon_url} width={36} height={36} style={{ objectFit: "cover", borderRadius: 4 }} preview={false} />
                ) : (
                  <span style={{ color: "#bbb" }}>-</span>
                ),
            },
            { title: "名称", dataIndex: "name", ellipsis: true },
            { title: "上级分类", render: (_, row) => query.data?.find((item) => item.id === row.parent_id)?.name ?? "顶级分类" },
            {
              title: "商品类型",
              dataIndex: "purchase_mode",
              render: (_, row) =>
                row.purchase_mode === "normal_goods" ? (
                  <Tag color="cyan">正常物品</Tag>
                ) : (
                  <Tag color="blue">单件直购</Tag>
                ),
            },
            {
              title: "积分兑换比率",
              dataIndex: "points_earn_ratio",
              render: (_, row) => formatPointsEarnRatio(row.points_earn_ratio),
            },
            {
              title: "简述",
              dataIndex: "description",
              ellipsis: true,
              render: (_, row) => plainTextPreview(row.description ?? "") || "-",
            },
            { title: "排序", render: (_: unknown, row: CategoryRead) => row.sort_order ?? "-" },
            { title: "状态", render: (_, row) => <Tag color={row.is_active ? "success" : "default"}>{row.is_active ? "启用" : "停用"}</Tag> },
            {
              title: "操作",
              width: "1%",
              render: (_, row) => (
                <Space size={4}>
                  {canReadAttributes ? (
                    <Button icon={<SettingOutlined />} disabled={batch.isPending} onClick={() => setTemplateCategory(row)}>属性模板</Button>
                  ) : (
                    <Tooltip title="需要规格属性库查看权限">
                      <span><Button icon={<SettingOutlined />} disabled>属性模板</Button></span>
                    </Tooltip>
                  )}
                  {write && (
                    <Button icon={<EditOutlined />} disabled={batch.isPending} onClick={() => setEdit({ target: row })}>编辑</Button>
                  )}
                </Space>
              ),
            },
          ]}
        />
      )}
      {edit && <CategoryEditor target={edit.target} rows={query.data ?? []} close={() => setEdit(undefined)} done={refresh} />}
      {templateCategory && <CategoryTemplateDrawer category={templateCategory} canUpdate={write} close={() => setTemplateCategory(undefined)} done={refresh} />}
    </PageFrame>
  );
}

export default CategoriesPage;
