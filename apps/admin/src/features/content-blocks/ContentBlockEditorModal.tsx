import type { ContentBlockCreate, ContentBlockListItem, ContentBlockUpdate } from "@ckcoral/api-client";
import { useQuery } from "@tanstack/react-query";
import { Alert, App, Col, Form, Input, Row, Spin, Switch } from "antd";
import { useEffect } from "react";

import { EditorModal } from "@/components/EditorModal";
import { contentBlocksApi } from "@/lib/api/content-blocks";
import { errorMessage } from "@/lib/api/http";
import { BlockRichTextEditor } from "./BlockRichTextEditor";
import { datetimeLocalInputToIso, isoToDatetimeLocalInput } from "./constants";

const CODE_REGEX = /^[a-z][a-z0-9_-]{1,63}$/;

export function ContentBlockEditorModal({
  target,
  done,
  close,
}: {
  target: ContentBlockListItem | null;
  done: () => Promise<void>;
  close: () => void;
}) {
  const { message } = App.useApp();
  const [form] = Form.useForm();
  const isEdit = Boolean(target);

  const detailQuery = useQuery({
    queryKey: ["content-block-detail", target?.id],
    queryFn: () => contentBlocksApi.detail(target!.id),
    enabled: Boolean(target?.id),
  });

  useEffect(() => {
    if (!target) {
      form.resetFields();
      form.setFieldsValue({
        is_active: true,
        description: "",
        remark: "",
        content_html: "",
      });
      return;
    }
    if (detailQuery.data) {
      const detail = detailQuery.data;
      form.setFieldsValue({
        code: detail.code,
        name: detail.name,
        description: detail.description,
        content_html: detail.content_html,
        is_active: detail.is_active,
        starts_at: isoToDatetimeLocalInput(detail.starts_at),
        ends_at: isoToDatetimeLocalInput(detail.ends_at),
        remark: detail.remark,
      });
    }
  }, [target, detailQuery.data, form]);

  const submit = async () => {
    if (isEdit && !detailQuery.data) {
      throw new Error("碎片详情尚未加载完成，请稍后重试");
    }
    const values = await form.validateFields();
    const startsAt = datetimeLocalInputToIso(values.starts_at);
    const endsAt = datetimeLocalInputToIso(values.ends_at);
    if (startsAt && endsAt && new Date(endsAt).getTime() <= new Date(startsAt).getTime()) {
      throw new Error("结束时间必须晚于开始时间");
    }

    if (isEdit && detailQuery.data) {
      const payload: ContentBlockUpdate = {
        name: String(values.name).trim(),
        description: String(values.description ?? "").trim(),
        content_html: String(values.content_html ?? ""),
        is_active: Boolean(values.is_active),
        starts_at: startsAt,
        ends_at: endsAt,
        remark: String(values.remark ?? "").trim(),
        revision: detailQuery.data.revision,
      };
      await contentBlocksApi.update(detailQuery.data.id, payload);
      message.success(`已更新内容碎片「${payload.name}」`);
    } else {
      const payload: ContentBlockCreate = {
        code: String(values.code).trim().toLowerCase(),
        name: String(values.name).trim(),
        description: String(values.description ?? "").trim(),
        content_html: String(values.content_html ?? ""),
        is_active: Boolean(values.is_active),
        starts_at: startsAt,
        ends_at: endsAt,
        remark: String(values.remark ?? "").trim(),
      };
      await contentBlocksApi.create(payload);
      message.success(`已创建内容碎片「${payload.name}」`);
    }
    await done();
    close();
  };

  return (
    <EditorModal
      title={isEdit ? `编辑内容碎片：${target?.code ?? ""}` : "新建内容碎片"}
      width={880}
      blocked={isEdit && (detailQuery.isLoading || detailQuery.isError)}
      onClose={close}
      onSave={submit}
    >
      {isEdit && detailQuery.isLoading ? (
        <div style={{ padding: "48px 0", textAlign: "center" }}>
          <Spin description="正在加载内容碎片详情..." />
        </div>
      ) : isEdit && detailQuery.isError ? (
        <Alert
          showIcon
          type="error"
          title="加载内容碎片详情失败"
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
                ? `当前调用编码「${target?.code ?? ""}」已锁定不可修改；在小程序任意页面使用 <ContentBlock code="${target?.code ?? ""}" /> 即可调用展示。`
                : '已预留固定编码：mine_bottom（“我的”页“我的服务”最下方）；也可自定义英文编码，并在小程序任意页面通过 <ContentBlock code="..." /> 调用。'
            }
          />
          <Row gutter={16}>
            <Col xs={24} md={12}>
              <Form.Item
                label="调用编码 (code)"
                name="code"
                tooltip={
                  isEdit
                    ? "创建后编码已锁定，避免影响小程序页面调用"
                    : "小程序“我的”页面“我的服务”最下方固定调用 mine_bottom，也可自定义其他英文编码供任意页面调用"
                }
                rules={
                  isEdit
                    ? []
                    : [
                        { required: true, message: "请输入调用编码" },
                        {
                          pattern: CODE_REGEX,
                          message: "须以小写字母开头，由 2 至 64 位小写字母、数字、下划线或短横线组成",
                        },
                      ]
                }
              >
                <Input disabled={isEdit} maxLength={64} placeholder="如 mine_bottom、home_notice" />
              </Form.Item>
            </Col>
            <Col xs={24} md={12}>
              <Form.Item
                label="碎片名称"
                name="name"
                rules={[{ required: true, whitespace: true, message: "请输入内容碎片名称" }]}
              >
                <Input maxLength={120} placeholder="例如：我的页底部说明、首页公告" />
              </Form.Item>
            </Col>
          </Row>

          <Form.Item
            label="位置说明与用途（选填）"
            name="description"
            tooltip="仅用于后台记录该碎片放在小程序哪个页面与位置，不会向小程序用户展示"
          >
            <Input maxLength={300} placeholder="例如：“我的”页面“我的服务”最下方，展示客服或权益说明" />
          </Form.Item>

          <Form.Item
            label="碎片内容"
            name="content_html"
            tooltip="支持纯文字、纯图片、图文混排，并可给文字或选中图片添加小程序站内路径或外部 HTTPS 链接"
            rules={[
              {
                validator: async (_, rawValue: string | undefined) => {
                  const html = String(rawValue ?? "").trim();
                  const hasImg = /<img\b/i.test(html);
                  const plain = html.replace(/<[^>]+>/g, "").replace(/&nbsp;/g, " ").trim();
                  if (!hasImg && !plain) {
                    throw new Error("请输入文字或插入至少一张图片");
                  }
                },
              },
            ]}
          >
            <BlockRichTextEditor minHeight={240} />
          </Form.Item>

          <Row gutter={16}>
            <Col xs={24} md={10}>
              <Form.Item
                label="生效开始时间（选填）"
                name="starts_at"
                tooltip="留空表示保存并启用后立即生效；填写未来时间则进入“待生效”，到点自动展示"
              >
                <Input type="datetime-local" />
              </Form.Item>
            </Col>
            <Col xs={24} md={10}>
              <Form.Item
                label="生效结束时间（选填）"
                name="ends_at"
                tooltip="留空表示长期有效；到达结束时间后小程序自动隐藏，无需手动下架"
              >
                <Input type="datetime-local" />
              </Form.Item>
            </Col>
            <Col xs={24} md={4}>
              <Form.Item
                label="启用状态"
                name="is_active"
                valuePropName="checked"
                tooltip="关闭后小程序对应调用位置将立即零高度隐藏"
              >
                <Switch checkedChildren="启用" unCheckedChildren="停用" />
              </Form.Item>
            </Col>
          </Row>

          <Form.Item
            label="运营内部备注（选填）"
            name="remark"
            tooltip="仅后台内部记录，不对外展示"
          >
            <Input maxLength={300} placeholder="选填，仅后台内部可见" />
          </Form.Item>
        </Form>
      )}
    </EditorModal>
  );
}
