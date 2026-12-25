import type { AdCategoryRead, AdInput, AdRead, AdUpdate, CategoryRead, ProductRead } from "@ckcoral/api-client";
import { useQuery } from "@tanstack/react-query";
import {
  Alert,
  App,
  Col,
  Form,
  Input,
  InputNumber,
  Radio,
  Row,
  Select,
  Space,
  Switch,
  Tag,
  TreeSelect,
  Typography,
} from "antd";
import { useEffect, useMemo, useState } from "react";

import { EditorModal } from "@/components/EditorModal";
import { advertisingApi } from "@/lib/api/advertising";
import { commerceApi } from "@/lib/api/commerce";
import { AdImagePicker } from "./AdImagePicker";
import {
  AD_AUDIENCE_OPTIONS,
  AD_LAYOUT_LABELS,
  AD_LINK_TYPE_OPTIONS,
  MINIAPP_PAGE_PRESETS,
  datetimeLocalInputToIso,
  isoToDatetimeLocalInput,
} from "./constants";

type CategoryTreeNode = {
  title: string;
  value: string;
  key: string;
  children?: CategoryTreeNode[];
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

const PRODUCT_STATUS_LABELS: Record<ProductRead["status"], { text: string; color: string }> = {
  on_sale: { text: "上架中", color: "success" },
  draft: { text: "草稿", color: "default" },
  off_sale: { text: "已下架", color: "warning" },
};

export function AdEditorModal({
  target,
  categories,
  defaultCategoryId,
  done,
  close,
}: {
  target: AdRead | null;
  categories: AdCategoryRead[];
  defaultCategoryId?: string;
  done: () => Promise<void>;
  close: () => void;
}) {
  const { message } = App.useApp();
  const [form] = Form.useForm();
  const [imageState, setImageState] = useState<{
    url: string | null;
    width: number | null;
    height: number | null;
  }>({
    url: target?.image_url ?? null,
    width: target?.image_width ?? null,
    height: target?.image_height ?? null,
  });
  const [productKeyword, setProductKeyword] = useState("");
  const linkType = Form.useWatch<AdRead["link_type"]>("link_type", form) ?? target?.link_type ?? "none";
  const selectedCategoryId = Form.useWatch<string | undefined>("category_id", form);

  const selectedAdCategory = useMemo(
    () => categories.find((item) => item.id === selectedCategoryId),
    [categories, selectedCategoryId],
  );

  const recommendedSizeText = useMemo(() => {
    if (!selectedAdCategory) return undefined;
    const parts: string[] = [`当前分类形态：${AD_LAYOUT_LABELS[selectedAdCategory.layout_type]}`];
    if (selectedAdCategory.recommended_width && selectedAdCategory.recommended_height) {
      parts.push(`建议尺寸：${selectedAdCategory.recommended_width}×${selectedAdCategory.recommended_height} px`);
    }
    return parts.join("，");
  }, [selectedAdCategory]);

  const productsQuery = useQuery({
    queryKey: ["ad-editor-products", productKeyword],
    queryFn: () => commerceApi.products({ page: 1, search: productKeyword || undefined }),
    enabled: linkType === "product",
  });

  const productCategoriesQuery = useQuery({
    queryKey: ["ad-editor-product-categories"],
    queryFn: () => commerceApi.categories(),
    enabled: linkType === "category",
  });

  const productOptions = useMemo(() => {
    const items = productsQuery.data?.items ?? [];
    const options = items.map((item) => {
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
        searchLabel: item.name,
      };
    });
    if (
      target?.target_product_id &&
      !options.some((opt) => opt.value === target.target_product_id)
    ) {
      options.unshift({
        value: target.target_product_id,
        label: <span>{target.target_product_name ?? target.target_product_id}</span>,
        searchLabel: target.target_product_name ?? target.target_product_id,
      });
    }
    return options;
  }, [productsQuery.data?.items, target?.target_product_id, target?.target_product_name]);

  const categoryTreeData = useMemo(
    () => buildCategoryTree(productCategoriesQuery.data ?? []),
    [productCategoriesQuery.data],
  );

  useEffect(() => {
    if (linkType === "none") {
      form.setFieldsValue({
        target_product_id: null,
        target_category_id: null,
        link_value: null,
      });
    } else if (linkType === "product") {
      form.setFieldsValue({ target_category_id: null, link_value: null });
    } else if (linkType === "category") {
      form.setFieldsValue({ target_product_id: null, link_value: null });
    } else if (linkType === "miniapp_page") {
      form.setFieldsValue({ target_product_id: null, target_category_id: null });
    }
  }, [linkType, form]);

  return (
    <EditorModal
      title={target ? "编辑广告" : "新建广告"}
      width={760}
      onClose={close}
      onSave={async () => {
        const values = await form.validateFields();
        const startsAt = datetimeLocalInputToIso(values.starts_at_local);
        const endsAt = datetimeLocalInputToIso(values.ends_at_local);
        if (startsAt && endsAt && new Date(endsAt).getTime() <= new Date(startsAt).getTime()) {
          form.setFields([{ name: "ends_at_local", errors: ["定时失效时间必须晚于定时生效时间"] }]);
          return;
        }
        const currentLinkType: AdInput["link_type"] = values.link_type ?? "none";
        const basePayload: AdInput = {
          category_id: values.category_id,
          title: values.title.trim(),
          subtitle: values.subtitle?.trim() || null,
          image_asset_id: values.image_asset_id,
          bg_color: values.bg_color?.trim() || null,
          link_type: currentLinkType,
          target_product_id: currentLinkType === "product" ? values.target_product_id : null,
          target_category_id: currentLinkType === "category" ? values.target_category_id : null,
          link_value: currentLinkType === "miniapp_page" ? values.link_value?.trim() || null : null,
          audience_type: values.audience_type ?? "all",
          starts_at: startsAt,
          ends_at: endsAt,
          sort_order: values.sort_order ?? null,
          is_active: values.is_active ?? true,
          remark: values.remark?.trim() || "",
        };
        if (target) {
          const updatePayload: AdUpdate = { ...basePayload, revision: target.revision };
          await advertisingApi.updateAd(target.id, updatePayload);
        } else {
          await advertisingApi.createAd(basePayload);
        }
        message.success(target ? "广告已更新" : "广告已创建");
        await done();
        close();
      }}
    >
      {!categories.length && (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 16 }}
          title="尚未创建任何广告分类"
          description="请先前往“运营中心 / 广告分类”新建至少一个广告分类（如编码 home、mine），再回来添加广告。"
        />
      )}

      <Form
        form={form}
        layout="vertical"
        initialValues={{
          category_id: target?.category_id ?? defaultCategoryId ?? categories[0]?.id,
          title: target?.title ?? "",
          subtitle: target?.subtitle ?? "",
          image_asset_id: target?.image_asset_id ?? null,
          bg_color: target?.bg_color ?? "",
          link_type: target?.link_type ?? "none",
          target_product_id: target?.target_product_id ?? null,
          target_category_id: target?.target_category_id ?? null,
          link_value: target?.link_value ?? "",
          audience_type: target?.audience_type ?? "all",
          starts_at_local: isoToDatetimeLocalInput(target?.starts_at),
          ends_at_local: isoToDatetimeLocalInput(target?.ends_at),
          sort_order: target?.sort_order ?? null,
          is_active: target?.is_active ?? true,
          remark: target?.remark ?? "",
        }}
      >
        <Row gutter={16}>
          <Col span={12}>
            <Form.Item
              name="category_id"
              label="所属广告分类"
              rules={[{ required: true, message: "请选择所属广告分类" }]}
            >
              <Select
                placeholder="请选择广告分类"
                showSearch
                optionFilterProp="label"
                options={categories.map((cat) => ({
                  value: cat.id,
                  label: `${cat.name}（${cat.code}）${cat.is_active ? "" : " [已停用]"}`,
                }))}
              />
            </Form.Item>
          </Col>
          <Col span={12}>
            <Form.Item
              name="title"
              label="广告标题"
              rules={[{ required: true, whitespace: true, max: 120, message: "请输入广告标题" }]}
            >
              <Input maxLength={120} placeholder="例如：春季积分专享特惠" />
            </Form.Item>
          </Col>
        </Row>

        <Row gutter={16}>
          <Col span={14}>
            <Form.Item name="subtitle" label="副标题 / 角标（选填）" rules={[{ max: 120 }]}>
              <Input maxLength={120} placeholder="用于辅助说明或无障碍提示，纯图广告可留空" />
            </Form.Item>
          </Col>
          <Col span={10}>
            <Form.Item
              name="bg_color"
              label="占位背景色（选填）"
              rules={[
                {
                  pattern: /^$|^#[0-9A-Fa-f]{6}$/,
                  message: "请输入 6 位十六进制色值，例如 #253E77",
                },
              ]}
            >
              <Input maxLength={16} placeholder="例如 #253E77，留空使用默认底色" />
            </Form.Item>
          </Col>
        </Row>

        <Form.Item
          name="image_asset_id"
          label="广告图片"
          rules={[{ required: true, message: "请上传或选择广告图片" }]}
        >
          <AdImagePicker
            url={imageState.url}
            width={imageState.width}
            height={imageState.height}
            recommendedSizeText={recommendedSizeText}
            onChange={(assetId, nextUrl, nextWidth, nextHeight) => {
              form.setFieldValue("image_asset_id", assetId);
              setImageState({
                url: nextUrl,
                width: nextWidth ?? null,
                height: nextHeight ?? null,
              });
            }}
          />
        </Form.Item>

        <Form.Item name="link_type" label="跳转类型">
          <Radio.Group options={AD_LINK_TYPE_OPTIONS} optionType="button" buttonStyle="solid" />
        </Form.Item>

        {linkType === "product" && (
          <Form.Item
            name="target_product_id"
            label="绑定跳转商品"
            extra="公开展示时自动校验商品上架及分类状态；若商品下架前台将自动隐藏该广告。"
            rules={[{ required: true, message: "请选择要跳转的商品" }]}
          >
            <Select
              showSearch
              allowClear
              filterOption={false}
              placeholder="输入商品名称关键词搜索"
              onSearch={(val) => setProductKeyword(val.trim())}
              loading={productsQuery.isFetching}
              options={productOptions}
              notFoundContent={productsQuery.isFetching ? "正在搜索商品..." : "暂无匹配商品"}
            />
          </Form.Item>
        )}

        {linkType === "category" && (
          <Form.Item
            name="target_category_id"
            label="绑定商品分类"
            extra="点击广告将切换至小程序分类页并自动定位到所选商品分类。"
            rules={[{ required: true, message: "请选择要跳转的商品分类" }]}
          >
            <TreeSelect
              showSearch
              allowClear
              treeDefaultExpandAll
              treeNodeFilterProp="title"
              placeholder="请选择商品分类"
              loading={productCategoriesQuery.isLoading}
              treeData={categoryTreeData}
            />
          </Form.Item>
        )}

        {linkType === "miniapp_page" && (
          <>
            <Form.Item label="常用小程序页面快捷选择">
              <Select
                allowClear
                placeholder="可先选择一个内置页面，自动填入下方路径输入框"
                options={MINIAPP_PAGE_PRESETS}
                onChange={(presetValue) => {
                  if (presetValue) {
                    form.setFieldValue("link_value", presetValue);
                  }
                }}
              />
            </Form.Item>
            <Form.Item
              name="link_value"
              label="小程序页面路径"
              extra="仅支持以 /pages/ 或 /subpackages/ 开头的已注册站内路径，可附加查询参数。"
              rules={[{ required: true, whitespace: true, max: 500, message: "请输入小程序页面路径" }]}
            >
              <Input maxLength={500} placeholder="例如 /subpackages/finance/points/index" />
            </Form.Item>
          </>
        )}

        <Row gutter={16}>
          <Col span={12}>
            <Form.Item
              name="starts_at_local"
              label="定时生效时间（选填）"
              extra="留空表示保存并启用后立即生效"
            >
              <Input type="datetime-local" />
            </Form.Item>
          </Col>
          <Col span={12}>
            <Form.Item
              name="ends_at_local"
              label="定时失效时间（选填）"
              extra="留空表示长期有效；到期后自动下线"
            >
              <Input type="datetime-local" />
            </Form.Item>
          </Col>
        </Row>

        <Row gutter={16}>
          <Col span={10}>
            <Form.Item name="audience_type" label="展示人群定向">
              <Select options={AD_AUDIENCE_OPTIONS} />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="sort_order" label="排序权重（选填）" extra="越小越靠前，留空排最后">
              <InputNumber min={0} max={1000000} precision={0} style={{ width: "100%" }} placeholder="自动排最后" />
            </Form.Item>
          </Col>
          <Col span={6}>
            <Form.Item name="is_active" label="启用状态" valuePropName="checked">
              <Switch checkedChildren="启用" unCheckedChildren="停用" />
            </Form.Item>
          </Col>
        </Row>

        <Form.Item name="remark" label="内部运营备注（选填）" rules={[{ max: 300 }]}>
          <Input maxLength={300} placeholder="仅后台管理可见，例如活动批次或需求对接人" />
        </Form.Item>

        {target?.invalid_reason && (
          <Typography.Text type="danger">
            当前目标失效原因：{target.invalid_reason}
          </Typography.Text>
        )}
      </Form>
    </EditorModal>
  );
}
