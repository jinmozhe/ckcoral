import type { ContentPageListItem } from "@ckcoral/api-client";
import {
  CopyOutlined,
  DeleteOutlined,
  EditOutlined,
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
import { contentPagesApi } from "@/lib/api/content-pages";
import { errorMessage } from "@/lib/api/http";
import {
  ContentPageEditorModal,
  PAGE_CATEGORY_LABELS,
  PAGE_CATEGORY_OPTIONS,
} from "./ContentPageEditorModal";

const PROTECTED_SLUGS = new Set(["term"]);

function formatTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("zh-CN", { hour12: false });
}

export function ContentPagesPage() {
  const { message } = App.useApp();
  const admin = useCurrentAdmin();
  const client = useQueryClient();

  const allowed = canAccess(admin, "pages:read");
  const canCreate = canAccess(admin, "pages:create");
  const canUpdate = canAccess(admin, "pages:update");
  const canDelete = canAccess(admin, "pages:delete");

  const [page, setPage] = useState(1);
  const [categoryFilter, setCategoryFilter] = useState<ContentPageListItem["category_code"] | undefined>(undefined);
  const [activeFilter, setActiveFilter] = useState<boolean | undefined>(undefined);
  const [searchDraft, setSearchDraft] = useState("");
  const [search, setSearch] = useState("");
  const [selectedKeys, setSelectedKeys] = useState<Key[]>([]);
  const [selectedRows, setSelectedRows] = useState<ContentPageListItem[]>([]);
  const [edit, setEdit] = useState<{ target: ContentPageListItem | null }>();
  const [deleteTarget, setDeleteTarget] = useState<ContentPageListItem | null>(null);
  const [batchDeleteOpen, setBatchDeleteOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);

  const query = useQuery({
    queryKey: ["content-pages-list", page, categoryFilter, activeFilter, search],
    queryFn: () =>
      contentPagesApi.list({
        page,
        category_code: categoryFilter,
        is_active: activeFilter,
        search: search || undefined,
      }),
    enabled: allowed,
  });

  const refresh = async () => {
    await client.invalidateQueries({ queryKey: ["content-pages-list"] });
  };

  const clearSelection = () => {
    setSelectedKeys([]);
    setSelectedRows([]);
  };

  const copySlug = async (slug: string) => {
    try {
      await globalThis.navigator.clipboard.writeText(`/pages/${slug}`);
      message.success(`已复制单页路径 /pages/${slug}`);
    } catch {
      message.warning("浏览器不支持剪贴板写入，请手动复制");
    }
  };

  const handleToggleActive = async (row: ContentPageListItem) => {
    if (!canUpdate || submittingRef.current) return;
    submittingRef.current = true;
    setSubmitting(true);
    try {
      await contentPagesApi.statusBatch({
        targets: [{ id: row.id, revision: row.revision }],
        is_active: !row.is_active,
      });
      message.success(`已${row.is_active ? "停用" : "启用"}独立单页「${row.title}」`);
      await refresh();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  };

  const handleBatchStatus = async (isActive: boolean) => {
    if (!selectedRows.length || submittingRef.current) return;
    submittingRef.current = true;
    setSubmitting(true);
    try {
      const result = await contentPagesApi.statusBatch({
        targets: selectedRows.map((row) => ({ id: row.id, revision: row.revision })),
        is_active: isActive,
      });
      message.success(`已批量${isActive ? "启用" : "停用"} ${result.completed_count} 条独立单页`);
      clearSelection();
      await refresh();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  };

  const handleDeleteSingle = async () => {
    if (!deleteTarget || submittingRef.current) return;
    submittingRef.current = true;
    setSubmitting(true);
    try {
      await contentPagesApi.remove(deleteTarget.id);
      message.success(`已删除独立单页「${deleteTarget.title}」`);
      setDeleteTarget(null);
      clearSelection();
      await refresh();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  };

  const handleDeleteBatch = async () => {
    if (!selectedRows.length || submittingRef.current) return;
    submittingRef.current = true;
    setSubmitting(true);
    try {
      const result = await contentPagesApi.deleteBatch({
        targets: selectedRows.map((row) => ({ id: row.id, revision: row.revision })),
      });
      message.success(`已批量删除 ${result.completed_count} 条独立单页`);
      setBatchDeleteOpen(false);
      clearSelection();
      await refresh();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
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
    setCategoryFilter(undefined);
    setActiveFilter(undefined);
    setPage(1);
    clearSelection();
  };

  const hasBatchPermission = canUpdate || canDelete;
  const hasProtectedSelected = selectedRows.some((row) => PROTECTED_SLUGS.has(row.slug));

  return (
    <PageFrame
      title="独立单页"
      description="维护注册服务协议（固定别名 term）、会员权益与说明单页；修改协议正文将自动递增版本号并在注册时留痕。"
      action={
        canCreate ? (
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setEdit({ target: null })}>
            新建独立单页
          </Button>
        ) : null
      }
    >
      {!allowed ? (
        <Alert showIcon type="warning" title="当前账号缺少 pages:read 权限，无法查看独立单页列表。" />
      ) : (
        <>
          <Flex justify="space-between" align="center" wrap="wrap" gap={12} style={{ marginBottom: 16 }}>
            <Space wrap>
              <Input
                allowClear
                prefix={<SearchOutlined />}
                placeholder="搜索路径别名、标题或备注"
                style={{ width: 240 }}
                value={searchDraft}
                onChange={(event) => setSearchDraft(event.target.value)}
                onPressEnter={handleSearch}
              />
              <Select
                allowClear
                placeholder="单页分类"
                style={{ width: 130 }}
                value={categoryFilter}
                options={PAGE_CATEGORY_OPTIONS}
                onChange={(value) => {
                  setCategoryFilter(value);
                  setPage(1);
                  clearSelection();
                }}
              />
              <Select
                allowClear
                placeholder="启用状态"
                style={{ width: 120 }}
                value={activeFilter}
                options={[
                  { label: "已启用", value: true },
                  { label: "已停用", value: false },
                ]}
                onChange={(value) => {
                  setActiveFilter(value);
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
                  <Tooltip title={hasProtectedSelected ? "选中项包含核心协议 term，请取消勾选后再批量删除" : undefined}>
                    <Button
                      size="small"
                      danger
                      disabled={hasProtectedSelected}
                      loading={submitting}
                      onClick={() => setBatchDeleteOpen(true)}
                    >
                      批量删除
                    </Button>
                  </Tooltip>
                )}
                <Button size="small" onClick={clearSelection}>
                  清空选择
                </Button>
              </Space>
            )}
          </Flex>

          <ResourceTable<ContentPageListItem>
            title="独立单页列表"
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
                title: "路径别名",
                dataIndex: "slug",
                render: (_, row) => (
                  <Space size={4}>
                    <Tag color={PROTECTED_SLUGS.has(row.slug) ? "purple" : "blue"} style={{ fontFamily: "monospace" }}>
                      {row.slug}
                    </Tag>
                    <Tooltip title={`复制公开路径 /pages/${row.slug}`}>
                      <Button
                        type="text"
                        size="small"
                        icon={<CopyOutlined />}
                        onClick={() => void copySlug(row.slug)}
                      />
                    </Tooltip>
                  </Space>
                ),
              },
              {
                title: "分类",
                dataIndex: "category_code",
                render: (_, row) => <Tag>{PAGE_CATEGORY_LABELS[row.category_code]}</Tag>,
              },
              {
                title: "标题",
                dataIndex: "title",
                render: (_, row) => (
                  <Tooltip title={row.title}>
                    <Typography.Text ellipsis style={{ maxWidth: 220 }}>
                      {row.title}
                    </Typography.Text>
                  </Tooltip>
                ),
              },
              {
                title: "版本",
                dataIndex: "version",
                render: (_, row) => <Tag color="geekblue">v{row.version}</Tag>,
              },
              {
                title: "内容摘要",
                dataIndex: "plain_text_preview",
                render: (_, row) =>
                  row.plain_text_preview ? (
                    <Tooltip title={row.plain_text_preview}>
                      <Typography.Text type="secondary" ellipsis style={{ maxWidth: 240 }}>
                        {row.plain_text_preview}
                      </Typography.Text>
                    </Tooltip>
                  ) : (
                    <Typography.Text type="secondary">暂无正文</Typography.Text>
                  ),
              },
              {
                title: "排序权重",
                dataIndex: "sort_order",
                render: (_, row) => (row.sort_order ?? "自动"),
              },
              {
                title: "启用状态",
                dataIndex: "is_active",
                render: (_, row) => (
                  <StatusToggleTag
                    active={row.is_active}
                    ariaLabel={`切换独立单页 ${row.title} 状态`}
                    interactive={canUpdate && !submitting}
                    loading={submitting}
                    readOnlyReason="缺少 pages:update 编辑权限"
                    onToggle={() => void handleToggleActive(row)}
                  />
                ),
              },
              {
                title: "更新时间",
                dataIndex: "updated_at",
                render: (_, row) => (
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    {formatTime(row.updated_at)}
                  </Typography.Text>
                ),
              },
              {
                title: "操作",
                key: "actions",
                width: "1%",
                render: (_, row) => {
                  const isProtected = PROTECTED_SLUGS.has(row.slug);
                  return (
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
                        <Tooltip title={isProtected ? "核心注册协议不可删除，请直接编辑更新" : undefined}>
                          <Button
                            type="link"
                            size="small"
                            danger
                            disabled={isProtected}
                            icon={<DeleteOutlined />}
                            onClick={() => setDeleteTarget(row)}
                          >
                            删除
                          </Button>
                        </Tooltip>
                      )}
                    </Space>
                  );
                },
              },
            ]}
          />
        </>
      )}

      {edit && <ContentPageEditorModal target={edit.target} done={refresh} close={() => setEdit(undefined)} />}

      <StandardConfirmModal
        open={Boolean(deleteTarget)}
        title="确认删除独立单页"
        description={
          deleteTarget
            ? `确定永久删除独立单页「${deleteTarget.title}」（别名：${deleteTarget.slug}）吗？删除后无法恢复。`
            : ""
        }
        loading={submitting}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleDeleteSingle}
      />

      <StandardConfirmModal
        open={batchDeleteOpen}
        title="确认批量删除独立单页"
        description={`确定永久删除已选中的 ${selectedRows.length} 条独立单页吗？删除后无法恢复。`}
        loading={submitting}
        onCancel={() => setBatchDeleteOpen(false)}
        onConfirm={handleDeleteBatch}
      />
    </PageFrame>
  );
}

export default ContentPagesPage;
