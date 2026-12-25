import type { CategoryRead, ProductRead } from "@ckcoral/api-client";
import { useQuery } from "@tanstack/react-query";
import {
  Alert,
  Form,
  Input,
  Modal,
  Radio,
  Select,
  Space,
  Tag,
  TreeSelect,
  Typography,
} from "antd";
import { useEffect, useMemo, useState } from "react";

import { commerceApi } from "@/lib/api/commerce";
import { MINIAPP_PAGE_PRESETS } from "@/lib/miniapp-pages";

type LinkMode = "preset" | "product" | "category" | "custom";

type CategoryTreeNode = {
  title: string;
  value: string;
  key: string;
  children?: CategoryTreeNode[];
};

const PRODUCT_STATUS_LABELS: Record<ProductRead["status"], { text: string; color: string }> = {
  on_sale: { text: "上架中", color: "success" },
  draft: { text: "草稿", color: "default" },
  off_sale: { text: "已下架", color: "warning" },
};

function buildCategoryTree(rows: CategoryRead[]): CategoryTreeNode[] {
  const byParent = new Map<string | null, CategoryRead[]>();
  for (const row of rows) {
    const parentKey = row.parent_id ?? null;
    const list = byParent.get(parentKey) ?? [];
    list.push(row);
    byParent.set(parentKey, list);
  }
  const visit = (parentId: string | null): CategoryTreeNode[] => {
    const list = byParent.get(parentId) ?? [];
    return list.map((item) => {
      const children = visit(item.id);
      return {
        key: item.id,
        value: item.id,
        title: item.is_active ? item.name : `${item.name}（已停用）`,
        ...(children.length ? { children } : {}),
      };
    });
  };
  return visit(null);
}

export type BlockLinkModalProps = {
  open: boolean;
  initialHref?: string;
  /** 当前编辑器是否存在选中文字或选中图片；无选区时需要同时输入链接文字 */
  hasSelection: boolean;
  onClose: () => void;
  onConfirm: (result: { href: string; text?: string }) => void;
};

function inferInitialMode(href?: string): LinkMode {
  if (!href) return "preset";
  if (MINIAPP_PAGE_PRESETS.some((item) => item.value === href)) return "preset";
  return "custom";
}

export function BlockLinkModal({
  open,
  initialHref,
  hasSelection,
  onClose,
  onConfirm,
}: BlockLinkModalProps) {
  const [form] = Form.useForm<{
    mode: LinkMode;
    presetPath?: string;
    productId?: string;
    categoryId?: string;
    customHref?: string;
    linkText?: string;
  }>();
  const [mode, setMode] = useState<LinkMode>("preset");
  const [productKeyword, setProductKeyword] = useState("");

  useEffect(() => {
    if (!open) return;
    const nextMode = inferInitialMode(initialHref);
    setMode(nextMode);
    setProductKeyword("");
    form.resetFields();
    form.setFieldsValue({
      mode: nextMode,
      presetPath: nextMode === "preset" ? initialHref : undefined,
      customHref: nextMode === "custom" ? initialHref : undefined,
      linkText: "",
    });
  }, [open, initialHref, form]);

  const productsQuery = useQuery({
    queryKey: ["block-link-products", productKeyword],
    queryFn: () => commerceApi.products({ page: 1, search: productKeyword || undefined }),
    enabled: open && mode === "product",
  });

  const categoriesQuery = useQuery({
    queryKey: ["block-link-categories"],
    queryFn: () => commerceApi.categories(),
    enabled: open && mode === "category",
  });

  const productOptions = useMemo(() => {
    const items = productsQuery.data?.items ?? [];
    return items.map((item) => {
      const statusMeta = PRODUCT_STATUS_LABELS[item.status];
      return {
        value: item.id,
        label: (
          <Space size={6}>
            <span>{item.name}</span>
            <Tag color={statusMeta.color} style={{ marginInlineEnd: 0 }}>
              {statusMeta.text}
            </Tag>
          </Space>
        ),
        rawName: item.name,
      };
    });
  }, [productsQuery.data?.items]);

  const categoryTreeData = useMemo(
    () => buildCategoryTree(categoriesQuery.data ?? []),
    [categoriesQuery.data],
  );

  const handleOk = async () => {
    const values = await form.validateFields();
    let href = "";
    let fallbackText = "";

    if (values.mode === "preset") {
      href = (values.presetPath ?? "").trim();
      const matched = MINIAPP_PAGE_PRESETS.find((item) => item.value === href);
      fallbackText = matched ? (matched.label.split(" (")[0] ?? "查看详情") : "查看详情";
    } else if (values.mode === "product") {
      const productId = (values.productId ?? "").trim();
      href = `/subpackages/catalog/detail/index?id=${encodeURIComponent(productId)}`;
      const matched = productOptions.find((item) => item.value === productId);
      fallbackText = matched?.rawName ?? "查看商品";
    } else if (values.mode === "category") {
      const categoryId = (values.categoryId ?? "").trim();
      href = `/pages/category/index?categoryId=${encodeURIComponent(categoryId)}`;
      const matched = (categoriesQuery.data ?? []).find((item) => item.id === categoryId);
      fallbackText = matched?.name ?? "浏览分类";
    } else {
      href = (values.customHref ?? "").trim();
      fallbackText = "点击查看";
    }

    const finalText = hasSelection ? undefined : (values.linkText?.trim() || fallbackText);
    onConfirm({ href, text: finalText });
  };

  return (
    <Modal
      open={open}
      title={initialHref ? "编辑链接" : "插入链接"}
      width={560}
      destroyOnHidden
      okText="确定"
      cancelText="取消"
      onCancel={onClose}
      onOk={() => {
        void handleOk();
      }}
    >
      <Form form={form} layout="vertical" style={{ marginTop: 12 }}>
        <Form.Item label="链接目标方式" name="mode" initialValue="preset">
          <Radio.Group
            optionType="button"
            buttonStyle="solid"
            onChange={(event) => {
              const next = event.target.value as LinkMode;
              setMode(next);
            }}
            options={[
              { label: "常用小程序页", value: "preset" },
              { label: "绑定商品", value: "product" },
              { label: "绑定商品分类", value: "category" },
              { label: "自定义地址", value: "custom" },
            ]}
          />
        </Form.Item>

        {mode === "preset" && (
          <Form.Item
            label="选择小程序页面"
            name="presetPath"
            rules={[{ required: true, message: "请选择小程序页面" }]}
          >
            <Select
              showSearch
              placeholder="选择要跳转的小程序常用页面"
              options={MINIAPP_PAGE_PRESETS}
              optionFilterProp="label"
            />
          </Form.Item>
        )}

        {mode === "product" && (
          <Form.Item
            label="选择目标商品"
            name="productId"
            rules={[{ required: true, message: "请选择目标商品" }]}
          >
            <Select
              showSearch
              filterOption={false}
              loading={productsQuery.isFetching}
              placeholder="输入商品名称搜索并选择"
              onSearch={setProductKeyword}
              options={productOptions}
            />
          </Form.Item>
        )}

        {mode === "category" && (
          <Form.Item
            label="选择目标商品分类"
            name="categoryId"
            rules={[{ required: true, message: "请选择目标商品分类" }]}
          >
            <TreeSelect
              showSearch
              treeDefaultExpandAll
              loading={categoriesQuery.isFetching}
              placeholder="选择要跳转的商品分类"
              treeData={categoryTreeData}
              treeNodeFilterProp="title"
            />
          </Form.Item>
        )}

        {mode === "custom" && (
          <>
            <Form.Item
              label="目标地址"
              name="customHref"
              rules={[
                { required: true, message: "请输入目标地址" },
                {
                  validator: async (_, value: string | undefined) => {
                    const cleaned = (value ?? "").trim();
                    if (!cleaned) return;
                    if (!cleaned.startsWith("/") && !cleaned.toLowerCase().startsWith("https://")) {
                      throw new Error("仅支持以 / 开头的小程序站内路径或 https:// 外部链接");
                    }
                  },
                },
              ]}
            >
              <Input placeholder="例如 /subpackages/service/help/index 或 https://example.com" />
            </Form.Item>
            <Alert
              showIcon
              type="info"
              style={{ marginBottom: 16 }}
              title="站内路径将在小程序内直接跳转；外部 https:// 链接受微信平台限制，用户点击时将自动复制链接并提示在浏览器中打开。"
            />
          </>
        )}

        {!hasSelection && (
          <Form.Item
            label="链接显示文字"
            name="linkText"
            extra={
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                当前未选中文字或图片；留空将自动使用目标名称作为链接文案。若要给图片加链接，请先单击选中编辑器中的图片再点“链接”。
              </Typography.Text>
            }
          >
            <Input maxLength={80} placeholder="例如：查看活动详情" />
          </Form.Item>
        )}
      </Form>
    </Modal>
  );
}
