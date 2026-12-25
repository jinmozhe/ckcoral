import { useMemo, useState } from "react";
import {
  Alert,
  App,
  Button,
  Col,
  Divider,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Radio,
  Row,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
} from "antd";
import { EditOutlined, PlusOutlined, SettingOutlined } from "@ant-design/icons";
import type { ProColumns } from "@ant-design/pro-components";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnsType } from "antd/es/table";
import type {
  MemberLevelConditionCreate,
  MemberLevelConditionRead,
  MemberLevelConditionUpdate,
  MemberLevelConfigureCreate,
  MemberLevelConfigureUpdate,
  MemberLevelCreate,
  MemberLevelRead,
  MemberLevelUpdate,
} from "@ckcoral/api-client";

import { PageFrame, formatTime } from "@/components/PageFrame";
import { ResourceTable } from "@/components/ResourceTable";
import { commerceApi } from "@/lib/api/commerce";
import { errorMessage } from "@/lib/api/http";
import { canAccess, useCurrentAdmin } from "@/lib/auth-context";
import { useLockedMutation } from "@/lib/useLockedMutation";

type Aggregation = "single" | "cumulative";
type Metric = MemberLevelConditionRead["metric"];

interface LevelFormValues {
  code: string;
  name: string;
  level_rank: number;
  discount_percent: number;
  sort_order?: number | null;
  is_active: boolean;
  consumption_aggregation: Aggregation;
  consumption_amount?: number | null;
  purchase_count_aggregation: Aggregation;
  purchase_count_threshold?: number | null;
  points_threshold?: number | null;
}

const METRIC_LABELS: Record<Metric, string> = {
  consumption: "消费金额",
  purchase_count: "购买数量",
  points: "积分门槛",
  invite_count: "直邀人数",
};

const AGGREGATION_LABELS: Record<Aggregation, string> = {
  single: "一次性",
  cumulative: "累计",
};

function activeConditions(level: MemberLevelRead): MemberLevelConditionRead[] {
  return (level.conditions ?? []).filter((item) => item.is_active !== false);
}

function findActiveMetric(level: MemberLevelRead, metric: Metric): MemberLevelConditionRead | undefined {
  return activeConditions(level).find((item) => item.metric === metric);
}

function factorToPercent(factor: string | number | undefined): number {
  const num = Number(factor ?? 1);
  if (!Number.isFinite(num)) return 100;
  return Number((num * 100).toFixed(2));
}

function percentToFactorString(percent: number): string {
  const clamped = Math.min(100, Math.max(0, percent));
  return (clamped / 100).toFixed(6);
}

function formatDiscountLabel(factor: string | number | undefined): string {
  const pct = factorToPercent(factor);
  if (pct >= 100) return "100%（不打折）";
  const zhe = Number((pct / 10).toFixed(2));
  return `${pct}%（${zhe} 折）`;
}

export default function MemberLevelsPage() {
  const { message } = App.useApp();
  const admin = useCurrentAdmin();
  const queryClient = useQueryClient();

  const canLevelsRead = canAccess(admin, "member-levels:read");
  const canLevelsCreate = canAccess(admin, "member-levels:create");
  const canLevelsUpdate = canAccess(admin, "member-levels:update");
  const canCondsRead = canAccess(admin, "member-level-conditions:read");
  const canCondsCreate = canAccess(admin, "member-level-conditions:create");
  const canCondsUpdate = canAccess(admin, "member-level-conditions:update");

  const canConfigureCreate = canLevelsCreate && canCondsCreate;
  const canConfigureUpdate = canLevelsUpdate && canCondsCreate && canCondsUpdate;

  const [levelPage, setLevelPage] = useState(1);

  // 一站式等级 + 晋升条件弹窗状态
  const [levelModalOpen, setLevelModalOpen] = useState(false);
  const [editingLevel, setEditingLevel] = useState<MemberLevelRead | null>(null);
  const [levelForm] = Form.useForm<LevelFormValues>();

  // 某等级专属全部条件抽屉状态（用于高级多维条件如直邀人数、自定义生效时间等）
  const [drawerLevelId, setDrawerLevelId] = useState<string | null>(null);
  const [condModalOpen, setCondModalOpen] = useState(false);
  const [editingCond, setEditingCond] = useState<MemberLevelConditionRead | null>(null);
  const [condForm] = Form.useForm<MemberLevelConditionCreate>();
  const watchedMetric = Form.useWatch("metric", condForm);

  const levelsQuery = useQuery({
    queryKey: ["admin-member-levels", levelPage],
    queryFn: () => commerceApi.memberLevels(levelPage),
    enabled: canLevelsRead,
  });

  const drawerLevel = useMemo(
    () => (drawerLevelId ? (levelsQuery.data?.items ?? []).find((item) => item.id === drawerLevelId) ?? null : null),
    [drawerLevelId, levelsQuery.data?.items],
  );

  const invalidateLevels = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["admin-member-levels"] }),
      queryClient.invalidateQueries({ queryKey: ["admin-member-levels-all"] }),
      queryClient.invalidateQueries({ queryKey: ["admin-member-level-conditions"] }),
    ]);
  };

  const saveLevelMutation = useLockedMutation({
    mutationFn: async (values: LevelFormValues) => {
      const discountFactor = percentToFactorString(values.discount_percent);
      const baseLevel: MemberLevelCreate = {
        code: values.code.trim(),
        name: values.name.trim(),
        level_rank: values.level_rank,
        discount_factor: discountFactor,
        sort_order: values.sort_order ?? null,
        is_active: values.is_active,
      };
      const allowConfigure = editingLevel ? canConfigureUpdate : canConfigureCreate;
      if (allowConfigure) {
        const configureBase: MemberLevelConfigureCreate = {
          ...baseLevel,
          consumption_aggregation: values.consumption_aggregation ?? "cumulative",
          consumption_amount:
            values.consumption_amount !== null && values.consumption_amount !== undefined
              ? Number(values.consumption_amount).toFixed(2)
              : null,
          purchase_count_aggregation: values.purchase_count_aggregation ?? "cumulative",
          purchase_count_threshold:
            values.purchase_count_threshold !== null && values.purchase_count_threshold !== undefined
              ? values.purchase_count_threshold
              : null,
          points_threshold:
            values.points_threshold !== null && values.points_threshold !== undefined ? values.points_threshold : null,
        };
        if (editingLevel) {
          const payload: MemberLevelConfigureUpdate = {
            ...configureBase,
            revision: editingLevel.revision,
          };
          return commerceApi.updateConfiguredMemberLevel(editingLevel.id, payload);
        }
        return commerceApi.configureMemberLevel(configureBase);
      }

      if (editingLevel) {
        const updatePayload: MemberLevelUpdate = {
          ...baseLevel,
          revision: editingLevel.revision,
        };
        return commerceApi.updateMemberLevel(editingLevel.id, updatePayload);
      }
      return commerceApi.createMemberLevel(baseLevel);
    },
    onSuccess: async () => {
      message.success(editingLevel ? "会员等级与晋升配置已保存" : "会员等级创建成功");
      setLevelModalOpen(false);
      setEditingLevel(null);
      levelForm.resetFields();
      await invalidateLevels();
    },
    onError: (err) => {
      message.error(errorMessage(err));
    },
  });

  const saveCondMutation = useLockedMutation({
    mutationFn: async (values: MemberLevelConditionCreate) => {
      const payload: MemberLevelConditionCreate = {
        ...values,
        amount_threshold:
          values.metric === "consumption" && values.amount_threshold != null ? String(values.amount_threshold) : null,
        count_threshold: values.metric !== "consumption" ? values.count_threshold : null,
      };
      if (editingCond) {
        const updatePayload: MemberLevelConditionUpdate = {
          ...payload,
          revision: editingCond.revision,
        };
        return commerceApi.updateMemberLevelCondition(editingCond.id, updatePayload);
      }
      return commerceApi.createMemberLevelCondition(payload);
    },
    onSuccess: async () => {
      message.success(editingCond ? "晋升条件已更新" : "晋升条件已创建");
      setCondModalOpen(false);
      setEditingCond(null);
      condForm.resetFields();
      await invalidateLevels();
    },
    onError: (err) => {
      message.error(errorMessage(err));
    },
  });

  const openCreateModal = () => {
    const existingRanks = (levelsQuery.data?.items ?? []).map((item) => item.level_rank);
    const nextRank = existingRanks.length > 0 ? Math.max(...existingRanks) + 1 : 1;
    setEditingLevel(null);
    levelForm.resetFields();
    levelForm.setFieldsValue({
      is_active: true,
      level_rank: nextRank,
      discount_percent: 100,
      consumption_aggregation: "cumulative",
      consumption_amount: 0,
      purchase_count_aggregation: "cumulative",
      purchase_count_threshold: 0,
      points_threshold: 0,
    });
    setLevelModalOpen(true);
  };

  const openEditModal = (row: MemberLevelRead) => {
    const consumption = findActiveMetric(row, "consumption");
    const purchase = findActiveMetric(row, "purchase_count");
    const points = findActiveMetric(row, "points");
    setEditingLevel(row);
    levelForm.resetFields();
    levelForm.setFieldsValue({
      code: row.code,
      name: row.name,
      level_rank: row.level_rank,
      discount_percent: factorToPercent(row.discount_factor),
      sort_order: row.sort_order ?? null,
      is_active: row.is_active ?? true,
      consumption_aggregation: consumption?.aggregation ?? "cumulative",
      consumption_amount:
        consumption?.amount_threshold !== null && consumption?.amount_threshold !== undefined
          ? Number(consumption.amount_threshold)
          : null,
      purchase_count_aggregation: purchase?.aggregation ?? "cumulative",
      purchase_count_threshold: purchase?.count_threshold ?? 0,
      points_threshold: points?.count_threshold ?? 0,
    });
    setLevelModalOpen(true);
  };

  const levelColumns: ProColumns<MemberLevelRead>[] = [
    {
      title: "等级名称",
      dataIndex: "name",
      key: "name",
      render: (_, row) => (
        <Space size={6}>
          <Typography.Text strong>{row.name}</Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            ({row.code})
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: "位次",
      dataIndex: "level_rank",
      key: "level_rank",
      sorter: (a, b) => a.level_rank - b.level_rank,
    },
    {
      title: "消费方式",
      key: "consumption_aggregation",
      render: (_, row) => {
        const cond = findActiveMetric(row, "consumption");
        if (!cond) return <Typography.Text type="secondary">未设置</Typography.Text>;
        return <Tag color={cond.aggregation === "single" ? "purple" : "blue"}>{AGGREGATION_LABELS[cond.aggregation]}</Tag>;
      },
    },
    {
      title: "消费金额 (HKD)",
      key: "consumption_amount",
      render: (_, row) => {
        const cond = findActiveMetric(row, "consumption");
        if (!cond || cond.amount_threshold === null || cond.amount_threshold === undefined) {
          return <Typography.Text type="secondary">不限</Typography.Text>;
        }
        return <Typography.Text strong>HKD {cond.amount_threshold}</Typography.Text>;
      },
    },
    {
      title: "折扣优惠",
      dataIndex: "discount_factor",
      key: "discount_factor",
      render: (_, row) => formatDiscountLabel(row.discount_factor),
    },
    {
      title: "购买数量",
      key: "purchase_count",
      render: (_, row) => {
        const cond = findActiveMetric(row, "purchase_count");
        if (!cond || !cond.count_threshold) return <Typography.Text type="secondary">不限</Typography.Text>;
        return `${AGGREGATION_LABELS[cond.aggregation]} ${cond.count_threshold} 件`;
      },
    },
    {
      title: "所需积分",
      key: "points",
      render: (_, row) => {
        const cond = findActiveMetric(row, "points");
        if (!cond || !cond.count_threshold) return <Typography.Text type="secondary">0（不限）</Typography.Text>;
        return `${cond.count_threshold} 分`;
      },
    },
    {
      title: "其他条件",
      key: "extra_conditions",
      render: (_, row) => {
        const extras = activeConditions(row).filter((item) => item.metric === "invite_count");
        if (extras.length === 0) return <Typography.Text type="secondary">-</Typography.Text>;
        return (
          <Space size={4}>
            {extras.map((item) => (
              <Tag key={item.id} color="cyan">
                {AGGREGATION_LABELS[item.aggregation]}直邀 {item.count_threshold ?? 0} 人
              </Tag>
            ))}
          </Space>
        );
      },
    },
    {
      title: "状态",
      dataIndex: "is_active",
      key: "is_active",
      render: (_, row) => <Tag color={row.is_active ? "success" : "default"}>{row.is_active ? "启用中" : "已停用"}</Tag>,
    },
    {
      title: "操作",
      key: "actions",
      width: "1%",
      render: (_, row) => (
        <Space size={4}>
          {canLevelsUpdate && (
            <Button size="small" icon={<EditOutlined />} onClick={() => openEditModal(row)}>
              编辑
            </Button>
          )}
          {canCondsRead && (
            <Button size="small" icon={<SettingOutlined />} onClick={() => setDrawerLevelId(row.id)}>
              全部条件
            </Button>
          )}
        </Space>
      ),
    },
  ];

  const drawerColumns: ColumnsType<MemberLevelConditionRead> = [
    {
      title: "达标指标",
      dataIndex: "metric",
      render: (m: Metric) => <Tag color="blue">{METRIC_LABELS[m] ?? m}</Tag>,
    },
    {
      title: "统计方式",
      dataIndex: "aggregation",
      render: (a: Aggregation) => AGGREGATION_LABELS[a] ?? a,
    },
    {
      title: "门槛值",
      key: "threshold",
      render: (_, row) =>
        row.metric === "consumption"
          ? `HKD ${row.amount_threshold ?? "0.00"}`
          : row.metric === "purchase_count"
            ? `${row.count_threshold ?? 0} 件`
            : row.metric === "points"
              ? `${row.count_threshold ?? 0} 分`
              : `${row.count_threshold ?? 0} 人`,
    },
    {
      title: "状态",
      dataIndex: "is_active",
      render: (active) => <Tag color={active ? "success" : "default"}>{active ? "生效中" : "已停用"}</Tag>,
    },
    {
      title: "生效时间",
      dataIndex: "effective_at",
      render: (v: string) => formatTime(v),
    },
    {
      title: "操作",
      key: "actions",
      width: "1%",
      render: (_, row) =>
        canCondsUpdate ? (
          <Button
            size="small"
            icon={<EditOutlined />}
            onClick={() => {
              setEditingCond(row);
              condForm.setFieldsValue({
                level_id: row.level_id,
                metric: row.metric,
                aggregation: row.aggregation,
                amount_threshold: row.amount_threshold,
                count_threshold: row.count_threshold ?? undefined,
                effective_at: row.effective_at,
                is_active: row.is_active ?? true,
              });
              setCondModalOpen(true);
            }}
          >
            编辑
          </Button>
        ) : null,
    },
  ];

  const canEditConditionsInModal = editingLevel ? canConfigureUpdate : canConfigureCreate;

  return (
    <PageFrame
      title="会员等级"
      description="在同一列表维护会员等级、折扣优惠与晋升门槛（消费方式、消费金额、购买数量与所需积分）；同一等级同时启用的多条条件需全部满足才会自动晋升。"
    >
      {!canLevelsRead ? (
        <Alert showIcon type="warning" title="当前账号缺少 member-levels:read 权限，无法查看会员等级。" />
      ) : (
        <ResourceTable<MemberLevelRead>
          title="会员等级列表"
          rows={levelsQuery.data?.items ?? []}
          loading={levelsQuery.isLoading}
          fetching={levelsQuery.isFetching}
          error={levelsQuery.error}
          retry={levelsQuery.refetch}
          page={levelPage}
          total={levelsQuery.data?.total ?? 0}
          onPage={setLevelPage}
          toolbar={[
            canLevelsCreate && (
              <Button key="create" type="primary" icon={<PlusOutlined />} onClick={openCreateModal}>
                新建会员等级
              </Button>
            ),
          ]}
          columns={levelColumns}
        />
      )}

      {/* 一站式会员等级与核心晋升条件弹窗 */}
      <Modal
        title={editingLevel ? `编辑会员等级：${editingLevel.name}` : "新建会员等级"}
        open={levelModalOpen}
        width={620}
        mask={{ closable: false }}
        closable={!saveLevelMutation.isPending}
        keyboard={!saveLevelMutation.isPending}
        cancelButtonProps={{ disabled: saveLevelMutation.isPending }}
        onCancel={() => {
          if (saveLevelMutation.isPending) return;
          setLevelModalOpen(false);
          setEditingLevel(null);
        }}
        onOk={() => levelForm.submit()}
        confirmLoading={saveLevelMutation.isPending}
      >
        <Form
          form={levelForm}
          layout="vertical"
          disabled={saveLevelMutation.isPending}
          onFinish={(values) => saveLevelMutation.mutate(values)}
        >
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item
                name="name"
                label="等级名称"
                rules={[{ required: true, whitespace: true, max: 100, message: "请输入等级名称" }]}
              >
                <Input maxLength={100} placeholder="例如：VIP5" />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item
                name="code"
                label="等级代码 (Code)"
                rules={[
                  {
                    required: true,
                    pattern: /^[a-z][a-z0-9_]*$/,
                    max: 32,
                    message: "小写字母开头，仅含小写字母、数字或下划线",
                  },
                ]}
              >
                <Input maxLength={32} disabled={Boolean(editingLevel)} placeholder="例如：vip5" />
              </Form.Item>
            </Col>
          </Row>

          <Row gutter={16}>
            <Col span={8}>
              <Form.Item
                name="level_rank"
                label="等级位次 (Rank)"
                tooltip="数字越大代表等级越高"
                rules={[{ required: true, message: "请输入等级位次" }]}
              >
                <InputNumber min={1} max={100} precision={0} style={{ width: "100%" }} />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item
                name="discount_percent"
                label="折扣优惠 (%)"
                tooltip="100% 表示不打折，95% 表示 9.5 折"
                rules={[{ required: true, message: "请填写折扣百分比" }]}
              >
                <InputNumber min={0} max={100} precision={2} step={1} suffix="%" style={{ width: "100%" }} />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item name="sort_order" label="展示排序">
                <InputNumber min={0} precision={0} style={{ width: "100%" }} placeholder="选填" />
              </Form.Item>
            </Col>
          </Row>

          <Divider titlePlacement="start" style={{ margin: "8px 0 16px" }}>
            自动晋升门槛配置
          </Divider>

          {!canEditConditionsInModal ? (
            <Alert
              showIcon
              type="info"
              style={{ marginBottom: 16 }}
              title="当前账号缺少晋升条件维护权限，本次仅保存等级基础信息。"
            />
          ) : (
            <>
              <Row gutter={16}>
                <Col span={12}>
                  <Form.Item name="consumption_aggregation" label="消费方式" rules={[{ required: true }]}>
                    <Radio.Group
                      options={[
                        { label: "一次性（单笔）", value: "single" },
                        { label: "累计", value: "cumulative" },
                      ]}
                    />
                  </Form.Item>
                </Col>
                <Col span={12}>
                  <Form.Item
                    name="consumption_amount"
                    label="消费金额 (HKD)"
                    extra="填写 0 可作为默认基础等级门槛；留空表示不限制消费金额"
                  >
                    <InputNumber min={0} precision={2} step={100} prefix="HKD" style={{ width: "100%" }} />
                  </Form.Item>
                </Col>
              </Row>

              <Row gutter={16}>
                <Col span={12}>
                  <Form.Item
                    name="purchase_count_threshold"
                    label="购买数量 (件)"
                    extra="填 0 或留空表示不限；填 >= 1 时成交件数达标才可晋升"
                  >
                    <InputNumber min={0} precision={0} step={1} suffix="件" style={{ width: "100%" }} />
                  </Form.Item>
                </Col>
                <Col span={12}>
                  <Form.Item name="purchase_count_aggregation" label="购买数量统计方式">
                    <Radio.Group
                      options={[
                        { label: "累计", value: "cumulative" },
                        { label: "一次性（单笔）", value: "single" },
                      ]}
                    />
                  </Form.Item>
                </Col>
              </Row>

              <Row gutter={16}>
                <Col span={12}>
                  <Form.Item
                    name="points_threshold"
                    label="所需积分"
                    extra="填 0 或留空表示不限积分门槛"
                  >
                    <InputNumber min={0} precision={0} step={10} suffix="分" style={{ width: "100%" }} />
                  </Form.Item>
                </Col>
                <Col span={12}>
                  <Form.Item name="is_active" label="等级启用状态" valuePropName="checked">
                    <Switch checkedChildren="启用" unCheckedChildren="停用" />
                  </Form.Item>
                </Col>
              </Row>
            </>
          )}

          {!canEditConditionsInModal && (
            <Form.Item name="is_active" label="等级启用状态" valuePropName="checked">
              <Switch checkedChildren="启用" unCheckedChildren="停用" />
            </Form.Item>
          )}
        </Form>
      </Modal>

      {/* 单等级专属全部晋升条件抽屉（支持直邀人数等高级扩展条件与明细排查） */}
      <Drawer
        open={Boolean(drawerLevel)}
        title={drawerLevel ? `全部晋升条件：${drawerLevel.name}（${drawerLevel.code}）` : "全部晋升条件"}
        width={780}
        onClose={() => setDrawerLevelId(null)}
        extra={
          drawerLevel && canCondsCreate ? (
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => {
                setEditingCond(null);
                condForm.resetFields();
                condForm.setFieldsValue({
                  level_id: drawerLevel.id,
                  metric: "invite_count",
                  aggregation: "cumulative",
                  is_active: true,
                  effective_at: new Date().toISOString(),
                });
                setCondModalOpen(true);
              }}
            >
              新增扩展条件
            </Button>
          ) : null
        }
      >
        {drawerLevel && (
          <Space direction="vertical" size={16} style={{ width: "100%" }}>
            <Alert
              showIcon
              type="info"
              title="常规消费金额、购买数量与所需积分可直接在“编辑”弹窗一站式设置；此处用于查看全部生效/停用记录，或补充直邀人数等高级条件。"
            />
            <Table<MemberLevelConditionRead>
              rowKey="id"
              size="small"
              pagination={false}
              dataSource={drawerLevel.conditions ?? []}
              scroll={{ x: "max-content" }}
              columns={drawerColumns.map((col) => ({
                ...col,
                onHeaderCell: () => ({ style: { whiteSpace: "nowrap" } }),
                onCell: () => ({ style: { whiteSpace: "nowrap" } }),
              }))}
            />
          </Space>
        )}
      </Drawer>

      {/* 抽屉内单条高级条件编辑弹窗 */}
      <Modal
        title={editingCond ? "编辑晋升条件" : "新增晋升条件"}
        open={condModalOpen}
        mask={{ closable: false }}
        closable={!saveCondMutation.isPending}
        keyboard={!saveCondMutation.isPending}
        cancelButtonProps={{ disabled: saveCondMutation.isPending }}
        onCancel={() => {
          if (saveCondMutation.isPending) return;
          setCondModalOpen(false);
          setEditingCond(null);
        }}
        onOk={() => condForm.submit()}
        confirmLoading={saveCondMutation.isPending}
      >
        <Form
          form={condForm}
          layout="vertical"
          disabled={saveCondMutation.isPending}
          onFinish={(values) => saveCondMutation.mutate(values)}
        >
          <Form.Item name="level_id" hidden rules={[{ required: true }]}>
            <Input />
          </Form.Item>
          <Form.Item name="metric" label="指标类型" rules={[{ required: true }]}>
            <Select
              options={[
                { value: "consumption", label: "消费金额（HKD）" },
                { value: "purchase_count", label: "购买数量（件）" },
                { value: "points", label: "积分积累（分）" },
                { value: "invite_count", label: "直邀人数（人）" },
              ]}
            />
          </Form.Item>
          <Form.Item name="aggregation" label="统计方式" rules={[{ required: true }]}>
            <Select
              options={[
                { value: "cumulative", label: "累计达标（cumulative）" },
                { value: "single", label: "一次性单笔达标（single）" },
              ]}
            />
          </Form.Item>
          {watchedMetric === "consumption" ? (
            <Form.Item name="amount_threshold" label="金额门槛（HKD）" rules={[{ required: true, message: "请输入金额门槛" }]}>
              <InputNumber stringMode min="0" precision={2} step="100" style={{ width: "100%" }} placeholder="如 8000.00" />
            </Form.Item>
          ) : (
            <Form.Item
              name="count_threshold"
              label={
                watchedMetric === "purchase_count"
                  ? "购买数量门槛（件）"
                  : watchedMetric === "points"
                    ? "积分门槛（分）"
                    : "直邀人数门槛（人）"
              }
              rules={[{ required: true, message: "请输入数量门槛" }]}
            >
              <InputNumber min={0} precision={0} step={1} style={{ width: "100%" }} placeholder="如 1" />
            </Form.Item>
          )}
          <Form.Item name="effective_at" label="生效时间 (ISO 8601)" rules={[{ required: true }]}>
            <Input placeholder="例如：2026-12-25T00:00:00Z" />
          </Form.Item>
          <Form.Item name="is_active" label="是否启用" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Modal>
    </PageFrame>
  );
}
