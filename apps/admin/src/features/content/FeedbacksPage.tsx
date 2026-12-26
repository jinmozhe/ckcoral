import type { AdminFeedbackRead } from "@ckcoral/api-client";
import { formatDateTime } from "@ckcoral/datetime";
import {
  DeleteOutlined,
  EyeInvisibleOutlined,
  EyeOutlined,
  MessageOutlined,
  ReloadOutlined,
  SearchOutlined,
} from "@ant-design/icons";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  App,
  Button,
  Image,
  Input,
  Modal,
  Select,
  Space,
  Tag,
  Typography,
} from "antd";
import type { Key } from "react";
import { useState } from "react";

import { PageFrame } from "@/components/PageFrame";
import { ResourceTable } from "@/components/ResourceTable";
import { StandardConfirmModal } from "@/components/StandardConfirmModal";
import { canAccess, useCurrentAdmin } from "@/features/auth";
import { errorMessage } from "@/lib/api/http";
import { memberEngagementApi } from "@/lib/api/member-engagement";

export function FeedbacksPage() {
  const { message } = App.useApp();
  const admin = useCurrentAdmin();
  const client = useQueryClient();

  const allowed = canAccess(admin, "feedbacks:read");
  const canUpdate = canAccess(admin, "feedbacks:update");
  const canDelete = canAccess(admin, "feedbacks:delete");

  const [page, setPage] = useState(1);
  const [isVisible, setIsVisible] = useState<"all" | "yes" | "no">("all");
  const [hasReply, setHasReply] = useState<"all" | "yes" | "no">("all");
  const [keywordDraft, setKeywordDraft] = useState("");
  const [keyword, setKeyword] = useState("");
  const [selectedKeys, setSelectedKeys] = useState<Key[]>([]);

  const [replyTarget, setReplyTarget] = useState<AdminFeedbackRead | null>(null);
  const [replyDraft, setReplyDraft] = useState("");
  const [replySubmitting, setReplySubmitting] = useState(false);

  const [deleteTarget, setDeleteTarget] = useState<AdminFeedbackRead | null>(null);
  const [batchDeleteOpen, setBatchDeleteOpen] = useState(false);
  const [actionLoading, setActionLoading] = useState(false);

  const listQuery = useQuery({
    queryKey: ["admin-feedbacks", page, isVisible, hasReply, keyword],
    queryFn: () =>
      memberEngagementApi.listFeedbacks({
        page,
        page_size: 20,
        is_visible: isVisible === "all" ? undefined : isVisible === "yes",
        has_reply: hasReply === "all" ? undefined : hasReply === "yes",
        keyword: keyword || undefined,
      }),
    enabled: allowed,
  });

  const rows = listQuery.data?.items ?? [];
  const selectedRows = rows.filter((item) => selectedKeys.includes(item.id));

  async function refreshList() {
    setSelectedKeys([]);
    await client.invalidateQueries({ queryKey: ["admin-feedbacks"] });
  }

  async function handleBatchVisibility(visible: boolean) {
    if (!selectedRows.length) return;
    setActionLoading(true);
    try {
      const res = await memberEngagementApi.batchFeedbackVisibility({
        targets: selectedRows.map((item) => ({ id: item.id, revision: item.revision })),
        is_visible: visible,
      });
      message.success(`已更新 ${res.completed_count} 条反馈为${visible ? "公开展示" : "已隐藏"}`);
      await refreshList();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      setActionLoading(false);
    }
  }

  async function handleSaveReply() {
    if (!replyTarget) return;
    setReplySubmitting(true);
    try {
      await memberEngagementApi.replyFeedback(replyTarget.id, {
        revision: replyTarget.revision,
        admin_reply: replyDraft.trim() || null,
      });
      message.success("官方回复已保存");
      setReplyTarget(null);
      await refreshList();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      setReplySubmitting(false);
    }
  }

  async function handleDeleteSingle() {
    if (!deleteTarget) return;
    setActionLoading(true);
    try {
      await memberEngagementApi.deleteFeedback(deleteTarget.id);
      message.success("客户反馈已永久删除");
      setDeleteTarget(null);
      await refreshList();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      setActionLoading(false);
    }
  }

  async function handleBatchDelete() {
    if (!selectedRows.length) return;
    setActionLoading(true);
    try {
      const res = await memberEngagementApi.batchDeleteFeedbacks({
        targets: selectedRows.map((item) => ({ id: item.id, revision: item.revision })),
      });
      message.success(`已永久删除 ${res.completed_count} 条反馈`);
      setBatchDeleteOpen(false);
      await refreshList();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      setActionLoading(false);
    }
  }

  if (!allowed) {
    return (
      <PageFrame title="客户反馈管理" description="审核已成交会员发表的交易后反馈、控制前台显隐并维护官方客服回复。">
        <Alert type="warning" showIcon message="当前管理员缺少 feedbacks:read 权限" />
      </PageFrame>
    );
  }

  return (
    <PageFrame
      title="客户反馈管理"
      description="审核已成交会员发表的交易后反馈、控制前台显隐并维护官方客服回复。"
    >
      <Space wrap style={{ marginBottom: 16 }}>
        <Input
          allowClear
          placeholder="搜索会员名、反馈正文或回复内容"
          style={{ width: 280 }}
          value={keywordDraft}
          onChange={(event) => setKeywordDraft(event.target.value)}
          onPressEnter={() => {
            setPage(1);
            setKeyword(keywordDraft.trim());
          }}
        />
        <Select<"all" | "yes" | "no">
          style={{ width: 140 }}
          value={isVisible}
          onChange={(value) => {
            setPage(1);
            setIsVisible(value);
          }}
          options={[
            { label: "全部显隐", value: "all" },
            { label: "公开展示", value: "yes" },
            { label: "已隐藏", value: "no" },
          ]}
        />
        <Select<"all" | "yes" | "no">
          style={{ width: 140 }}
          value={hasReply}
          onChange={(value) => {
            setPage(1);
            setHasReply(value);
          }}
          options={[
            { label: "全部回复状态", value: "all" },
            { label: "已回复", value: "yes" },
            { label: "未回复", value: "no" },
          ]}
        />
        <Button
          type="primary"
          icon={<SearchOutlined />}
          onClick={() => {
            setPage(1);
            setKeyword(keywordDraft.trim());
          }}
        >
          查询
        </Button>
        <Button icon={<ReloadOutlined />} onClick={() => void listQuery.refetch()}>
          刷新
        </Button>
        {canUpdate && (
          <>
            <Button
              icon={<EyeOutlined />}
              disabled={!selectedRows.length || actionLoading}
              onClick={() => void handleBatchVisibility(true)}
            >
              批量公开
            </Button>
            <Button
              icon={<EyeInvisibleOutlined />}
              disabled={!selectedRows.length || actionLoading}
              onClick={() => void handleBatchVisibility(false)}
            >
              批量隐藏
            </Button>
          </>
        )}
        {canDelete && (
          <Button
            danger
            icon={<DeleteOutlined />}
            disabled={!selectedRows.length || actionLoading}
            onClick={() => setBatchDeleteOpen(true)}
          >
            批量删除
          </Button>
        )}
      </Space>

      <ResourceTable<AdminFeedbackRead>
        title="客户反馈"
        rowKey="id"
        loading={listQuery.isLoading}
        fetching={listQuery.isFetching}
        error={listQuery.error instanceof Error ? listQuery.error : null}
        retry={() => listQuery.refetch()}
        rows={rows}
        selection={
          canUpdate || canDelete
            ? {
                keys: selectedKeys,
                onChange: (keys: Key[]) => setSelectedKeys(keys),
                disabled: actionLoading,
              }
            : undefined
        }
        page={page}
        total={listQuery.data?.total ?? 0}
        onPage={(nextPage: number) => setPage(nextPage)}
        columns={[
          {
            title: "会员",
            dataIndex: "author_name",
            width: 140,
            render: (_: unknown, record: AdminFeedbackRead) => (
              <Typography.Text strong>{record.author_name}</Typography.Text>
            ),
          },
          {
            title: "反馈内容与附图",
            dataIndex: "content",
            render: (_: unknown, record: AdminFeedbackRead) => (
              <Space direction="vertical" size={8} style={{ width: "100%" }}>
                <Typography.Paragraph style={{ marginBottom: 0, whiteSpace: "pre-wrap" }}>
                  {record.content}
                </Typography.Paragraph>
                {record.images.length > 0 && (
                  <Image.PreviewGroup>
                    <Space wrap size={6}>
                      {record.images.map((img) => (
                        <Image
                          key={img.asset_id}
                          src={img.thumb_url ?? img.url}
                          preview={{ src: img.url }}
                          width={56}
                          height={56}
                          style={{ objectFit: "cover", borderRadius: 4 }}
                        />
                      ))}
                    </Space>
                  </Image.PreviewGroup>
                )}
                {record.admin_reply && (
                  <Typography.Text type="secondary">
                    官方回复：{record.admin_reply}
                  </Typography.Text>
                )}
              </Space>
            ),
          },
          {
            title: "前台状态",
            dataIndex: "is_visible",
            width: 110,
            render: (_: unknown, record: AdminFeedbackRead) =>
              record.is_visible ? <Tag color="success">公开展示</Tag> : <Tag color="default">已隐藏</Tag>,
          },
          {
            title: "提交时间",
            dataIndex: "created_at",
            width: 180,
            render: (_: unknown, record: AdminFeedbackRead) => formatDateTime(record.created_at),
          },
          {
            title: "操作",
            key: "actions",
            width: 180,
            render: (_: unknown, record: AdminFeedbackRead) => (
              <Space>
                {canUpdate && (
                  <Button
                    type="link"
                    size="small"
                    icon={<MessageOutlined />}
                    onClick={() => {
                      setReplyTarget(record);
                      setReplyDraft(record.admin_reply ?? "");
                    }}
                  >
                    {record.admin_reply ? "修改回复" : "官方回复"}
                  </Button>
                )}
                {canDelete && (
                  <Button
                    type="link"
                    size="small"
                    danger
                    onClick={() => setDeleteTarget(record)}
                  >
                    删除
                  </Button>
                )}
              </Space>
            ),
          },
        ]}
      />

      <Modal
        open={Boolean(replyTarget)}
        title={`回复会员「${replyTarget?.author_name ?? ""}」的反馈`}
        confirmLoading={replySubmitting}
        onCancel={() => setReplyTarget(null)}
        onOk={() => void handleSaveReply()}
        okText="保存回复"
      >
        {replyTarget && (
          <Space direction="vertical" style={{ width: "100%" }} size={12}>
            <Typography.Paragraph type="secondary" style={{ marginBottom: 0 }}>
              原反馈：{replyTarget.content}
            </Typography.Paragraph>
            <Input.TextArea
              rows={4}
              maxLength={2000}
              showCount
              placeholder="输入官方客服回复；留空保存则清空已有回复"
              value={replyDraft}
              onChange={(event) => setReplyDraft(event.target.value)}
            />
          </Space>
        )}
      </Modal>

      <StandardConfirmModal
        open={Boolean(deleteTarget)}
        title="确认永久删除客户反馈"
        description={`将永久删除会员「${deleteTarget?.author_name ?? ""}」的反馈记录，操作不可撤销。`}
        loading={actionLoading}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => handleDeleteSingle()}
      />

      <StandardConfirmModal
        open={batchDeleteOpen}
        title="确认批量删除客户反馈"
        description={`将永久删除已选中的 ${selectedRows.length} 条反馈记录，操作不可撤销。`}
        loading={actionLoading}
        onCancel={() => setBatchDeleteOpen(false)}
        onConfirm={() => handleBatchDelete()}
      />
    </PageFrame>
  );
}

export default FeedbacksPage;
