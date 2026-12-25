import type { ContentBlockListItem } from "@ckcoral/api-client";
import {
  CodeOutlined,
  CopyOutlined,
  DeleteOutlined,
  EditOutlined,
  PictureOutlined,
  PlusOutlined,
  ReloadOutlined,
  SearchOutlined,
} from "@ant-design/icons";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, App, Button, Flex, Input, Select, Space, Tag, Tooltip, Typography } from "antd";
import type { Key } from "react";
import { useRef, useState } from "react";

import { PageFrame } from "@/components/PageFrame";
import { ResourceTable } from "@/components/ResourceTable";
import { StandardConfirmModal } from "@/components/StandardConfirmModal";
import { StatusToggleTag } from "@/components/StatusToggleTag";
import { canAccess, useCurrentAdmin } from "@/features/auth";
import { contentBlocksApi } from "@/lib/api/content-blocks";
import { errorMessage } from "@/lib/api/http";
import { ContentBlockEditorModal } from "./ContentBlockEditorModal";
import {
  BLOCK_DELIVERY_STATUS_META,
  BLOCK_DELIVERY_STATUS_OPTIONS,
  formatLocalDateTime,
} from "./constants";

function formatSchedule(row: ContentBlockListItem): string {
  if (!row.starts_at && !row.ends_at) return "长期有效";
  const start = row.starts_at ? formatLocalDateTime(row.starts_at) : "立即生效";
  const end = row.ends_at ? formatLocalDateTime(row.ends_at) : "长期有效";
  return `${start} 至 ${end}`;
}

export function ContentBlocksPage() {
  const { message } = App.useApp();
  const admin = useCurrentAdmin();
  const client = useQueryClient();

  const allowed = canAccess(admin, "blocks:read");
  const canCreate = canAccess(admin, "blocks:create");
  const canUpdate = canAccess(admin, "blocks:update");
  const canDelete = canAccess(admin, "blocks:delete");

  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState<ContentBlockListItem["delivery_status"] | undefined>(undefined);
  const [searchDraft, setSearchDraft] = useState("");
  const [search, setSearch] = useState("");
  const [selectedKeys, setSelectedKeys] = useState<Key[]>([]);
  const [selectedRows, setSelectedRows] = useState<ContentBlockListItem[]>([]);
  const [edit, setEdit] = useState<{ target: ContentBlockListItem | null }>();
  const [deleteTarget, setDeleteTarget] = useState<ContentBlockListItem | null>(null);
  const [batchDeleteOpen, setBatchDeleteOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);

  const query = useQuery({
    queryKey: ["content-blocks-list", page, statusFilter, search],
    queryFn: () =>
      contentBlocksApi.list({
        page,
        delivery_status: statusFilter,
        search: search || undefined,
      }),
    enabled: allowed,
  });

  const refresh = async () => {
    await client.invalidateQueries({ queryKey: ["content-blocks-list"] });
  };

  const clearSelection = () => {
    setSelectedKeys([]);
    setSelectedRows([]);
  };

  const copyText = async (text: string, successTip: string) => {
    try {
      await globalThis.navigator.clipboard.writeText(text);
      message.success(successTip);
    } catch {
      message.warning("浏览器不支持剪贴板写入，请手动复制");
    }
  };

  const handleToggleActive = async (row: ContentBlockListItem) => {
    if (!canUpdate || submittingRef.current) return;
    submittingRef.current = true;
    setSubmitting(true);
    try {
      await contentBlocksApi.statusBatch({
        targets: [{ id: row.id, revision: row.revision }],
        is_active: !row.is_active,
      });
      message.success(`已${row.is_active ? "停用" : "启用"}内容碎片「${row.name}」`);
      await refresh();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      submittingRef.current = false; setSubmitting(false);
    }
  };

  const handleBatchStatus = async (isActive: boolean) => {
    if (!selectedRows.length || submittingRef.current) return;
    submittingRef.current = true;
    setSubmitting(true);
    try {
      const result = await contentBlocksApi.statusBatch({
        targets: selectedRows.map((row) => ({ id: row.id, revision: row.revision })),
        is_active: isActive,
      });
      message.success(`已批量${isActive ? "启用" : "停用"} ${result.completed_count} 条内容碎片`);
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
      await contentBlocksApi.remove(deleteTarget.id);
      message.success(`已删除内容碎片「${deleteTarget.name}」`);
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
      const result = await contentBlocksApi.deleteBatch({
        targets: selectedRows.map((row) => ({ id: row.id, revision: row.revision })),
      });
      message.success(`已批量删除 ${result.completed_count} 条内容碎片`);
      setBatchDeleteOpen(false);
      clearSelection();
      await refresh();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      submittingRef.current = false; setSubmitting(false);
    }
  };

  const handleSearch = () => {
    setPage(1);
    clearSelection();
    setSearch(searchDraft.trim());
  };

  const handleReset = () => {
    setSearchDraft("");
    setSearch("");
    setStatusFilter(undefined);
    setPage(1);
    clearSelection();
  };

  const hasBatchPermission = canUpdate || canDelete;

  return (
    <PageFrame
      title="内容碎片"
      description="按页面与业务位置维护内容碎片及全站唯一调用编码（如小程序“我的”页面“我的服务”最下方固定调用 mine_bottom），支持纯文字、纯图片、图文混排及超链接，数据库默认为空，按需创建。"
      action={
        canCreate ? (
          <Button
            type="primary"
            icon={<PlusOutlined />}
            onClick={() => setEdit({ target: null })}
          >
            新建内容碎片
          </Button>
        ) : null
      }
    >
      {!allowed ? (
        <Alert showIcon type="warning" title="当前账号缺少 blocks:read 权限，无法查看内容碎片列表。" />
      ) : (
        <>
          <Flex justify="space-between" align="center" wrap="wrap" gap={12} style={{ marginBottom: 16 }}>
            <Space wrap>
              <Input
                allowClear
                prefix={<SearchOutlined />}
                placeholder="搜索编码、名称、说明或备注"
                style={{ width: 260 }}
                value={searchDraft}
                onChange={(event) => setSearchDraft(event.target.value)}
                onPressEnter={handleSearch}
              />
              <Select
                allowClear
                placeholder="运行状态"
                style={{ width: 140 }}
                value={statusFilter}
                options={BLOCK_DELIVERY_STATUS_OPTIONS}
                onChange={(value) => {
                  setStatusFilter(value);
                  setPage(1);
                  clearSelection();
                }}
              />
              <Button type="primary" icon={<SearchOutlined />} onClick={handleSearch}>
                查询
              </Button>
              <Button icon={<ReloadOutlined />} onClick={handleReset}>
                重置
              </Button>
            </Space>

            {hasBatchPermission && selectedRows.length > 0 && (
              <Space wrap>
                <Typography.Text type="secondary">已选 {selectedRows.length} 项</Typography.Text>
                {canUpdate && (
                  <>
                    <Button size="small" loading={submitting} onClick={() => void handleBatchStatus(true)}>
                      批量启用
                    </Button>
                    <Button size="small" loading={submitting} onClick={() => void handleBatchStatus(false)}>
                      批量停用
                    </Button>
                  </>
                )}
                {canDelete && (
                  <Button
                    size="small"
                    danger
                    loading={submitting}
                    onClick={() => setBatchDeleteOpen(true)}
                  >
                    批量删除
                  </Button>
                )}
                <Button size="small" onClick={clearSelection}>
                  清空选择
                </Button>
              </Space>
            )}
          </Flex>

          <ResourceTable<ContentBlockListItem>
            title="内容碎片列表"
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
              hasBatchPermission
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
            title: "全站唯一编码",
            dataIndex: "code",
            render: (_, row) => (
              <Space size={4}>
                <Tag color="blue" style={{ marginInlineEnd: 0, fontFamily: "monospace" }}>
                  {row.code}
                </Tag>
                <Tooltip title="复制编码">
                  <Button
                    type="text"
                    size="small"
                    icon={<CopyOutlined />}
                    onClick={() => void copyText(row.code, `已复制编码 ${row.code}`)}
                  />
                </Tooltip>
                <Tooltip title={`复制小程序调用代码：<ContentBlock code="${row.code}" />`}>
                  <Button
                    type="text"
                    size="small"
                    icon={<CodeOutlined />}
                    onClick={() =>
                      void copyText(
                        `<ContentBlock code="${row.code}" />`,
                        `已复制调用代码 <ContentBlock code="${row.code}" />`,
                      )
                    }
                  />
                </Tooltip>
              </Space>
            ),
          },
          {
            title: "碎片名称",
            dataIndex: "name",
            render: (_, row) => (
              <Space orientation="vertical" size={0}>
                <Typography.Text strong>{row.name}</Typography.Text>
                {row.description ? (
                  <Tooltip title={row.description}>
                    <Typography.Text
                      type="secondary"
                      style={{ fontSize: 12, maxWidth: 220, display: "inline-block" }}
                      ellipsis
                    >
                      {row.description}
                    </Typography.Text>
                  </Tooltip>
                ) : null}
              </Space>
            ),
          },
          {
            title: "内容摘要",
            dataIndex: "plain_text_preview",
            render: (_, row) => (
              <Space size={6}>
                {row.image_count > 0 ? (
                  <Tag icon={<PictureOutlined />} color="cyan" style={{ marginInlineEnd: 0 }}>
                    {row.image_count} 图
                  </Tag>
                ) : null}
                {row.plain_text_preview ? (
                  <Tooltip title={row.plain_text_preview}>
                    <Typography.Text style={{ maxWidth: 260, display: "inline-block" }} ellipsis>
                      {row.plain_text_preview}
                    </Typography.Text>
                  </Tooltip>
                ) : (
                  <Typography.Text type="secondary">纯图片内容</Typography.Text>
                )}
              </Space>
            ),
          },
          {
            title: "运行状态",
            dataIndex: "delivery_status",
            render: (_, row) => {
              const meta = BLOCK_DELIVERY_STATUS_META[row.delivery_status];
              return <Tag color={meta.color}>{meta.label}</Tag>;
            },
          },
          {
            title: "启停开关",
            dataIndex: "is_active",
            render: (_, row) => (
              <StatusToggleTag
                active={row.is_active}
                ariaLabel={`切换内容碎片 ${row.name} 状态`}
                interactive={canUpdate && !submitting}
                loading={submitting}
                readOnlyReason="缺少 blocks:update 编辑权限"
                onToggle={() => void handleToggleActive(row)}
              />
            ),
          },
          {
            title: "生效排期",
            dataIndex: "starts_at",
            render: (_, row) => (
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                {formatSchedule(row)}
              </Typography.Text>
            ),
          },
          {
            title: "更新时间",
            dataIndex: "updated_at",
            render: (_, row) => (
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                {formatLocalDateTime(row.updated_at)}
              </Typography.Text>
            ),
          },
          {
            title: "操作",
            key: "actions",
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
        </>
      )}

      {edit && (
        <ContentBlockEditorModal
          target={edit.target}
          done={refresh}
          close={() => setEdit(undefined)}
        />
      )}

      <StandardConfirmModal
        open={Boolean(deleteTarget)}
        title="确认删除内容碎片"
        description={
          deleteTarget
            ? `确定永久删除内容碎片「${deleteTarget.name}」（编码：${deleteTarget.code}）吗？删除后无法恢复，小程序中调用该编码的位置将自动隐藏，原图片文件仍保留在资产库中。`
            : ""
        }
        loading={submitting}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleDeleteSingle}
      />

      <StandardConfirmModal
        open={batchDeleteOpen}
        title="确认批量删除内容碎片"
        description={`确定永久删除已选中的 ${selectedRows.length} 条内容碎片吗？删除后无法恢复，小程序中调用对应编码的位置将自动隐藏，原图片文件仍保留在资产库中。`}
        loading={submitting}
        onCancel={() => setBatchDeleteOpen(false)}
        onConfirm={handleDeleteBatch}
      />
    </PageFrame>
  );
}

export default ContentBlocksPage;
