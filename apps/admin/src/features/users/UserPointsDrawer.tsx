import { GiftOutlined } from "@ant-design/icons";
import type { AdminUserRead, ManualPointsAdjustIn } from "@ckcoral/api-client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  App,
  Button,
  Descriptions,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Radio,
  Select,
  Space,
  Tooltip,
  Typography,
} from "antd";
import { useRef, useState } from "react";

import { QueryState } from "@/components/PageFrame";
import { PointsLedgerTable } from "@/components/PointsLedgerTable";
import { canAccess, useCurrentAdmin } from "@/features/auth";
import { commerceApi } from "@/lib/api/commerce";
import { customersApi } from "@/lib/api/customers";
import { errorMessage } from "@/lib/api/http";
import { memberEngagementApi } from "@/lib/api/member-engagement";
import { formatPhoneDisplay } from "@/lib/phone";
import { useLockedMutation } from "@/lib/useLockedMutation";

interface UserPointsDrawerProps {
  user: AdminUserRead | null;
  onClose: () => void;
}

interface AdjustFormValues {
  direction: "add" | "reduce";
  points: number;
  rule_code?: string;
  reason: string;
}

function newRequestId(): string {
  if (typeof globalThis.crypto !== "undefined" && typeof globalThis.crypto.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }
  return "00000000-0000-4000-8000-000000000000";
}

/** 格式化抽屉标题与弹窗中的用户展示名称。 */
function formatTargetUser(user: AdminUserRead): string {
  const name = user.display_name || user.username;
  return `${name}（${formatPhoneDisplay(user.phone_e164)}）`;
}

export function UserPointsDrawer({ user, onClose }: UserPointsDrawerProps) {
  const { message } = App.useApp();
  const current = useCurrentAdmin();
  const queryClient = useQueryClient();

  const [ledgerPage, setLedgerPage] = useState(1);
  const [adjustOpen, setAdjustOpen] = useState(false);
  const [adjustForm] = Form.useForm<AdjustFormValues>();
  const pendingPayload = useRef<ManualPointsAdjustIn | null>(null);

  const canReadPoints = canAccess(current, "points:read");
  const canAdjustPoints = canAccess(current, "points:adjust");
  const canReadRules = canAccess(current, "points-rules:read");
  const isDeletedUser = Boolean(user?.deleted_at);

  const overviewQuery = useQuery({
    queryKey: ["customer-overview", user?.id],
    queryFn: () => customersApi.overview(user!.id),
    enabled: Boolean(user) && canReadPoints,
  });

  const pointsAccount = overviewQuery.data?.points ?? null;

  const ledgersQuery = useQuery({
    queryKey: ["user-points-ledgers", pointsAccount?.id, ledgerPage],
    queryFn: () => commerceApi.pointsLedgers(pointsAccount!.id, ledgerPage),
    enabled: Boolean(user) && canReadPoints && Boolean(pointsAccount?.id),
  });

  const rulesQuery = useQuery({
    queryKey: ["admin-points-rules", 1],
    queryFn: () => memberEngagementApi.listPointsRules({ page: 1, page_size: 50 }),
    enabled: adjustOpen && canReadRules,
  });

  const adjustMutation = useLockedMutation({
    mutationFn: (values: AdjustFormValues) => {
      if (!user) throw new Error("未选择目标用户");
      pendingPayload.current ??= {
        user_id: user.id,
        direction: values.direction,
        points: values.points,
        rule_code: values.rule_code?.trim() || null,
        reason: values.reason.trim(),
        request_id: newRequestId(),
      };
      return memberEngagementApi.manualAdjustPoints(pendingPayload.current);
    },
    onSuccess: async (result) => {
      const deltaText = result.available_delta > 0 ? `+${result.available_delta}` : String(result.available_delta);
      message.success(`调分成功：变动 ${deltaText} 分，最新可用积分 ${result.balance_after}`);
      pendingPayload.current = null;
      setAdjustOpen(false);
      adjustForm.resetFields();
      setLedgerPage(1);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["customer-overview", user?.id] }),
        queryClient.invalidateQueries({ queryKey: ["user-points-ledgers"] }),
        queryClient.invalidateQueries({ queryKey: ["admin-points-accounts"] }),
        queryClient.invalidateQueries({ queryKey: ["admin-users"] }),
      ]);
    },
  });

  const availablePoints = pointsAccount?.available_points ?? user?.available_points ?? 0;

  const ruleOptions = (rulesQuery.data?.items ?? [])
    .filter((item) => item.is_active)
    .map((item) => ({
      label: `${item.name} (${item.code})`,
      value: item.code,
    }));

  const adjustButton = canAdjustPoints ? (
    isDeletedUser ? (
      <Tooltip title="回收站用户不支持调整积分">
        <Button type="primary" icon={<GiftOutlined />} disabled>
          调整积分
        </Button>
      </Tooltip>
    ) : (
      <Button
        type="primary"
        icon={<GiftOutlined />}
        onClick={() => {
          pendingPayload.current = null;
          adjustMutation.reset();
          adjustForm.resetFields();
          adjustForm.setFieldsValue({
            direction: "add",
            points: 100,
            rule_code: undefined,
            reason: "",
          });
          setAdjustOpen(true);
        }}
      >
        调整积分
      </Button>
    )
  ) : null;

  return (
    <>
      <Drawer
        open={Boolean(user)}
        styles={{ wrapper: { width: "min(1080px, 92vw)" } }}
        title={user ? `积分不可变流水 - ${formatTargetUser(user)}` : "积分不可变流水"}
        extra={adjustButton}
        onClose={() => {
          if (adjustMutation.isPending) return;
          setLedgerPage(1);
          setAdjustOpen(false);
          pendingPayload.current = null;
          adjustMutation.reset();
          onClose();
        }}
      >
        {!canReadPoints ? (
          <Alert type="warning" showIcon title="当前管理员缺少 points:read 权限，无法查看积分流水" />
        ) : overviewQuery.isError ? (
          <QueryState
            loading={false}
            error={errorMessage(overviewQuery.error)}
            onRetry={() => void overviewQuery.refetch()}
          />
        ) : (
          <Space orientation="vertical" size={16} style={{ width: "100%" }}>
            <Descriptions
              bordered
              size="small"
              column={2}
              items={[
                {
                  key: "user",
                  label: "所属用户",
                  children: user ? formatTargetUser(user) : "-",
                },
                {
                  key: "available",
                  label: "当前可用积分",
                  children: (
                    <Typography.Text strong style={{ color: "#389e0d" }}>
                      {availablePoints}
                    </Typography.Text>
                  ),
                },
              ]}
            />

            {ledgersQuery.isError ? (
              <QueryState
                loading={false}
                error={errorMessage(ledgersQuery.error)}
                onRetry={() => void ledgersQuery.refetch()}
              />
            ) : (
              <PointsLedgerTable
                items={pointsAccount?.id ? (ledgersQuery.data?.items ?? []) : []}
                loading={overviewQuery.isLoading || (Boolean(pointsAccount?.id) && ledgersQuery.isLoading)}
                page={ledgerPage}
                total={ledgersQuery.data?.total ?? 0}
                showPagination={Boolean(pointsAccount?.id)}
                onPageChange={(nextPage) => setLedgerPage(nextPage)}
              />
            )}
          </Space>
        )}
      </Drawer>

      <Modal
        open={adjustOpen}
        title={user ? `调整积分 - ${formatTargetUser(user)}` : "调整积分"}
        okText="确认调分"
        cancelText="取消"
        mask={{ closable: false }}
        closable={!adjustMutation.isPending}
        keyboard={!adjustMutation.isPending}
        cancelButtonProps={{ disabled: adjustMutation.isPending }}
        confirmLoading={adjustMutation.isPending}
        onCancel={() => {
          if (adjustMutation.isPending) return;
          setAdjustOpen(false);
          adjustForm.resetFields();
          pendingPayload.current = null;
          adjustMutation.reset();
        }}
        onOk={() => {
          if (pendingPayload.current) {
            adjustMutation.mutate({
              direction: pendingPayload.current.direction,
              points: pendingPayload.current.points,
              rule_code: pendingPayload.current.rule_code ?? undefined,
              reason: pendingPayload.current.reason,
            });
          } else {
            adjustForm.submit();
          }
        }}
      >
        <Space orientation="vertical" size={12} style={{ width: "100%" }}>
          <Alert
            type="info"
            showIcon
            title={`当前可用积分：${availablePoints}。人工扣减会实时校验余额并防止扣成负数，每次调整都会记录不可变流水与安全审计。`}
          />
          {adjustMutation.isError && (
            <Alert
              type="error"
              showIcon
              title={errorMessage(adjustMutation.error)}
              description="若未修改参数直接重试将沿用同一幂等请求号；修改参数后将生成新请求提交。"
            />
          )}
          <Form<AdjustFormValues>
            form={adjustForm}
            layout="vertical"
            disabled={adjustMutation.isPending}
            onValuesChange={() => {
              // 表单内容变更时清空旧幂等载荷，允许用户按新参数重新提交。
              pendingPayload.current = null;
              if (adjustMutation.isError) adjustMutation.reset();
            }}
            onFinish={(values) => adjustMutation.mutate(values)}
          >
            <Form.Item label="调整方向" name="direction" rules={[{ required: true, message: "请选择调整方向" }]}>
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
              <InputNumber min={1} max={1000000} precision={0} style={{ width: "100%" }} placeholder="请输入积分数" />
            </Form.Item>
            {canReadRules && (
              <Form.Item label="关联规则编码（可选）" name="rule_code">
                <Select
                  allowClear
                  loading={rulesQuery.isFetching}
                  placeholder="留空时默认使用 manual_add / manual_reduce"
                  options={ruleOptions}
                />
              </Form.Item>
            )}
            <Form.Item
              label="调分说明（必填，记入审计）"
              name="reason"
              rules={[
                { required: true, whitespace: true, message: "请填写人工调分说明" },
                { min: 2, message: "说明不能少于 2 个字符" },
              ]}
            >
              <Input maxLength={200} showCount placeholder="例如：线下活动补发积分 / 售后核销冲正" />
            </Form.Item>
          </Form>
        </Space>
      </Modal>
    </>
  );
}
