import type { DirectSalesBucketRead, ExcelBatchHistoryRead } from "@ckcoral/api-client";
import { formatDateTime } from "@ckcoral/datetime";
import { ReloadOutlined } from "@ant-design/icons";
import { useQuery } from "@tanstack/react-query";
import { Alert, Button, Card, Col, Progress, Radio, Row, Select, Space, Statistic, Table, Tag, Typography } from "antd";
import { useState } from "react";

import { PageFrame } from "@/components/PageFrame";
import { canAccess, useCurrentAdmin } from "@/features/auth";
import { directExcelApi } from "@/lib/api/direct-excel";
import { errorMessage } from "@/lib/api/http";

export function DirectSalesDashboardPage() {
  const admin = useCurrentAdmin();
  const allowed = canAccess(admin, "dashboard:direct-read");
  const canReadBatches = canAccess(admin, "orders:read");

  const [granularity, setGranularity] = useState<"day" | "week">("day");
  const [days, setDays] = useState<number>(30);
  const [batchPage, setBatchPage] = useState(1);

  const dashboardQuery = useQuery({
    queryKey: ["admin-direct-sales-dashboard", granularity, days],
    queryFn: () => directExcelApi.salesDashboard({ granularity, days }),
    enabled: allowed,
  });

  const batchesQuery = useQuery({
    queryKey: ["admin-direct-excel-batches", batchPage],
    queryFn: () => directExcelApi.listBatches({ page: batchPage, page_size: 10 }),
    enabled: allowed && canReadBatches,
  });

  if (!allowed) {
    return (
      <PageFrame
        title="直购销量看板"
        description="按日或按周统计 HKD 单件直购当面交收销量趋势，严格区分已成交与待交易并排除取消单。"
      >
        <Alert type="warning" showIcon title="当前账号缺少 dashboard:direct-read 权限。" />
      </PageFrame>
    );
  }

  const data = dashboardQuery.data;
  const maxAmount = Math.max(
    1,
    ...(data?.buckets ?? []).map((item) => Number(item.completed_amount) || 0),
  );

  return (
    <PageFrame
      title="直购销量看板"
      description="按日或按周统计 HKD 单件直购当面交收销量趋势，严格区分已成交与待交易并排除取消单，同时可回溯 Excel 导入批次审计记录。"
      action={
        <Space wrap>
          <Radio.Group
            value={granularity}
            onChange={(event) => setGranularity(event.target.value as "day" | "week")}
            optionType="button"
            options={[
              { label: "按日统计", value: "day" },
              { label: "按周统计", value: "week" },
            ]}
          />
          <Select<number>
            value={days}
            style={{ width: 120 }}
            onChange={(value) => setDays(value)}
            options={[
              { label: "近 7 天", value: 7 },
              { label: "近 14 天", value: 14 },
              { label: "近 30 天", value: 30 },
              { label: "近 60 天", value: 60 },
              { label: "近 90 天", value: 90 },
            ]}
          />
          <Button icon={<ReloadOutlined />} onClick={() => void dashboardQuery.refetch()}>
            刷新
          </Button>
        </Space>
      }
    >
      {dashboardQuery.error && (
        <Alert type="error" showIcon style={{ marginBottom: 16 }} title={errorMessage(dashboardQuery.error)} />
      )}

      <Row gutter={[12, 12]} style={{ marginBottom: 16 }}>
        <Col xs={12} md={5}>
          <Card size="small">
            <Statistic title="区间已成交单数" value={data?.completed_count_sum ?? 0} />
          </Card>
        </Col>
        <Col xs={12} md={5}>
          <Card size="small">
            <Statistic title="区间已成交额 (HKD)" value={data?.completed_amount_sum ?? "0.00"} />
          </Card>
        </Col>
        <Col xs={12} md={5}>
          <Card size="small">
            <Statistic title="区间待交易单数" value={data?.pending_count_sum ?? 0} />
          </Card>
        </Col>
        <Col xs={12} md={5}>
          <Card size="small">
            <Statistic title="区间待交易额 (HKD)" value={data?.pending_amount_sum ?? "0.00"} />
          </Card>
        </Col>
        <Col xs={12} md={4}>
          <Card size="small">
            <Statistic title="已取消（不计销量）" value={data?.cancelled_count_sum ?? 0} />
          </Card>
        </Col>
      </Row>

      <Card title="直购成交与待交易趋势明细" style={{ marginBottom: 16 }}>
        <Table<DirectSalesBucketRead>
          size="small"
          rowKey="bucket_label"
          loading={dashboardQuery.isFetching}
          dataSource={[...(data?.buckets ?? [])].reverse()}
          pagination={{ pageSize: 15 }}
          columns={[
            {
              title: granularity === "day" ? "日期" : "自然周",
              dataIndex: "bucket_label",
              width: 130,
              render: (val: string) => <Typography.Text code>{val}</Typography.Text>,
            },
            {
              title: "已成交单数",
              dataIndex: "completed_count",
              width: 110,
            },
            {
              title: "已成交额 (HKD)",
              dataIndex: "completed_amount",
              width: 240,
              render: (_: unknown, row: DirectSalesBucketRead) => {
                const numeric = Number(row.completed_amount) || 0;
                const percent = Math.round((numeric / maxAmount) * 100);
                return (
                  <Space direction="vertical" size={2} style={{ width: "100%" }}>
                    <Typography.Text strong>HKD {row.completed_amount}</Typography.Text>
                    <Progress percent={percent} showInfo={false} size="small" />
                  </Space>
                );
              },
            },
            {
              title: "待交易单数",
              dataIndex: "pending_count",
              width: 110,
            },
            {
              title: "待交易额 (HKD)",
              dataIndex: "pending_amount",
              width: 150,
              render: (val: string) => `HKD ${val}`,
            },
            {
              title: "已取消单数",
              dataIndex: "cancelled_count",
              width: 110,
            },
          ]}
        />
      </Card>

      {canReadBatches && (
        <Card title="最近 Excel 商品导入与订单回导审计批次">
          <Table<ExcelBatchHistoryRead>
            size="small"
            rowKey="id"
            loading={batchesQuery.isFetching}
            dataSource={batchesQuery.data?.items ?? []}
            pagination={{
              current: batchPage,
              pageSize: 10,
              total: batchesQuery.data?.total ?? 0,
              onChange: (next) => setBatchPage(next),
            }}
            columns={[
              {
                title: "类型",
                dataIndex: "kind",
                width: 120,
                render: (kind: string) =>
                  kind === "goods_import" ? <Tag color="blue">商品导入</Tag> : <Tag color="purple">订单回导</Tag>,
              },
              {
                title: "文件名",
                dataIndex: "original_filename",
              },
              {
                title: "模板版本",
                dataIndex: "template_version",
                width: 150,
                render: (val: string) => <Typography.Text code>{val}</Typography.Text>,
              },
              {
                title: "状态",
                dataIndex: "status",
                width: 100,
                render: (val: string) =>
                  val === "committed" ? <Tag color="success">已提交</Tag> : <Tag color="processing">{val}</Tag>,
              },
              {
                title: "预检 / 执行结果",
                key: "stats",
                width: 260,
                render: (_: unknown, row: ExcelBatchHistoryRead) =>
                  `总 ${row.total_rows}（有效 ${row.valid_rows} / 异常 ${row.invalid_rows}）｜成功 ${row.succeeded_rows} / 跳过 ${row.skipped_rows} / 失败 ${row.failed_rows}`,
              },
              {
                title: "发起时间",
                dataIndex: "created_at",
                width: 180,
                render: (_: unknown, row: ExcelBatchHistoryRead) => formatDateTime(row.created_at),
              },
            ]}
          />
        </Card>
      )}
    </PageFrame>
  );
}

export default DirectSalesDashboardPage;
