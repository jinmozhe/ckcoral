import type { OrderShippingSettingRead, OrderShippingSettingUpdate } from "@ckcoral/api-client";
import { DeleteOutlined, EditOutlined, PlusOutlined } from "@ant-design/icons";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, App, Button, Descriptions, Divider, Form, Input, InputNumber, Select, Space } from "antd";
import { useState } from "react";

import { EditorModal } from "@/components/EditorModal";
import { QueryState, formatTime } from "@/components/PageFrame";
import { StandardConfirmModal } from "@/components/StandardConfirmModal";
import { canAccess, useCurrentAdmin } from "@/features/auth";
import { commerceApi } from "@/lib/api/commerce";
import { errorMessage } from "@/lib/api/http";
import { provinces } from "./provinces";

const queryKey = ["settings", "order-shipping"] as const;

function ShippingSettingsEditor({ target, close, done }: {
  target: OrderShippingSettingRead; close: () => void; done: () => Promise<void>;
}) {
  const { message } = App.useApp();
  const [form] = Form.useForm<OrderShippingSettingUpdate>();
  const [remove, setRemove] = useState<(() => void)>();
  return <EditorModal title="编辑平台运费" width={800} onClose={close} onSave={async () => {
    const values = await form.validateFields();
    await commerceApi.updateOrderShipping({
      ...values,
      revision: target.revision,
      schema_version: 1,
      region_level: "province",
      default_rule: { ...values.default_rule, free_shipping_threshold: values.default_rule.free_shipping_threshold ?? null },
      region_rules: (values.region_rules ?? []).map((rule) => ({ ...rule, free_shipping_threshold: rule.free_shipping_threshold ?? null })),
    });
    message.success("平台运费已保存");
    await done();
    close();
  }}>
    <Alert type="info" showIcon title="结算按优惠后商品总金额计算运费，特殊省份覆盖默认规则，虚拟商品免运费。" />
    <Form form={form} layout="vertical" initialValues={target}>
      <Divider titlePlacement="start">默认规则</Divider>
      <Space wrap align="start">
        <Form.Item name={["default_rule", "fixed_fee"]} label="固定运费（元）" rules={[{ required: true }]}><InputNumber<string> stringMode min="0" precision={2} /></Form.Item>
        <Form.Item name={["default_rule", "free_shipping_threshold"]} label="包邮门槛（元，留空不包邮）"><InputNumber<string> stringMode min="0" precision={2} /></Form.Item>
      </Space>
      <Form.List name="region_rules">{(fields, actions) => <>
        {fields.map((field, index) => <div key={field.key}>
          <Divider titlePlacement="start">特殊地区 {index + 1}</Divider>
          <Form.Item name={[field.name, "id"]} hidden><Input /></Form.Item>
          <Form.Item name={[field.name, "name"]} label="规则名称" rules={[{ required: true, whitespace: true, max: 100 }]}><Input maxLength={100} /></Form.Item>
          <Form.Item name={[field.name, "province_codes"]} label="省份（不同规则不得重复）" rules={[{ required: true, type: "array", min: 1 }]}><Select mode="multiple" options={provinces} /></Form.Item>
          <Space wrap align="start">
            <Form.Item name={[field.name, "fixed_fee"]} label="固定运费（元）" rules={[{ required: true }]}><InputNumber<string> stringMode min="0" precision={2} /></Form.Item>
            <Form.Item name={[field.name, "free_shipping_threshold"]} label="包邮门槛（元，留空不包邮）"><InputNumber<string> stringMode min="0" precision={2} /></Form.Item>
            <Button danger icon={<DeleteOutlined />} onClick={() => setRemove(() => () => actions.remove(field.name))}>移除规则</Button>
          </Space>
        </div>)}
        <Button icon={<PlusOutlined />} disabled={fields.length >= 100} onClick={() => actions.add({ id: globalThis.crypto.randomUUID(), name: "", province_codes: [], fixed_fee: "0.00", free_shipping_threshold: null })}>增加特殊地区</Button>
      </>}</Form.List>
    </Form>
    <StandardConfirmModal open={Boolean(remove)} title="移除特殊地区规则" description="移除当前草稿中的规则，保存后对应地区将使用默认运费；取消不会改变草稿。" loading={false} onCancel={() => setRemove(undefined)} onConfirm={async () => { remove?.(); setRemove(undefined); }} />
  </EditorModal>;
}

export function OrderShippingPanel() {
  const admin = useCurrentAdmin();
  const client = useQueryClient();
  const allowed = canAccess(admin, "settings:order-shipping:read");
  const write = canAccess(admin, "settings:order-shipping:update");
  const [target, setTarget] = useState<OrderShippingSettingRead>();
  const query = useQuery({ queryKey, queryFn: commerceApi.orderShipping, enabled: allowed });
  if (!allowed) return <Alert type="warning" title="无权查看平台运费" />;
  return <>
    <QueryState loading={query.isLoading} error={query.error ? errorMessage(query.error) : undefined} onRetry={query.refetch} />
    {query.data && !query.error && <>
      <Alert type="info" showIcon title="以下规则用于实际订单结算。地区规则优先于默认规则，虚拟商品运费为零。" />
      <Descriptions title="默认运费" column={1} extra={write && <Button type="primary" icon={<EditOutlined />} onClick={() => setTarget(query.data)}>编辑配置</Button>}>
        <Descriptions.Item label="固定运费">¥{query.data.default_rule.fixed_fee}</Descriptions.Item>
        <Descriptions.Item label="包邮门槛">{query.data.default_rule.free_shipping_threshold == null ? "不设置包邮门槛" : `¥${query.data.default_rule.free_shipping_threshold}`}</Descriptions.Item>
        <Descriptions.Item label="最近更新">{formatTime(query.data.updated_at)}</Descriptions.Item>
      </Descriptions>
      {(query.data.region_rules ?? []).map((rule) => <Descriptions key={rule.id} title={rule.name} column={1}>
        <Descriptions.Item label="省份">{rule.province_codes.map((code) => provinces.find((province) => province.value === code)?.label ?? code).join("、")}</Descriptions.Item>
        <Descriptions.Item label="固定运费">¥{rule.fixed_fee}</Descriptions.Item>
        <Descriptions.Item label="包邮门槛">{rule.free_shipping_threshold == null ? "不设置包邮门槛" : `¥${rule.free_shipping_threshold}`}</Descriptions.Item>
      </Descriptions>)}
      {!query.data.region_rules?.length && <Alert type="info" title="没有特殊地区，所有省份使用默认运费。" />}
    </>}
    {target && <ShippingSettingsEditor target={target} close={() => setTarget(undefined)} done={async () => { await client.invalidateQueries({ queryKey }); }} />}
  </>;
}
