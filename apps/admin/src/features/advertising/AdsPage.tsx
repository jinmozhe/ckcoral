import type { AdRead } from "@ckcoral/api-client";
import {
  DeleteOutlined,
  EditOutlined,
  ExclamationCircleOutlined,
  PlusOutlined,
  ReloadOutlined,
  SearchOutlined,
} from "@ant-design/icons";
import { history } from "@umijs/max";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, App, Button, Flex, Image, Input, Select, Space, Tag, Tooltip, Typography } from "antd";
import type { Key } from "react";
import { useEffect, useMemo, useRef, useState } from "react";

import { PageFrame } from "@/components/PageFrame";
import { ResourceTable } from "@/components/ResourceTable";
import { StandardConfirmModal } from "@/components/StandardConfirmModal";
import { canAccess, useCurrentAdmin } from "@/features/auth";
import { advertisingApi } from "@/lib/api/advertising";
import { errorMessage } from "@/lib/api/http";
import { AdEditorModal } from "./AdEditorModal";
import {
  AD_AUDIENCE_LABELS,
  AD_DELIVERY_STATUS_META,
  AD_DELIVERY_STATUS_OPTIONS,
  AD_LINK_TYPE_LABELS,
  AD_LINK_TYPE_OPTIONS,
  formatLocalDateTime,
} from "./constants";

function formatTargetSummary(row: AdRead): string {
  if (row.link_type === "none") return "无跳转";
  if (row.link_type === "product") return row.target_product_name ?? row.target_product_id ?? "未绑定";
  if (row.link_type === "category") return row.target_category_name ?? row.target_category_id ?? "未绑定";
  return row.link_value ?? "";
}

function formatSchedule(row: AdRead): string {
  if (!row.starts_at && !row.ends_at) return "长期有效";
  const start = row.starts_at ? formatLocalDateTime(row.starts_at) : "立即生效";
  const end = row.ends_at ? formatLocalDateTime(row.ends_at) : "长期有效";
  return `${start} 至 ${end}`;
}

export function AdsPage() {
  const { message } = App.useApp();
  const admin = useCurrentAdmin();
  const client = useQueryClient();

  const allowed = canAccess(admin, "ads:read");
  const canCreate = canAccess(admin, "ads:create");
  const canUpdate = canAccess(admin, "ads:update");
  const canDelete = canAccess(admin, "ads:delete");

  const initialCategoryId = useMemo(() => {
    const params = new URLSearchParams(history.location.search);
    return params.get("category_id") || undefined;
  }, []);

  const [page, setPage] = useState(1);
  const [categoryFilter, setCategoryFilter] = useState<string | undefined>(initialCategoryId);
  const [statusFilter, setStatusFilter] = useState<AdRead["delivery_status"] | undefined>(undefined);
  const [linkTypeFilter, setLinkTypeFilter] = useState<AdRead["link_type"] | undefined>(undefined);
  const [searchDraft, setSearchDraft] = useState("");
  const [search, setSearch] = useState("");
  const [selectedKeys, setSelectedKeys] = useState<Key[]>([]);
  const [selectedRows, setSelectedRows] = useState<AdRead[]>([]);
  const [edit, setEdit] = useState<{ target: AdRead | null }>();
  const [deleteTarget, setDeleteTarget] = useState<AdRead | null>(null);
  const [batchDeleteOpen, setBatchDeleteOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);

  useEffect(() => {
    setCategoryFilter(initialCategoryId);
    setPage(1);
  }, [initialCategoryId]);

  const categoriesQuery = useQuery({
    queryKey: ["ad-categories-all"],
    queryFn: () => advertisingApi.allCategories(),
    enabled: allowed,
  });

  const query = useQuery({
    queryKey: ["ads-list", page, categoryFilter, statusFilter, linkTypeFilter, search],
    queryFn: () =>
      advertisingApi.ads({
        page,
        category_id: categoryFilter,
        delivery_status: statusFilter,
        link_type: linkTypeFilter,
        search: search || undefined,
      }),
    enabled: allowed,
  });

  const refresh = async () => {
    await Promise.all([
      client.invalidateQueries({ queryKey: ["ads-list"] }),
      client.invalidateQueries({ queryKey: ["ad-categories"] }),
      client.invalidateQueries({ queryKey: ["ad-categories-all"] }),
    ]);
  };

  const clearSelection = () => {
    setSelectedKeys([]);
    setSelectedRows([]);
  };

  const handleBatchStatus = async (isActive: boolean) => {
    if (!selectedRows.length || submittingRef.current) return;
    submittingRef.current = true;
    setSubmitting(true);
    try {
      const result = await advertisingApi.adsStatusBatch({
        targets: selectedRows.map((row) => ({ id: row.id, revision: row.revision })),
        is_active: isActive,
      });
      message.success(`已批量${isActive ? "启用" : "停用"} ${result.completed_count} 条广告`);
      clearSelection();
      await refresh();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      submittingRef.current = false; setSubmitting(false);
    }
  };

  const handleDeleteSingle = async () => {
    if (!deleteTarget || submittingRef.current) return;
    submittingRef.current = true;
    setSubmitting(true);
    try {
      await advertisingApi.deleteAd(deleteTarget.id);
      message.success(`已删除广告「${deleteTarget.title}」`);
      setDeleteTarget(null);
      clearSelection();
      await refresh();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      submittingRef.current = false; setSubmitting(false);
    }
  };

  const handleDeleteBatch = async () => {
    if (!selectedRows.length || submittingRef.current) return;
    submittingRef.current = true;
    setSubmitting(true);
    try {
      const result = await advertisingApi.adsDeleteBatch({
        targets: selectedRows.map((row) => ({ id: row.id, revision: row.revision })),
      });
      message.success(`已批量删除 ${result.completed_count} 条广告`);
      setBatchDeleteOpen(false);
      clearSelection();
      await refresh();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      submittingRef.current = false; setSubmitting(false);
    }
  };

  const categories = categoriesQuery.data ?? [];
  const hasBatchPermission = canUpdate || canDelete;

  return (
    <PageFrame
      title="广告管理"
      description="统一维护各广告分类下的轮播与推广素材、结构化跳转目标（无跳转、商品、商品分类、小程序路径）与定时投放排期。"
    >
      {!allowed ? (
        <Alert type="warning" title="无权查看广告列表" />
      ) : (
        <Flex vertical gap={16}>
          {!categoriesQuery.isLoading && categories.length === 0 && (
            <Alert
              type="info"
              showIcon
              title="当前还没有广告分类"
              description="广告分类默认不预置。请先在“广告分类”新建分类（如编码 home 对应小程序首页、mine 对应我的页面），再来添加广告。"
              action={
                <Button size="small" type="primary" onClick={() => history.push("/content/ad-categories")}>
                  去创建广告分类
                </Button>
              }
            />
          )}

          <Flex gap={8} wrap="wrap" align="center">
            <Select
              allowClear
              placeholder="按广告分类筛选"
              value={categoryFilter}
              style={{ width: 210 }}
              loading={categoriesQuery.isLoading}
              onChange={(value) => {
                setCategoryFilter(value);
                setPage(1);
                clearSelection();
              }}
              options={categories.map((cat) => ({
                value: cat.id,
                label: `${cat.name}（${cat.code}）`,
              }))}
            />
            <Select
              allowClear
              placeholder="按运行状态筛选"
              value={statusFilter}
              style={{ width: 150 }}
              onChange={(value) => {
                setStatusFilter(value);
                setPage(1);
                clearSelection();
              }}
              options={AD_DELIVERY_STATUS_OPTIONS}
            />
            <Select
              allowClear
              placeholder="按跳转类型筛选"
              value={linkTypeFilter}
              style={{ width: 150 }}
              onChange={(value) => {
                setLinkTypeFilter(value);
                setPage(1);
                clearSelection();
              }}
              options={AD_LINK_TYPE_OPTIONS}
            />
            <Input
              allowClear
              prefix={<SearchOutlined />}
              placeholder="搜索标题、副标题或备注"
              value={searchDraft}
              onChange={(e) => setSearchDraft(e.target.value)}
              onPressEnter={() => {
                setPage(1);
                setSearch(searchDraft.trim());
                clearSelection();
              }}
              style={{ width: 220 }}
            />
            <Button
              type="primary"
              onClick={() => {
                setPage(1);
                setSearch(searchDraft.trim());
                clearSelection();
              }}
            >
              筛选
            </Button>
            <Button
              icon={<ReloadOutlined />}
              onClick={() => {
                setCategoryFilter(undefined);
                setStatusFilter(undefined);
                setLinkTypeFilter(undefined);
                setSearchDraft("");
                setSearch("");
                setPage(1);
                clearSelection();
                if (history.location.search) {
                  history.replace("/marketing/ads");
                }
              }}
            >
              重置
            </Button>
          </Flex>

          <ResourceTable
            title="广告列表"
            rows={query.data?.items ?? []}
            loading={query.isLoading}
            fetching={query.isFetching}
            error={query.error}
            retry={query.refetch}
            page={page}
            total={query.data?.total}
            onPage={(nextPage) => {
              setPage(nextPage);
              clearSelection();
            }}
            selection={
              hasBatchPermission
                ? {
                    keys: selectedKeys,
                    onChange: (keys, rows) => {
                      setSelectedKeys(keys);
                      setSelectedRows(rows);
                    },
                    disabled: submitting,
                  }
                : undefined
            }
            toolbar={[
              selectedRows.length > 0 && (
                <Space key="batch">
                  {canUpdate && (
                    <>
                      <Button loading={submitting} onClick={() => void handleBatchStatus(true)}>
                        批量启用
                      </Button>
                      <Button loading={submitting} onClick={() => void handleBatchStatus(false)}>
                        批量停用
                      </Button>
                    </>
                  )}
                  {canDelete && (
                    <Button danger loading={submitting} onClick={() => setBatchDeleteOpen(true)}>
                      批量删除
                    </Button>
                  )}
                </Space>
              ),
              canCreate && (
                <Button
                  key="new"
                  type="primary"
                  icon={<PlusOutlined />}
                  onClick={() => setEdit({ target: null })}
                >
                  新建广告
                </Button>
              ),
            ]}
            columns={[
              {
                title: "广告图片",
                dataIndex: "image_url",
                width: 108,
                render: (_, row) => (
                  <Image
                    src={row.image_thumb_url ?? row.image_url}
                    preview={{ src: row.image_url }}
                    alt={row.title}
                    width={84}
                    height={40}
                    style={{ objectFit: "cover", borderRadius: 6, display: "block" }}
                  />
                ),
              },
              {
                title: "广告标题",
                dataIndex: "title",
                render: (_, row) => (
                  <Flex vertical gap={2}>
                    <Typography.Text strong>{row.title}</Typography.Text>
                    {row.subtitle && (
                      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                        {row.subtitle}
                      </Typography.Text>
                    )}
                  </Flex>
                ),
              },
              {
                title: "所属分类",
                dataIndex: "category_name",
                render: (_, row) => (
                  <Space size={4}>
                    <span>{row.category_name}</span>
                    <Tag color={row.category_is_active ? "blue" : "default"} style={{ marginInlineEnd: 0 }}>
                      {row.category_code}
                    </Tag>
                  </Space>
                ),
              },
              {
                title: "跳转设置",
                dataIndex: "link_type",
                render: (_, row) => (
                  <Space size={6}>
                    <Tag style={{ marginInlineEnd: 0 }}>{AD_LINK_TYPE_LABELS[row.link_type]}</Tag>
                    {row.link_type !== "none" && (
                      <Typography.Text
                        style={{ maxWidth: 200 }}
                        ellipsis={{ tooltip: formatTargetSummary(row) }}
                      >
                        {formatTargetSummary(row)}
                      </Typography.Text>
                    )}
                  </Space>
                ),
              },
              {
                title: "受众人群",
                dataIndex: "audience_type",
                render: (_, row) => AD_AUDIENCE_LABELS[row.audience_type],
              },
              {
                title: "投放排期",
                dataIndex: "starts_at",
                render: (_, row) => formatSchedule(row),
              },
              {
                title: "排序权重",
                dataIndex: "sort_order",
                render: (_, row) => row.sort_order ?? "自动",
              },
              {
                title: "运行状态",
                dataIndex: "delivery_status",
                render: (_, row) => {
                  const meta = AD_DELIVERY_STATUS_META[row.delivery_status];
                  if (row.delivery_status === "target_invalid" && row.invalid_reason) {
                    return (
                      <Tooltip title={row.invalid_reason}>
                        <Tag color={meta.color} icon={<ExclamationCircleOutlined />}>
                          {meta.label}
                        </Tag>
                      </Tooltip>
                    );
                  }
                  return <Tag color={meta.color}>{meta.label}</Tag>;
                },
              },
              {
                title: "操作",
                valueType: "option",
                width: "1%",
                render: (_, row) => (
                  <Space size={4}>
                    {canUpdate && (
                      <Button
                        type="link"
                        size="small"
                        icon={<EditOutlined />}
                        onClick={() => setEdit({ target: row })}
                      >
                        编辑
                      </Button>
                    )}
                    {canDelete && (
                      <Button
                        type="link"
                        size="small"
                        danger
                        icon={<DeleteOutlined />}
                        onClick={() => setDeleteTarget(row)}
                      >
                        删除
                      </Button>
                    )}
                  </Space>
                ),
              },
            ]}
          />
        </Flex>
      )}

      {edit && (
        <AdEditorModal
          target={edit.target}
          categories={categories}
          defaultCategoryId={categoryFilter}
          done={refresh}
          close={() => setEdit(undefined)}
        />
      )}

      <StandardConfirmModal
        open={Boolean(deleteTarget)}
        title="确认删除广告"
        description={
          deleteTarget
            ? `确定永久删除广告「${deleteTarget.title}」吗？删除后小程序将立即停止展示该广告；原图片素材仍保留在资产库。此操作不可恢复。`
            : ""
        }
        loading={submitting}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleDeleteSingle}
      />

      <StandardConfirmModal
        open={batchDeleteOpen}
        title="确认批量删除广告"
        description={`确定永久删除已选中的 ${selectedRows.length} 条广告吗？删除后小程序将立即停止展示这些广告；原图片素材仍保留在资产库。此操作不可恢复。`}
        loading={submitting}
        onCancel={() => setBatchDeleteOpen(false)}
        onConfirm={handleDeleteBatch}
      />
    </PageFrame>
  );
}

export default AdsPage;
