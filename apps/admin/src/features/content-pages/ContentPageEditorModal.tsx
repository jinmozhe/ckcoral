import type { ContentPageCreate, ContentPageListItem, ContentPageUpdate } from "@ckcoral/api-client";
import { useQuery } from "@tanstack/react-query";
import { Alert, App, Col, Form, Input, InputNumber, Row, Select, Spin, Switch } from "antd";
import { useEffect } from "react";

import { EditorModal } from "@/components/EditorModal";
import { RichTextEditor } from "@/components/RichTextEditor";
import { contentPagesApi } from "@/lib/api/content-pages";
import { errorMessage } from "@/lib/api/http";

const SLUG_REGEX = /^[a-z][a-z0-9_-]{1,63}$/;

export const PAGE_CATEGORY_OPTIONS: { label: string; value: ContentPageListItem["category_code"] }[] = [
  { label: "法律协议", value: "legal" },
  { label: "会员权益", value: "membership" },
  { label: "帮助说明", value: "help" },
  { label: "通用单页", value: "general" },
];

export const PAGE_CATEGORY_LABELS: Record<ContentPageListItem["category_code"], string> = {
  legal: "法律协议",
  membership: "会员权益",
  help: "帮助说明",
  general: "通用单页",
};

export function ContentPageEditorModal({
  target,
  done,
  close,
}: {
  target: ContentPageListItem | null;
  done: () => Promise<void>;
  close: () => void;
}) {
  const { message } = App.useApp();
  const [form] = Form.useForm();
  const isEdit = Boolean(target);

  const detailQuery = useQuery({
    queryKey: ["content-page-detail", target?.id],
    queryFn: () => contentPagesApi.detail(target!.id),
    enabled: Boolean(target?.id),
  });

  useEffect(() => {
    if (!target) {
      form.resetFields();
      form.setFieldsValue({
        category_code: "general",
        is_active: true,
        sort_order: null,
        remark: "",
        content_html: "",
      });
      return;
    }
    if (detailQuery.data) {
      const detail = detailQuery.data;
      form.setFieldsValue({
        slug: detail.slug,
        category_code: detail.category_code,
        title: detail.title,
        content_html: detail.content_html,
        sort_order: detail.sort_order ?? null,
        is_active: detail.is_active,
        remark: detail.remark,
      });
    }
  }, [target, detailQuery.data, form]);

  const submit = async () => {
    if (isEdit && !detailQuery.data) {
      throw new Error("单页详情尚未加载完成，请稍后重试");
    }
    const values = await form.validateFields();
    const rawSort = values.sort_order;
    const sortOrder = rawSort === undefined || rawSort === null || rawSort === "" ? null : Number(rawSort);

    if (isEdit && detailQuery.data) {
      const payload: ContentPageUpdate = {
        revision: detailQuery.data.revision,
        category_code: values.category_code,
        title: String(values.title).trim(),
        content_html: String(values.content_html ?? ""),
        sort_order: sortOrder,
        is_active: Boolean(values.is_active),
        remark: String(values.remark ?? "").trim(),
      };
      await contentPagesApi.update(detailQuery.data.id, payload);
      message.success(`已更新独立单页「${payload.title}」`);
    } else {
      const payload: ContentPageCreate = {
        slug: String(values.slug).trim().toLowerCase(),
        category_code: values.category_code,
        title: String(values.title).trim(),
        content_html: String(values.content_html ?? ""),
        sort_order: sortOrder,
        is_active: Boolean(values.is_active),
        remark: String(values.remark ?? "").trim(),
      };
      await contentPagesApi.create(payload);
      message.success(`已创建独立单页「${payload.title}」`);
    }
    await done();
    close();
  };

  return (
    <EditorModal
      title={isEdit ? `编辑独立单页：${target?.slug ?? ""}` : "新建独立单页"}
      width={880}
      blocked={isEdit && (detailQuery.isLoading || detailQuery.isError)}
      onClose={close}
      onSave={submit}
    >
      {isEdit && detailQuery.isLoading ? (
        <div style={{ padding: "48px 0", textAlign: "center" }}>
          <Spin description="正在加载独立单页详情..." />
        </div>
      ) : isEdit && detailQuery.isError ? (
        <Alert
          showIcon
          type="error"
          title="加载独立单页详情失败"
          description={errorMessage(detailQuery.error)}
        />
      ) : (
        <Form form={form} layout="vertical">
          <Alert
            showIcon
            type="info"
            style={{ marginBottom: 16 }}
            title={
              isEdit
                ? `路径别名「${target?.slug ?? ""}」已锁定不可修改；当前内容版本 v${detailQuery.data?.version ?? target?.version ?? 1}，修改标题或正文后将自动递增版本号。`
                : "注册条款必须使用固定路径别名 term（分类选“法律协议”且启用），消费者注册时将自动校验并留痕当前条款版本。"
            }
          />
          <Row gutter={16}>
            <Col xs={24} md={12}>
              <Form.Item
                label="路径别名 (slug)"
                name="slug"
                rules={
                  isEdit
                    ? []
                    : [
                        { required: true, message: "请输入路径别名" },
                        {
                          pattern: SLUG_REGEX,
                          message: "须以小写字母开头，由 2 至 64 位小写字母、数字、下划线或短横线组成",
                        },
                      ]
                }
              >
                <Input disabled={isEdit} placeholder="例如：term 或 member-benefits" maxLength={64} />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item
                label="单页分类"
                name="category_code"
                rules={[{ required: true, message: "请选择单页分类" }]}
              >
                <Select options={PAGE_CATEGORY_OPTIONS} />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col xs={24} md={14}>
              <Form.Item
                label="单页标题"
                name="title"
                rules={[{ required: true, whitespace: true, message: "请输入单页标题" }]}
              >
                <Input placeholder="例如：會員注冊服務協議" maxLength={150} />
              </Form.Item>
            </Col>
            <Col xs={12} md={5}>
              <Form.Item label="排序权重" name="sort_order" tooltip="越小越靠前，留空排在最后">
                <InputNumber min={0} precision={0} style={{ width: "100%" }} placeholder="可选" />
              </Form.Item>
            </Col>
            <Col xs={12} md={5}>
              <Form.Item label="启用状态" name="is_active" valuePropName="checked">
                <Switch checkedChildren="启用" unCheckedChildren="停用" />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item label="单页正文" name="content_html">
            <RichTextEditor placeholder="请输入条款或单页正文内容" />
          </Form.Item>
          <Form.Item label="内部备注" name="remark">
            <Input placeholder="仅管理员可见的用途备注" maxLength={300} />
          </Form.Item>
        </Form>
      )}
    </EditorModal>
  );
}
