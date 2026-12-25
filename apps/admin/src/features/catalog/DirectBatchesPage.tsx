import type { DirectProductCardRead, ExcelBatchCommitOut, GoodsExcelPreviewRead } from "@ckcoral/api-client";
import {
  FileExcelOutlined,
  LockOutlined,
  PlayCircleOutlined,
  ReloadOutlined,
  RocketOutlined,
  SearchOutlined,
} from "@ant-design/icons";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, App, Button, Card, Col, Flex, Input, Modal, Row, Space, Statistic, Table, Tag, Typography } from "antd";
import type { ChangeEvent } from "react";
import { useRef, useState } from "react";

import { PageFrame } from "@/components/PageFrame";
import { ResourceTable } from "@/components/ResourceTable";
import { StandardConfirmModal } from "@/components/StandardConfirmModal";
import { canAccess, useCurrentAdmin } from "@/features/auth";
import { directCommerceApi } from "@/lib/api/direct-commerce";
import { directExcelApi } from "@/lib/api/direct-excel";
import { errorMessage } from "@/lib/api/http";

export function DirectBatchesPage() {
  const { message } = App.useApp();
  const admin = useCurrentAdmin();
  const client = useQueryClient();

  const allowed = canAccess(admin, "products:read");
  const canSeal = canAccess(admin, "products:batch-seal");
  const canImport = canAccess(admin, "products:import");

  const [page, setPage] = useState(1);
  const [searchDraft, setSearchDraft] = useState("");
  const [search, setSearch] = useState("");
  const [batchCode, setBatchCode] = useState("");
  const [sealModalOpen, setSealModalOpen] = useState(false);
  const [openSaleModalOpen, setOpenSaleModalOpen] = useState(false);
  const [importModalOpen, setImportModalOpen] = useState(false);
  const [importPreview, setImportPreview] = useState<GoodsExcelPreviewRead | null>(null);
  const [importCommitResult, setImportCommitResult] = useState<ExcelBatchCommitOut | null>(null);
  const [importBusy, setImportBusy] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const lock = useRef(false);

  const listQuery = useQuery({
    queryKey: ["admin-direct-products", page, search],
    queryFn: () => directCommerceApi.listProducts({ page, search: search || undefined }),
    enabled: allowed,
  });

  const previewQuery = useQuery({
    queryKey: ["admin-direct-open-preview", batchCode.trim()],
    queryFn: () => directCommerceApi.openSalePreview(batchCode.trim() || undefined),
    enabled: allowed,
  });

  const refreshAll = async () => {
    await Promise.all([
      client.invalidateQueries({ queryKey: ["admin-direct-products"] }),
      client.invalidateQueries({ queryKey: ["admin-direct-open-preview"] }),
    ]);
  };

  const handleSealBatch = async () => {
    if (lock.current) return;
    lock.current = true;
    setSubmitting(true);
    try {
      const res = await directCommerceApi.sealBatch({ batch_code: batchCode.trim() || null });
      message.success(`已封存 ${res.sealed_count} 件直购商品`);
      setSealModalOpen(false);
      await refreshAll();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      lock.current = false;
      setSubmitting(false);
    }
  };

  const handleOpenSale = async () => {
    if (lock.current) return;
    lock.current = true;
    setSubmitting(true);
    try {
      const res = await directCommerceApi.openSale({ batch_code: batchCode.trim() || null });
      message.success(
        `本次已开售上架 ${res.published_count} 件（跳过封存 ${res.skipped_sealed_count}、占用 ${res.skipped_reserved_count}、已售 ${res.skipped_sold_out_count}）`,
      );
      setOpenSaleModalOpen(false);
      await refreshAll();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      lock.current = false;
      setSubmitting(false);
    }
  };

  const handlePreviewGoodsFile = async (event: ChangeEvent<globalThis.HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setImportBusy(true);
    setImportCommitResult(null);
    try {
      const preview = await directExcelApi.previewGoods(file, batchCode.trim() || undefined);
      setImportPreview(preview);
      message.success(`预检完成：共 ${preview.total_rows} 行，可执行 ${preview.valid_rows} 行`);
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      setImportBusy(false);
    }
  };

  const handleCommitGoodsImport = async () => {
    if (!importPreview || importBusy) return;
    setImportBusy(true);
    try {
      const result = await directExcelApi.commitGoods(importPreview.batch_id);
      setImportCommitResult(result);
      message.success(
        `导入完成：成功 ${result.succeeded_rows}、跳过 ${result.skipped_rows}、失败 ${result.failed_rows}`,
      );
      await refreshAll();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      setImportBusy(false);
    }
  };

  return (
    <PageFrame
      title="直购批次管理"
      description="按四态模型（上架态、批次封存态、库存占用态、已售终态）管控单件直购货品开售，避免封存件或已占用货品被误上架；正常物品不受旧批一键封存影响。"
      action={
        canSeal || canImport ? (
          <Space>
            {canImport && (
              <Button
                icon={<FileExcelOutlined />}
                onClick={() => {
                  setImportPreview(null);
                  setImportCommitResult(null);
                  setImportModalOpen(true);
                }}
              >
                Excel 批量导入商品
              </Button>
            )}
            {canSeal && (
              <>
                <Button danger icon={<LockOutlined />} onClick={() => setSealModalOpen(true)}>
                  一键封存旧批
                </Button>
                <Button type="primary" icon={<RocketOutlined />} onClick={() => setOpenSaleModalOpen(true)}>
                  预览并一键开售
                </Button>
              </>
            )}
          </Space>
        ) : null
      }
    >
      {!allowed ? (
        <Alert showIcon type="warning" title="当前账号缺少 products:read 权限，无法查看直购批次商品。" />
      ) : (
        <>
          <Row gutter={[12, 12]} style={{ marginBottom: 16 }}>
            <Col xs={12} md={4}>
              <Card size="small">
                <Statistic title="本次可上架" value={previewQuery.data?.eligible_count ?? 0} />
              </Card>
            </Col>
            <Col xs={12} md={4}>
              <Card size="small">
                <Statistic title="已在售" value={previewQuery.data?.already_on_sale_count ?? 0} />
              </Card>
            </Col>
            <Col xs={12} md={4}>
              <Card size="small">
                <Statistic title="封存锁定" value={previewQuery.data?.skipped_sealed_count ?? 0} />
              </Card>
            </Col>
            <Col xs={12} md={4}>
              <Card size="small">
                <Statistic title="待交收占用" value={previewQuery.data?.skipped_reserved_count ?? 0} />
              </Card>
            </Col>
            <Col xs={12} md={4}>
              <Card size="small">
                <Statistic title="已成交终态" value={previewQuery.data?.skipped_sold_out_count ?? 0} />
              </Card>
            </Col>
            <Col xs={12} md={4}>
              <Card size="small">
                <Statistic title="无库存跳过" value={previewQuery.data?.skipped_no_stock_count ?? 0} />
              </Card>
            </Col>
          </Row>

          <Flex justify="space-between" align="center" wrap="wrap" gap={12} style={{ marginBottom: 16 }}>
            <Space wrap>
              <Input
                allowClear
                prefix={<SearchOutlined />}
                placeholder="按货号或商品名称搜索"
                style={{ width: 220 }}
                value={searchDraft}
                onChange={(event) => setSearchDraft(event.target.value)}
                onPressEnter={() => {
                  setPage(1);
                  setSearch(searchDraft.trim());
                }}
              />
              <Input
                allowClear
                placeholder="可选过滤批次号（用于预览/封存/开售）"
                style={{ width: 240 }}
                value={batchCode}
                onChange={(event) => setBatchCode(event.target.value)}
              />
              <Button
                type="primary"
                icon={<SearchOutlined />}
                onClick={() => {
                  setPage(1);
                  setSearch(searchDraft.trim());
                }}
              >
                查询
              </Button>
              <Button
                icon={<ReloadOutlined />}
                onClick={() => {
                  setSearchDraft("");
                  setSearch("");
                  setBatchCode("");
                  setPage(1);
                }}
              >
                重置
              </Button>
            </Space>
          </Flex>

          <ResourceTable<DirectProductCardRead>
            title="直购商品批次列表"
            rows={listQuery.data?.items ?? []}
            loading={listQuery.isLoading}
            fetching={listQuery.isFetching}
            error={listQuery.error}
            retry={listQuery.refetch}
            total={listQuery.data?.total ?? 0}
            page={page}
            onPage={setPage}
            columns={[
              {
                title: "货号",
                dataIndex: "sn",
                render: (_, row) => <Tag style={{ fontFamily: "monospace" }}>{row.sn ?? "-"}</Tag>,
              },
              {
                title: "商品名称",
                dataIndex: "name",
                render: (_, row) => (
                  <Space size={6}>
                    {row.has_video && <PlayCircleOutlined style={{ color: "#1677ff" }} />}
                    <Typography.Text>{row.name}</Typography.Text>
                  </Space>
                ),
              },
              {
                title: "分类",
                dataIndex: "category_name",
              },
              {
                title: "分类类型",
                dataIndex: "purchase_mode",
                render: (_, row) =>
                  row.purchase_mode === "normal_goods" ? (
                    <Tag color="cyan">正常物品</Tag>
                  ) : (
                    <Tag color="blue">单件直购</Tag>
                  ),
              },
              {
                title: "售价 (HKD)",
                dataIndex: "price",
                render: (_, row) => `HKD ${row.price}`,
              },
              {
                title: "批次号",
                dataIndex: "batch_code",
                render: (_, row) => row.batch_code ?? "-",
              },
              {
                title: "可用库存",
                dataIndex: "available_stock",
              },
              {
                title: "四态状态",
                key: "four_states",
                render: (_, row) => (
                  <Space size={4}>
                    {row.is_sold_out && <Tag color="default">已售终态</Tag>}
                    {row.is_batch_sealed && <Tag color="red">封存锁定</Tag>}
                    {!row.is_sold_out && !row.is_batch_sealed && row.status === "on_sale" && (
                      <Tag color="green">在售</Tag>
                    )}
                    {!row.is_sold_out && !row.is_batch_sealed && row.status !== "on_sale" && (
                      <Tag color="orange">下架待开售</Tag>
                    )}
                    {row.has_video && <Tag color="blue">含视频</Tag>}
                  </Space>
                ),
              },
            ]}
          />
        </>
      )}

      <StandardConfirmModal
        open={sealModalOpen}
        title="确认一键封存直购商品"
        description={
          batchCode.trim()
            ? `确定封存批次「${batchCode.trim()}」中全部未封存商品吗？封存后将自动下架且不随整批开售或取消自动恢复上架。`
            : "确定封存全部未封存直购商品吗？封存后将自动下架且不随整批开售或取消自动恢复上架。"
        }
        loading={submitting}
        onCancel={() => setSealModalOpen(false)}
        onConfirm={handleSealBatch}
      />

      <StandardConfirmModal
        open={openSaleModalOpen}
        title="确认执行一键开售上架"
        description={`本次预计上架 ${previewQuery.data?.eligible_count ?? 0} 件符合条件的新货（自动跳过封存 ${previewQuery.data?.skipped_sealed_count ?? 0} 件、待交收占用 ${previewQuery.data?.skipped_reserved_count ?? 0} 件、已成交 ${previewQuery.data?.skipped_sold_out_count ?? 0} 件）。确定继续？`}
        loading={submitting}
        onCancel={() => setOpenSaleModalOpen(false)}
        onConfirm={handleOpenSale}
      />

      <Modal
        open={importModalOpen}
        width={920}
        title="直购商品 Excel 两阶段导入（预检预览后再落库）"
        onCancel={() => {
          if (!importBusy) setImportModalOpen(false);
        }}
        footer={
          <Space>
            <Button disabled={importBusy} onClick={() => setImportModalOpen(false)}>
              关闭
            </Button>
            {importPreview && !importCommitResult && importPreview.valid_rows > 0 && (
              <Button type="primary" loading={importBusy} onClick={() => void handleCommitGoodsImport()}>
                确认导入 {importPreview.valid_rows} 件新货（默认未封存下架）
              </Button>
            )}
          </Space>
        }
      >
        <Space direction="vertical" style={{ width: "100%" }} size={12}>
          <Alert
            type="info"
            showIcon
            title="表头须包含「商品分类」「货号」「商品名称」「售价」，可选「图片」「视频」「简介」「批次号」；系统保留商品名称中间空格并自动过滤空相册，市场价按售价 1.2 倍生成。"
          />
          <Space wrap>
            <input
              type="file"
              accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              disabled={importBusy}
              onChange={(event) => void handlePreviewGoodsFile(event)}
            />
            {batchCode.trim() && <Tag color="blue">默认批次号：{batchCode.trim()}</Tag>}
          </Space>
          {importPreview && (
            <>
              <Space wrap>
                <Tag color="blue">模板：{importPreview.template_version}</Tag>
                <Tag>总行数：{importPreview.total_rows}</Tag>
                <Tag color="green">可执行：{importPreview.valid_rows}</Tag>
                <Tag color="red">异常：{importPreview.invalid_rows}</Tag>
              </Space>
              {importPreview.warnings.length > 0 && (
                <Alert
                  type="warning"
                  showIcon
                  title={`媒体资产提示（${importPreview.warnings.length} 条）`}
                  description={importPreview.warnings.slice(0, 5).join("；")}
                />
              )}
              <Table
                size="small"
                rowKey="row_number"
                pagination={{ pageSize: 8 }}
                dataSource={importPreview.rows}
                columns={[
                  { title: "行号", dataIndex: "row_number", width: 70 },
                  { title: "货号", dataIndex: "sn", width: 120 },
                  { title: "名称", dataIndex: "name", width: 180 },
                  { title: "分类", dataIndex: "category_name", width: 120 },
                  {
                    title: "售价/市场价",
                    key: "price",
                    width: 140,
                    render: (_, row) => (row.price ? `HKD ${row.price} / ${row.market_price ?? "-"}` : "-"),
                  },
                  {
                    title: "预检状态",
                    dataIndex: "preview_status",
                    width: 100,
                    render: (val: string) =>
                      val === "ready" ? <Tag color="green">可执行</Tag> : <Tag color="red">拒绝</Tag>,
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
              title={`导入批次已完成：成功 ${importCommitResult.succeeded_rows} 行，跳过 ${importCommitResult.skipped_rows} 行，失败 ${importCommitResult.failed_rows} 行`}
            />
          )}
        </Space>
      </Modal>
    </PageFrame>
  );
}

export default DirectBatchesPage;
