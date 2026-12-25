import type { PointsRuleRead } from "@ckcoral/api-client";
import { EditOutlined, PlusOutlined, ReloadOutlined, SwapOutlined } from "@ant-design/icons";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  App,
  Button,
  Form,
  Input,
  InputNumber,
  Modal,
  Radio,
  Select,
  Space,
  Switch,
  Tag,
  Typography,
} from "antd";
import { useState } from "react";

import { PageFrame } from "@/components/PageFrame";
import { ResourceTable } from "@/components/ResourceTable";
import { canAccess, useCurrentAdmin } from "@/features/auth";
import { errorMessage } from "@/lib/api/http";
import { memberEngagementApi } from "@/lib/api/member-engagement";

type RuleFormValues = {
  code: string;
  name: string;
  direction: PointsRuleRead["direction"];
  default_points: number;
  is_active: boolean;
  description: string;
};

type AdjustFormValues = {
  user_id: string;
  direction: "add" | "reduce";
  points: number;
  rule_code?: string;
  reason: string;
};

function newRequestId(): string {
  if (typeof globalThis.crypto !== "undefined" && typeof globalThis.crypto.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }
  return "00000000-0000-4000-8000-000000000000";
}

export function PointsRulesPage() {
  const { message } = App.useApp();
  const admin = useCurrentAdmin();
  const client = useQueryClient();

  const allowed = canAccess(admin, "points-rules:read");
  const canUpdateRules = canAccess(admin, "points-rules:update");
  const canAdjustPoints = canAccess(admin, "points:adjust");

  const [page, setPage] = useState(1);
  const [ruleModalOpen, setRuleModalOpen] = useState(false);
  const [editingRule, setEditingRule] = useState<PointsRuleRead | null>(null);
  const [ruleSubmitting, setRuleSubmitting] = useState(false);
  const [ruleForm] = Form.useForm<RuleFormValues>();

  const [adjustModalOpen, setAdjustModalOpen] = useState(false);
  const [adjustSubmitting, setAdjustSubmitting] = useState(false);
  const [adjustForm] = Form.useForm<AdjustFormValues>();

  const rulesQuery = useQuery({
    queryKey: ["admin-points-rules", page],
    queryFn: () => memberEngagementApi.listPointsRules({ page, page_size: 50 }),
    enabled: allowed,
  });

  function openCreateRule() {
    setEditingRule(null);
    ruleForm.setFieldsValue({
      code: "",
      name: "",
      direction: "credit",
      default_points: 0,
      is_active: true,
      description: "",
    });
    setRuleModalOpen(true);
  }

  function openEditRule(record: PointsRuleRead) {
    setEditingRule(record);
    ruleForm.setFieldsValue({
      code: record.code,
      name: record.name,
      direction: record.direction,
      default_points: record.default_points,
      is_active: record.is_active,
      description: record.description,
    });
    setRuleModalOpen(true);
  }

  async function handleSaveRule() {
    const values = await ruleForm.validateFields();
    setRuleSubmitting(true);
    try {
      if (editingRule) {
        await memberEngagementApi.updatePointsRule(editingRule.id, {
          revision: editingRule.revision,
          name: values.name,
          direction: values.direction,
          default_points: values.default_points,
          is_active: values.is_active,
          description: values.description ?? "",
        });
        message.success("积分规则已更新");
      } else {
        await memberEngagementApi.createPointsRule({
          code: values.code,
          name: values.name,
          direction: values.direction,
          default_points: values.default_points,
          is_active: values.is_active,
          description: values.description ?? "",
        });
        message.success("积分规则已创建");
      }
      setRuleModalOpen(false);
      await client.invalidateQueries({ queryKey: ["admin-points-rules"] });
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      setRuleSubmitting(false);
    }
  }

  async function handleManualAdjust() {
    const values = await adjustForm.validateFields();
    setAdjustSubmitting(true);
    try {
      const result = await memberEngagementApi.manualAdjustPoints({
        user_id: values.user_id.trim(),
        direction: values.direction,
        points: values.points,
        rule_code: values.rule_code?.trim() || null,
        reason: values.reason.trim(),
        request_id: newRequestId(),
      });
      message.success(
        `调分成功：变动 ${result.available_delta > 0 ? `+${result.available_delta}` : result.available_delta} 分，最新结余 ${result.balance_after} 分`,
      );
      setAdjustModalOpen(false);
      adjustForm.resetFields();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      setAdjustSubmitting(false);
    }
  }

  const ruleOptions = (rulesQuery.data?.items ?? []).map((item) => ({
    label: `${item.name} (${item.code})`,
    value: item.code,
  }));

  if (!allowed) {
    return (
      <PageFrame
        title="积分规则与人工调分"
        description="配置注册赠分、直购抵扣/成交赠分及人工调分业务规则；支持客服按审计规范对会员执行人工加减分。"
      >
        <Alert type="warning" showIcon message="当前管理员缺少 points-rules:read 权限" />
      </PageFrame>
    );
  }

  return (
    <PageFrame
      title="积分规则与人工调分"
      description="配置注册赠分、直购抵扣/成交赠分及人工调分业务规则；支持客服按审计规范对会员执行人工加减分。"
    >
      <Space wrap style={{ marginBottom: 16 }}>
        {canUpdateRules && (
          <Button type="primary" icon={<PlusOutlined />} onClick={openCreateRule}>
            新建积分规则
          </Button>
        )}
        {canAdjustPoints && (
          <Button
            icon={<SwapOutlined />}
            onClick={() => {
              adjustForm.setFieldsValue({
                user_id: "",
                direction: "add",
                points: 100,
                rule_code: undefined,
                reason: "",
              });
              setAdjustModalOpen(true);
            }}
          >
            客服人工调分
          </Button>
        )}
        <Button icon={<ReloadOutlined />} onClick={() => void rulesQuery.refetch()}>
          刷新
        </Button>
      </Space>

      <ResourceTable<PointsRuleRead>
        title="积分业务规则"
        rowKey="id"
        loading={rulesQuery.isLoading}
        fetching={rulesQuery.isFetching}
        error={rulesQuery.error instanceof Error ? rulesQuery.error : null}
        retry={() => rulesQuery.refetch()}
        rows={rulesQuery.data?.items ?? []}
        page={page}
        total={rulesQuery.data?.total ?? 0}
        onPage={(nextPage: number) => setPage(nextPage)}
        columns={[
          {
            title: "规则编码",
            dataIndex: "code",
            width: 180,
            render: (_: unknown, record: PointsRuleRead) => <Typography.Text code>{record.code}</Typography.Text>,
          },
          {
            title: "规则名称",
            dataIndex: "name",
            width: 180,
          },
          {
            title: "变动方向",
            dataIndex: "direction",
            width: 110,
            render: (_: unknown, record: PointsRuleRead) =>
              record.direction === "credit" ? <Tag color="green">增加</Tag> : <Tag color="volcano">扣减</Tag>,
          },
          {
            title: "默认积分数",
            dataIndex: "default_points",
            width: 120,
          },
          {
            title: "状态",
            dataIndex: "is_active",
            width: 100,
            render: (_: unknown, record: PointsRuleRead) =>
              record.is_active ? <Tag color="success">启用</Tag> : <Tag color="default">停用</Tag>,
          },
          {
            title: "说明",
            dataIndex: "description",
          },
          {
            title: "操作",
            key: "actions",
            width: 110,
            render: (_: unknown, record: PointsRuleRead) =>
              canUpdateRules ? (
                <Button
                  type="link"
                  size="small"
                  icon={<EditOutlined />}
                  onClick={() => openEditRule(record)}
                >
                  编辑
                </Button>
              ) : null,
          },
        ]}
      />

      <Modal
        open={ruleModalOpen}
        title={editingRule ? `编辑积分规则「${editingRule.code}」` : "新建积分规则"}
        confirmLoading={ruleSubmitting}
        onCancel={() => setRuleModalOpen(false)}
        onOk={() => void handleSaveRule()}
        okText="保存"
      >
        <Form<RuleFormValues> form={ruleForm} layout="vertical">
          <Form.Item
            label="规则业务编码"
            name="code"
            rules={[
              { required: true, message: "请输入规则编码" },
              {
                pattern: /^[a-z][a-z0-9_]{1,47}$/,
                message: "仅限小写字母开头，由小写字母、数字或下划线组成（2-48位）",
              },
            ]}
          >
            <Input disabled={Boolean(editingRule)} placeholder="例如 register / manual_add" />
          </Form.Item>
          <Form.Item
            label="规则名称"
            name="name"
            rules={[{ required: true, message: "请输入规则名称" }]}
          >
            <Input maxLength={100} placeholder="例如：新会员注册赠分" />
          </Form.Item>
          <Form.Item label="方向" name="direction" rules={[{ required: true }]}>
            <Radio.Group>
              <Radio value="credit">增加积分 (credit)</Radio>
              <Radio value="debit">扣减积分 (debit)</Radio>
            </Radio.Group>
          </Form.Item>
          <Form.Item
            label="默认积分数"
            name="default_points"
            rules={[{ required: true, message: "请输入默认积分数" }]}
          >
            <InputNumber min={0} max={1000000} precision={0} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item label="是否启用" name="is_active" valuePropName="checked">
            <Switch />
          </Form.Item>
          <Form.Item label="规则说明" name="description">
            <Input.TextArea rows={3} maxLength={300} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        open={adjustModalOpen}
        title="客服人工调整会员积分"
        confirmLoading={adjustSubmitting}
        onCancel={() => setAdjustModalOpen(false)}
        onOk={() => void handleManualAdjust()}
        okText="确认调分"
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
          message="扣减积分将实时校验会员可用余额，严禁扣成负数；每次调分均生成不可变流水与安全审计记录。"
        />
        <Form<AdjustFormValues> form={adjustForm} layout="vertical">
          <Form.Item
            label="目标会员用户 ID (UUID)"
            name="user_id"
            rules={[{ required: true, message: "请输入目标会员的用户 UUID" }]}
          >
            <Input placeholder="从「会员档案」或「用户管理」复制目标会员 UUID" />
          </Form.Item>
          <Form.Item label="调整方向" name="direction" rules={[{ required: true }]}>
            <Radio.Group>
              <Radio value="add">人工加分</Radio>
              <Radio value="reduce">人工扣减</Radio>
            </Radio.Group>
          </Form.Item>
          <Form.Item
            label="变动积分数（正整数）"
            name="points"
            rules={[{ required: true, message: "请输入正整数积分数" }]}
          >
            <InputNumber min={1} max={1000000} precision={0} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item label="关联规则编码（可选）" name="rule_code">
            <Select
              allowClear
              placeholder="默认按方向使用 manual_add / manual_reduce"
              options={ruleOptions}
            />
          </Form.Item>
          <Form.Item
            label="调分说明（必填，记入审计）"
            name="reason"
            rules={[
              { required: true, message: "请填写人工调分说明" },
              { min: 2, message: "说明不能少于 2 个字符" },
            ]}
          >
            <Input.TextArea rows={3} maxLength={200} showCount placeholder="例如：线下活动补发积分 / 售后核销冲正" />
          </Form.Item>
        </Form>
      </Modal>
    </PageFrame>
  );
}

export default PointsRulesPage;
