import type { DirectOrderRead, ExcelBatchCommitOut, OrderExcelPreviewRead } from "@ckcoral/api-client";
import { formatDateTime } from "@ckcoral/datetime";

type DirectOrderStatus = DirectOrderRead["status"];
import {
  BellOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  DownloadOutlined,
  EyeOutlined,
  FileExcelOutlined,
  ReloadOutlined,
  SearchOutlined,
} from "@ant-design/icons";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  App,
  Badge,
  Button,
  Card,
  Col,
  Descriptions,
  Drawer,
  Flex,
  Input,
  Modal,
  Row,
  Select,
  Space,
  Statistic,
  Table,
  Tag,
  Timeline,
  Typography,
} from "antd";
import type { ChangeEvent, Key } from "react";
import { useRef, useState } from "react";

import { PageFrame } from "@/components/PageFrame";
import { ResourceTable } from "@/components/ResourceTable";
import { StandardConfirmModal } from "@/components/StandardConfirmModal";
import { canAccess, useCurrentAdmin } from "@/features/auth";
import { directCommerceApi } from "@/lib/api/direct-commerce";
import { directExcelApi } from "@/lib/api/direct-excel";
import { errorMessage } from "@/lib/api/http";

const STATUS_META: Record<DirectOrderStatus, { label: string; color: string }> = {
  pending_meetup: { label: "待交易", color: "processing" },
  completed: { label: "已完成", color: "success" },
  cancelled: { label: "已取消", color: "default" },
};

export function DirectOrdersPage() {
  const { message } = App.useApp();
  const admin = useCurrentAdmin();
  const client = useQueryClient();

  const allowed = canAccess(admin, "orders:read");
  const canComplete = canAccess(admin, "orders:direct-complete");
  const canCancel = canAccess(admin, "orders:direct-cancel");
  const canRemark = canAccess(admin, "orders:remark");
  const canExport = canAccess(admin, "orders:export");
  const canImport = canAccess(admin, "orders:import");

  const [page, setPage] = useState(1);
  const [status, setStatus] = useState<DirectOrderStatus | undefined>(undefined);
  const [keywordDraft, setKeywordDraft] = useState("");
  const [keyword, setKeyword] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [selectedKeys, setSelectedKeys] = useState<Key[]>([]);
  const [selectedRows, setSelectedRows] = useState<DirectOrderRead[]>([]);
  const [detailOrderId, setDetailOrderId] = useState<string | null>(null);
  const [remarkTarget, setRemarkTarget] = useState<DirectOrderRead | null>(null);
  const [remarkDraft, setRemarkDraft] = useState("");
  const [confirmAction, setConfirmAction] = useState<
    { kind: "complete" | "cancel"; orderIds: string[]; title: string; desc: string } | undefined
  >();
  const [submitting, setSubmitting] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [importModalOpen, setImportModalOpen] = useState(false);
  const [importPreview, setImportPreview] = useState<OrderExcelPreviewRead | null>(null);
  const [importCommitResult, setImportCommitResult] = useState<ExcelBatchCommitOut | null>(null);
  const [importBusy, setImportBusy] = useState(false);
  const lock = useRef(false);

  const noticeQuery = useQuery({
    queryKey: ["admin-direct-order-notice"],
    queryFn: () => directExcelApi.newOrderNotice(),
    enabled: allowed,
    refetchInterval: 60000,
  });

  const query = useQuery({
    queryKey: ["admin-direct-orders", page, status, keyword, startDate, endDate],
    queryFn: () =>
      directCommerceApi.listOrders({
        page,
        status,
        keyword: keyword || undefined,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
      }),
    enabled: allowed,
  });

  const detailQuery = useQuery({
    queryKey: ["admin-direct-order-detail", detailOrderId],
    queryFn: () => directCommerceApi.orderDetail(detailOrderId!),
    enabled: Boolean(detailOrderId),
  });

  const clearSelection = () => {
    setSelectedKeys([]);
    setSelectedRows([]);
  };

  const refresh = async () => {
    await Promise.all([
      client.invalidateQueries({ queryKey: ["admin-direct-orders"] }),
      client.invalidateQueries({ queryKey: ["admin-direct-order-notice"] }),
    ]);
    if (detailOrderId) {
      await client.invalidateQueries({ queryKey: ["admin-direct-order-detail", detailOrderId] });
    }
  };

  const handleMarkOrdersRead = async () => {
    try {
      await directExcelApi.markOrdersRead();
      message.success("已更新您的新单提醒已读游标");
      await client.invalidateQueries({ queryKey: ["admin-direct-order-notice"] });
    } catch (caught) {
      message.error(errorMessage(caught));
    }
  };

  const handleExportXlsx = async () => {
    setExporting(true);
    try {
      await directExcelApi.exportOrdersXlsx({
        status,
        keyword: keyword || undefined,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
      });
      message.success("订单表格导出已开始下载");
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      setExporting(false);
    }
  };

  const handlePreviewOrdersFile = async (event: ChangeEvent<globalThis.HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setImportBusy(true);
    setImportCommitResult(null);
    try {
      const preview = await directExcelApi.previewOrders(file);
      setImportPreview(preview);
      message.success(
        `识别模板 ${preview.template_version}：共 ${preview.total_rows} 行，可执行 ${preview.valid_rows} 行，异常 ${preview.invalid_rows} 行`,
      );
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      setImportBusy(false);
    }
  };

  const handleCommitOrdersImport = async () => {
    if (!importPreview || importBusy) return;
    setImportBusy(true);
    try {
      const result = await directExcelApi.commitOrders(importPreview.batch_id);
      setImportCommitResult(result);
      message.success(
        `订单回导完成：成功 ${result.succeeded_rows}、跳过 ${result.skipped_rows}、失败 ${result.failed_rows}`,
      );
      await refresh();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      setImportBusy(false);
    }
  };

  const executeOrderAction = async () => {
    if (!confirmAction || lock.current) return;
    lock.current = true;
    setSubmitting(true);
    try {
      if (confirmAction.orderIds.length === 1) {
        const oid = confirmAction.orderIds[0]!;
        const res =
          confirmAction.kind === "complete"
            ? await directCommerceApi.completeSingle(oid, { reason: "运营确认当面交收完成" })
            : await directCommerceApi.cancelSingle(oid, { reason: "客服受理取消直购订单" });
        message.success(res.message);
      } else {
        const res =
          confirmAction.kind === "complete"
            ? await directCommerceApi.completeBatch({
                order_ids: confirmAction.orderIds,
                reason: "批量确认当面交收完成",
              })
            : await directCommerceApi.cancelBatch({
                order_ids: confirmAction.orderIds,
                reason: "批量客服取消直购订单",
              });
        message.success(`批处理完成：成功 ${res.succeeded_count}、跳过 ${res.skipped_count}、失败 ${res.failed_count}`);
      }
      setConfirmAction(undefined);
      clearSelection();
      await refresh();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      lock.current = false;
      setSubmitting(false);
    }
  };

  const saveRemark = async () => {
    if (!remarkTarget || lock.current) return;
    lock.current = true;
    setSubmitting(true);
    try {
      await directCommerceApi.updateRemark(remarkTarget.id, {
        revision: remarkTarget.revision,
        admin_remark: remarkDraft,
      });
      message.success("运营备注已保存");
      setRemarkTarget(null);
      await refresh();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      lock.current = false;
      setSubmitting(false);
    }
  };

  const summary = query.data?.summary;
  const hasBatch = canComplete || canCancel;

  return (
    <PageFrame
      title="直购订单工作台"
      description="统一管理 HKD 单件直购当面交收订单；单笔、批量与 Excel 回导复用同一领域引擎，保障积分赠返、等级升级与封存释放一致。"
      action={
        allowed ? (
          <Space wrap>
            <Badge count={noticeQuery.data?.new_pending_count ?? 0} overflowCount={99}>
              <Button icon={<BellOutlined />} onClick={() => void handleMarkOrdersRead()}>
                新待交易单（总 {noticeQuery.data?.total_pending_count ?? 0}）· 标记已读
              </Button>
            </Badge>
            {canExport && (
              <Button
                icon={<DownloadOutlined />}
                loading={exporting}
                onClick={() => void handleExportXlsx()}
              >
                导出筛选 Excel
              </Button>
            )}
            {canImport && (
              <Button
                type="primary"
                icon={<FileExcelOutlined />}
                onClick={() => {
                  setImportPreview(null);
                  setImportCommitResult(null);
                  setImportModalOpen(true);
                }}
              >
                防错列回导订单
              </Button>
            )}
          </Space>
        ) : null
      }
    >
      {!allowed ? (
        <Alert showIcon type="warning" title="当前账号缺少 orders:read 权限，无法查看直购订单。" />
      ) : (
        <>
          <Row gutter={[12, 12]} style={{ marginBottom: 16 }}>
            <Col xs={12} md={4}>
              <Card size="small">
                <Statistic title="筛选总单数" value={summary?.total_count ?? 0} />
              </Card>
            </Col>
            <Col xs={12} md={5}>
              <Card size="small">
                <Statistic title="待交易额 (HKD)" value={summary?.payable_amount_sum ?? "0.00"} />
              </Card>
            </Col>
            <Col xs={12} md={5}>
              <Card size="small">
                <Statistic title="已完成额 (HKD)" value={summary?.completed_amount_sum ?? "0.00"} />
              </Card>
            </Col>
            <Col xs={12} md={5}>
              <Card size="small">
                <Statistic title="商品原价合计 (HKD)" value={summary?.original_amount_sum ?? "0.00"} />
              </Card>
            </Col>
            <Col xs={12} md={5}>
              <Card size="small">
                <Statistic title="抵扣总积分" value={summary?.points_used_sum ?? 0} />
              </Card>
            </Col>
          </Row>

          <Flex justify="space-between" align="center" wrap="wrap" gap={12} style={{ marginBottom: 16 }}>
            <Space wrap>
              <Input
                allowClear
                prefix={<SearchOutlined />}
                placeholder="订单号 / 货号 / 用户名 / 手机"
                style={{ width: 230 }}
                value={keywordDraft}
                onChange={(event) => setKeywordDraft(event.target.value)}
                onPressEnter={() => {
                  setPage(1);
                  clearSelection();
                  setKeyword(keywordDraft.trim());
                }}
              />
              <Select
                allowClear
                placeholder="订单状态"
                style={{ width: 120 }}
                value={status}
                options={[
                  { label: "待交易", value: "pending_meetup" },
                  { label: "已完成", value: "completed" },
                  { label: "已取消", value: "cancelled" },
                ]}
                onChange={(value) => {
                  setStatus(value);
                  setPage(1);
                  clearSelection();
                }}
              />
              <Input
                type="date"
                style={{ width: 150 }}
                value={startDate}
                onChange={(event) => {
                  setStartDate(event.target.value);
                  setPage(1);
                }}
              />
              <Input
                type="date"
                style={{ width: 150 }}
                value={endDate}
                onChange={(event) => {
                  setEndDate(event.target.value);
                  setPage(1);
                }}
              />
              <Button
                type="primary"
                icon={<SearchOutlined />}
                onClick={() => {
                  setPage(1);
                  clearSelection();
                  setKeyword(keywordDraft.trim());
                }}
              >
                查询
              </Button>
              <Button
                icon={<ReloadOutlined />}
                onClick={() => {
                  setKeywordDraft("");
                  setKeyword("");
                  setStatus(undefined);
                  setStartDate("");
                  setEndDate("");
                  setPage(1);
                  clearSelection();
                }}
              >
                重置
              </Button>
            </Space>

            {hasBatch && selectedRows.length > 0 && (
              <Space wrap>
                <Typography.Text type="secondary">已选 {selectedRows.length} 单</Typography.Text>
                {canComplete && (
                  <Button
                    type="primary"
                    size="small"
                    icon={<CheckCircleOutlined />}
                    onClick={() =>
                      setConfirmAction({
                        kind: "complete",
                        orderIds: selectedRows.map((row) => row.id),
                        title: "确认批量当面交易完成",
                        desc: `将对已选中的 ${selectedRows.length} 张订单执行当面成交确认（仅处理待交易单，其余自动跳过），同步发放赠分并复算等级。`,
                      })
                    }
                  >
                    批量交易完成
                  </Button>
                )}
                {canCancel && (
                  <Button
                    danger
                    size="small"
                    icon={<CloseCircleOutlined />}
                    onClick={() =>
                      setConfirmAction({
                        kind: "cancel",
                        orderIds: selectedRows.map((row) => row.id),
                        title: "确认批量客服取消",
                        desc: `将对已选中的 ${selectedRows.length} 张订单执行取消（仅处理待交易单），原额返还抵扣积分并按封存态决定货品是否恢复上架。`,
                      })
                    }
                  >
                    批量取消
                  </Button>
                )}
                <Button size="small" onClick={clearSelection}>
                  清空选择
                </Button>
              </Space>
            )}
          </Flex>

          <ResourceTable<DirectOrderRead>
            title="直购订单列表"
            rows={query.data?.items ?? []}
            loading={query.isLoading}
            fetching={query.isFetching}
            error={query.error}
            retry={query.refetch}
            total={query.data?.total ?? 0}
            page={page}
            onPage={(nextPage) => {
              setPage(nextPage);
              clearSelection();
            }}
            selection={
              hasBatch
                ? {
                    keys: selectedKeys,
                    disabled: submitting,
                    onChange: (keys, rows) => {
                      setSelectedKeys(keys);
                      setSelectedRows(rows);
                    },
                  }
                : undefined
            }
            columns={[
              {
                title: "订单号",
                dataIndex: "order_no",
                render: (_, row) => <Typography.Text code>{row.order_no ?? row.id.slice(0, 8)}</Typography.Text>,
              },
              {
                title: "货号 / 商品",
                dataIndex: "product_name",
                render: (_, row) => (
                  <Space size={6}>
                    {row.purchase_mode === "normal_goods" && <Tag color="cyan">正常物品</Tag>}
                    <span>{`${row.goods_sn ?? "-"} ${row.product_name ?? ""}`}</span>
                  </Space>
                ),
              },
              {
                title: "数量",
                dataIndex: "quantity",
                render: (_, row) => `${row.quantity ?? 1} 件`,
              },
              {
                title: "会员",
                dataIndex: "username",
                render: (_, row) => `${row.username}（${row.member_level_name ?? "普通会员"}）`,
              },
              {
                title: "原价 / 优惠",
                key: "orig",
                render: (_, row) => `${row.currency} ${row.original_amount} / -${row.rank_discount_amount}`,
              },
              {
                title: "积分抵扣",
                dataIndex: "points_used",
                render: (_, row) => `${row.points_used} 分`,
              },
              {
                title: "待交易额",
                dataIndex: "total_amount",
                render: (_, row) => (
                  <Typography.Text strong>
                    {row.currency} {row.total_amount}
                  </Typography.Text>
                ),
              },
              {
                title: "状态",
                dataIndex: "status",
                render: (_, row) => {
                  const meta = STATUS_META[row.status];
                  return <Tag color={meta.color}>{meta.label}</Tag>;
                },
              },
              {
                title: "操作",
                key: "actions",
                width: "1%",
                render: (_, row) => (
                  <Space size={4}>
                    <Button
                      type="link"
                      size="small"
                      icon={<EyeOutlined />}
                      onClick={() => setDetailOrderId(row.id)}
                    >
                      详情
                    </Button>
                    {canRemark && (
                      <Button
                        type="link"
                        size="small"
                        onClick={() => {
                          setRemarkTarget(row);
                          setRemarkDraft(row.admin_remark);
                        }}
                      >
                        备注
                      </Button>
                    )}
                    {canComplete && row.status === "pending_meetup" && (
                      <Button
                        type="link"
                        size="small"
                        onClick={() =>
                          setConfirmAction({
                            kind: "complete",
                            orderIds: [row.id],
                            title: "确认当面交易完成",
                            desc: `是否已与会员「${row.username}」完成订单 ${row.order_no ?? row.id}（${row.currency} ${row.total_amount}）当面交收？`,
                          })
                        }
                      >
                        交易完成
                      </Button>
                    )}
                    {canCancel && row.status === "pending_meetup" && (
                      <Button
                        type="link"
                        size="small"
                        danger
                        onClick={() =>
                          setConfirmAction({
                            kind: "cancel",
                            orderIds: [row.id],
                            title: "确认客服取消订单",
                            desc:
                              row.purchase_mode === "normal_goods"
                                ? `确定取消订单 ${row.order_no ?? row.id} 吗？取消后将退还 ${row.points_used} 积分，并回补 ${row.quantity ?? 1} 件可用库存（保持商品原上下架状态）。`
                                : `确定取消订单 ${row.order_no ?? row.id} 吗？取消后将退还 ${row.points_used} 积分，未封存商品自动恢复可售。`,
                          })
                        }
                      >
                        取消
                      </Button>
                    )}
                  </Space>
                ),
              },
            ]}
          />
        </>
      )}

      <StandardConfirmModal
        open={Boolean(confirmAction)}
        title={confirmAction?.title ?? ""}
        description={confirmAction?.desc ?? ""}
        loading={submitting}
        onCancel={() => setConfirmAction(undefined)}
        onConfirm={executeOrderAction}
      />

      <Modal
        open={Boolean(remarkTarget)}
        title={`运营备注：${remarkTarget?.order_no ?? ""}`}
        confirmLoading={submitting}
        onCancel={() => setRemarkTarget(null)}
        onOk={() => void saveRemark()}
      >
        <Input.TextArea
          rows={4}
          maxLength={500}
          value={remarkDraft}
          onChange={(event) => setRemarkDraft(event.target.value)}
          placeholder="记录当面交收约定时间、地点或客服备注（不影响金额与状态）"
        />
      </Modal>

      <Drawer
        open={Boolean(detailOrderId)}
        title="直购订单详情与操作日志"
        width={620}
        onClose={() => setDetailOrderId(null)}
      >
        {detailQuery.data && (
          <Space direction="vertical" size={16} style={{ width: "100%" }}>
            <Descriptions bordered column={2} size="small">
              <Descriptions.Item label="订单号">{detailQuery.data.order_no}</Descriptions.Item>
              <Descriptions.Item label="状态">{STATUS_META[detailQuery.data.status].label}</Descriptions.Item>
              <Descriptions.Item label="会员">{detailQuery.data.username}</Descriptions.Item>
              <Descriptions.Item label="等级">{detailQuery.data.member_level_name ?? "普通会员"}</Descriptions.Item>
              <Descriptions.Item label="货号">{detailQuery.data.goods_sn ?? "-"}</Descriptions.Item>
              <Descriptions.Item label="商品">{detailQuery.data.product_name ?? "-"}</Descriptions.Item>
              <Descriptions.Item label="商品类型">
                {detailQuery.data.purchase_mode === "normal_goods" ? "正常物品" : "单件直购"}
              </Descriptions.Item>
              <Descriptions.Item label="单价 / 数量">
                {detailQuery.data.currency} {detailQuery.data.unit_price} × {detailQuery.data.quantity ?? 1} 件
              </Descriptions.Item>
              <Descriptions.Item label="原价">
                {detailQuery.data.currency} {detailQuery.data.original_amount}
              </Descriptions.Item>
              <Descriptions.Item label="会员优惠">
                -{detailQuery.data.currency} {detailQuery.data.rank_discount_amount}
              </Descriptions.Item>
              <Descriptions.Item label="抵扣积分">{detailQuery.data.points_used} 分</Descriptions.Item>
              <Descriptions.Item label="待交易/实付额">
                {detailQuery.data.currency} {detailQuery.data.total_amount}
              </Descriptions.Item>
              <Descriptions.Item label="运营备注" span={2}>
                {detailQuery.data.admin_remark || "无"}
              </Descriptions.Item>
            </Descriptions>

            <Typography.Title level={5}>状态操作历史</Typography.Title>
            <Timeline
              items={detailQuery.data.events.map((ev) => ({
                children: `${formatDateTime(ev.created_at)} · [${ev.operation_source}] ${ev.from_status ?? "新建"} -> ${ev.to_status}（${ev.reason}）`,
              }))}
            />
          </Space>
        )}
      </Drawer>

      <Modal
        open={importModalOpen}
        width={960}
        title="直购订单防错列两阶段 Excel 回导"
        onCancel={() => {
          if (!importBusy) setImportModalOpen(false);
        }}
        footer={
          <Space>
            <Button disabled={importBusy} onClick={() => setImportModalOpen(false)}>
              关闭
            </Button>
            {importPreview && !importCommitResult && importPreview.valid_rows > 0 && (
              <Button type="primary" loading={importBusy} onClick={() => void handleCommitOrdersImport()}>
                确认执行 {importPreview.valid_rows} 条订单变更
              </Button>
            )}
          </Space>
        }
      >
        <Space direction="vertical" style={{ width: "100%" }} size={12}>
          <Alert
            type="info"
            showIcon
            title="严格按表头名称解析「订单号」「订单状态」「运营备注」，兼容 9 列旧表与 10/11 列新导出表，彻底杜绝把会员等级当状态写入；仅修改订单交收状态与备注，不覆写会员资料。"
          />
          <input
            type="file"
            accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            disabled={importBusy}
            onChange={(event) => void handlePreviewOrdersFile(event)}
          />
          {importPreview && (
            <>
              <Space wrap>
                <Tag color="blue">识别模板：{importPreview.template_version}</Tag>
                <Tag>总行数：{importPreview.total_rows}</Tag>
                <Tag color="green">可执行：{importPreview.valid_rows}</Tag>
                <Tag color="default">跳过：{importPreview.skip_rows}</Tag>
                <Tag color="red">拦截异常：{importPreview.invalid_rows}</Tag>
              </Space>
              <Table
                size="small"
                rowKey="row_number"
                pagination={{ pageSize: 8 }}
                dataSource={importPreview.rows}
                columns={[
                  { title: "行号", dataIndex: "row_number", width: 65 },
                  { title: "订单号", dataIndex: "order_no", width: 170 },
                  { title: "现状态", dataIndex: "current_status", width: 110 },
                  { title: "目标状态", dataIndex: "target_status", width: 110 },
                  {
                    title: "预计积分变动",
                    dataIndex: "estimated_points_change",
                    width: 110,
                    render: (val: number) => (val > 0 ? `+${val}` : val),
                  },
                  {
                    title: "预检结果",
                    dataIndex: "preview_status",
                    width: 90,
                    render: (val: string) =>
                      val === "ready" ? (
                        <Tag color="green">执行</Tag>
                      ) : val === "skip" ? (
                        <Tag color="default">跳过</Tag>
                      ) : (
                        <Tag color="red">拒绝</Tag>
                      ),
                  },
                  { title: "说明", dataIndex: "message" },
                ]}
              />
            </>
          )}
          {importCommitResult && (
            <Alert
              type="success"
              showIcon
              title={`订单回导已完成：成功 ${importCommitResult.succeeded_rows} 行，跳过 ${importCommitResult.skipped_rows} 行，失败 ${importCommitResult.failed_rows} 行`}
            />
          )}
        </Space>
      </Modal>
    </PageFrame>
  );
}

export default DirectOrdersPage;
