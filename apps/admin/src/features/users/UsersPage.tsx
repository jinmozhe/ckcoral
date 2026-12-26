import type { AdminUserRead } from "@ckcoral/api-client";
import {
  CheckCircleOutlined,
  DeleteOutlined,
  EditOutlined,
  KeyOutlined,
  LaptopOutlined,
  PlusOutlined,
  PoweroffOutlined,
  StopOutlined,
  UndoOutlined,
} from "@ant-design/icons";
import { ProTable } from "@ant-design/pro-components";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Checkbox, Drawer, Flex, Form, Input, Modal, Pagination, Segmented, Select, Space, Tag, Typography, App } from "antd";
import { useState } from "react";

import { PageFrame, QueryState, formatTime } from "@/components/PageFrame";
import { StandardConfirmModal } from "@/components/StandardConfirmModal";
import { StatusToggleTag } from "@/components/StatusToggleTag";
import { canAccess, useCurrentAdmin } from "@/features/auth";
import { adminApi } from "@/lib/api/admin";
import { errorMessage } from "@/lib/api/http";
import { formatPhoneDisplay, normalizeInputPhone } from "@/lib/phone";
import { useLockedMutation } from "@/lib/useLockedMutation";
import { UserDetailDrawer } from "./UserDetailDrawer";
import { UserPointsDrawer } from "./UserPointsDrawer";

type UserLifecycle = "all" | "active" | "inactive" | "deleted";
type UserSortField =
  | "username"
  | "phone_e164"
  | "member_level"
  | "available_points"
  | "is_active"
  | "created_at"
  | "deleted_at"
  | "deleted_by_type"
  | "deletion_reason";
type UserSortOrder = "asc" | "desc";

const USER_SORT_FIELDS = new Set<UserSortField>([
  "username",
  "phone_e164",
  "member_level",
  "available_points",
  "is_active",
  "created_at",
  "deleted_at",
  "deleted_by_type",
  "deletion_reason",
]);

const DELETED_ONLY_SORT_FIELDS = new Set<UserSortField>([
  "deleted_at",
  "deleted_by_type",
  "deletion_reason",
]);

function isUserSortField(value: unknown): value is UserSortField {
  return typeof value === "string" && USER_SORT_FIELDS.has(value as UserSortField);
}

interface CreateUserFormValues {
  phone_number: string;
  username: string;
  initial_password: string;
  confirm_password: string;
  display_name?: string;
  is_active: boolean;
}

interface EditUserFormValues {
  phone_number: string;
  username: string;
  display_name?: string;
}

const USERNAME_PATTERN = /^[a-zA-Z0-9._-]{3,30}$/;

function validatePhoneNumber(rawValue?: string): Promise<void> {
  const value = (rawValue ?? "").trim();
  if (!value) return Promise.reject(new Error("请输入手机号"));
  if (!normalizeInputPhone(value)) {
    return Promise.reject(new Error("请输入有效的 8 位香港手机号"));
  }
  return Promise.resolve();
}

function deletionReasonLabel(reason: string | null): string {
  if (reason === "admin_deleted") return "管理员删除";
  if (reason === "self_deleted") return "用户注销";
  return reason || "-";
}

function deletionActorLabel(actorType: string | null): string {
  if (actorType === "admin") return "管理员";
  if (actorType === "user") return "用户本人";
  if (actorType === "system") return "系统";
  return actorType || "-";
}

export function UsersPage() {
  const [detailId, setDetailId] = useState<string>();
  const [pointsUser, setPointsUser] = useState<AdminUserRead | null>(null);
  const { message } = App.useApp();
  const current = useCurrentAdmin();
  const queryClient = useQueryClient();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [searchDraft, setSearchDraft] = useState("");
  const [lifecycle, setLifecycle] = useState<UserLifecycle>("all");
  const [sortBy, setSortBy] = useState<UserSortField | undefined>(undefined);
  const [sortOrder, setSortOrder] = useState<UserSortOrder | undefined>(undefined);
  const [selected, setSelected] = useState<AdminUserRead | null>(null);
  const [sessionPage, setSessionPage] = useState(1);
  const [editing, setEditing] = useState<AdminUserRead | null>(null);
  const [passwordTarget, setPasswordTarget] = useState<AdminUserRead | null>(null);
  const [deleteTargets, setDeleteTargets] = useState<string[] | null>(null);
  const [selectedRowKeys, setSelectedRowKeys] = useState<string[]>([]);
  const [creating, setCreating] = useState(false);
  const [createForm] = Form.useForm<CreateUserFormValues>();
  const [editForm] = Form.useForm<EditUserFormValues>();
  const [passwordForm] = Form.useForm<{ new_password: string }>();
  const [deleteReasonForm] = Form.useForm<{ deletion_reason?: string }>();
  const users = useQuery({
    queryKey: ["admin-users", page, search, lifecycle, sortBy ?? null, sortOrder ?? null],
    queryFn: () => adminApi.users({ page, search: search || undefined, lifecycle, sortBy, sortOrder }),
  });
  const canCreate = canAccess(current, "users:create");
  const canUpdate = canAccess(current, "users:update");
  const canDelete = canAccess(current, "users:delete");
  const canRestore = canAccess(current, "users:restore");
  const canReadPoints = canAccess(current, "points:read");
  const sessions = useQuery({
    queryKey: ["admin-user-sessions", selected?.id, sessionPage],
    queryFn: () => adminApi.userSessions(selected!.id, sessionPage),
    enabled: Boolean(selected) && canAccess(current, "users:sessions:read"),
  });
  const invalidate = async () => queryClient.invalidateQueries({ queryKey: ["admin-users"] });
  const createMutation = useMutation({
    mutationFn: (values: CreateUserFormValues) => {
      const phoneE164 = normalizeInputPhone(values.phone_number);
      if (!phoneE164) throw new Error("请输入有效的 8 位香港手机号");
      return adminApi.createUser({
        phone_e164: phoneE164,
        username: values.username.trim(),
        initial_password: values.initial_password,
        display_name: values.display_name?.trim() || undefined,
        is_active: values.is_active,
      });
    },
    onSuccess: async () => {
      message.success("用户已创建");
      setCreating(false);
      createForm.resetFields();
      await invalidate();
    },
  });
  const editMutation = useMutation({
    mutationFn: (values: EditUserFormValues) => {
      const phoneE164 = normalizeInputPhone(values.phone_number);
      if (!phoneE164) throw new Error("请输入有效的 8 位香港手机号");
      return adminApi.updateUser(editing!.id, {
        phone_e164: phoneE164,
        username: values.username.trim(),
        display_name: values.display_name?.trim() || null,
      });
    },
    onSuccess: async () => { message.success("用户资料已更新"); setEditing(null); await invalidate(); },
  });
  const batchStatusMutation = useMutation({
    mutationFn: ({ userIds, isActive }: { userIds: string[]; isActive: boolean }) =>
      adminApi.setUserStatusBulk({ user_ids: userIds, is_active: isActive }),
    onSuccess: async (result, { isActive }) => {
      message.success(`已批量${isActive ? "启用" : "停用"} ${result.completed_count} 名用户`);
      setSelectedRowKeys([]);
      await invalidate();
    },
  });
  const statusMutation = useMutation({
    mutationFn: ({ userId, isActive }: { userId: string; isActive: boolean }) =>
      adminApi.setUserStatus(userId, isActive),
    onSuccess: async () => {
      message.success("账户状态已更新");
      await invalidate();
    },
    onError: (error) => message.error(errorMessage(error)),
  });
  const batchDeleteMutation = useMutation({
    mutationFn: ({ userIds, deletionReason }: { userIds: string[]; deletionReason?: string | null }) =>
      adminApi.deleteUsersBulk({ user_ids: userIds, deletion_reason: deletionReason ?? null }),
    onSuccess: async (result) => {
      message.success(`已将 ${result.completed_count} 名用户移入回收站`);
      setDeleteTargets(null);
      deleteReasonForm.resetFields();
      setSelectedRowKeys([]);
      await invalidate();
    },
  });
  const restoreMutation = useMutation({
    mutationFn: (userId: string) => adminApi.restoreUser(userId),
    onSuccess: async () => {
      message.success("用户已恢复，账户保持停用");
      await invalidate();
    },
  });
  const batchRestoreMutation = useMutation({
    mutationFn: (userIds: string[]) => adminApi.restoreUsersBulk({ user_ids: userIds }),
    onSuccess: async (result) => {
      message.success(`已恢复 ${result.completed_count} 名用户，账户保持停用`);
      setSelectedRowKeys([]);
      await invalidate();
    },
  });
  const resetPasswordMutation = useMutation({
    mutationFn: ({ userId, newPassword }: { userId: string; newPassword: string }) =>
      adminApi.resetUserPassword(userId, newPassword),
    onSuccess: () => {
      message.success("密码已重置，用户现有会话已撤销");
      setPasswordTarget(null);
      passwordForm.resetFields();
    },
  });
  const revokeSessionsMutation = useLockedMutation({
    mutationFn: (userId: string) => adminApi.revokeUserSessions(userId),
    onSuccess: async (_, userId) => {
      message.success("会话已撤销");
      await queryClient.invalidateQueries({ queryKey: ["admin-user-sessions", userId] });
    },
    onError: async (error, userId) => {
      message.error(`会话撤销未确认：${errorMessage(error)}。请核对刷新后的会话状态，再决定是否重试。`);
      await queryClient.invalidateQueries({ queryKey: ["admin-user-sessions", userId] });
    },
  });
  const submitSearch = () => {
    setPage(1);
    setSelectedRowKeys([]);
    setSearch(searchDraft.trim());
  };
  const resetSearch = () => {
    setPage(1);
    setSelectedRowKeys([]);
    setSearch("");
    setSearchDraft("");
    setSortBy(undefined);
    setSortOrder(undefined);
  };
  const changeLifecycle = (value: UserLifecycle) => {
    setLifecycle(value);
    setPage(1);
    setSelectedRowKeys([]);
    if (value !== "deleted" && sortBy && DELETED_ONLY_SORT_FIELDS.has(sortBy)) {
      setSortBy(undefined);
      setSortOrder(undefined);
    }
  };
  const sortOrderFor = (field: UserSortField): "ascend" | "descend" | null => {
    if (sortBy !== field || !sortOrder) return null;
    return sortOrder === "asc" ? "ascend" : "descend";
  };
  const beginBulkStatusChange = (isActive: boolean) => {
    const userIds = [...selectedRowKeys];
    void batchStatusMutation
      .mutateAsync({ userIds, isActive })
      .catch((error: unknown) => message.error(errorMessage(error)));
  };
  const beginBulkDelete = () => {
    setDeleteTargets([...selectedRowKeys]);
    deleteReasonForm.resetFields();
  };
  const beginBulkRestore = () => {
    const userIds = [...selectedRowKeys];
    void batchRestoreMutation.mutateAsync(userIds).catch((error: unknown) => message.error(errorMessage(error)));
  };

  return (
    <PageFrame title="用户管理" description="管理账户状态、回收站、基础资料、凭据与会话。">
      <QueryState loading={users.isLoading} error={users.isError ? errorMessage(users.error) : undefined} onRetry={() => void users.refetch()} />
      {users.data && (
        <ProTable<AdminUserRead>
          className="responsive-data-table"
          rowKey="id"
          headerTitle="用户列表"
          dataSource={users.data.items}
          search={false}
          options={{
            density: true,
            fullScreen: true,
            reload: () => void users.refetch(),
            setting: true,
          }}
          cardProps={false}
          rowSelection={
            (lifecycle === "deleted" ? canRestore : canUpdate || canDelete)
              ? {
                  selectedRowKeys,
                  onChange: (keys) => setSelectedRowKeys(keys.map(String)),
                  getCheckboxProps: (record) => ({
                    disabled: lifecycle === "deleted" && !record.can_restore,
                  }),
                }
              : false
          }
          tableAlertRender={({ selectedRowKeys: keys }) => <span>已选择 {keys.length} 项</span>}
          tableAlertOptionRender={({ onCleanSelected }) => lifecycle === "deleted" ? (
            <Space size={8} wrap={false}>
              <Button
                size="small"
                icon={<UndoOutlined />}
                loading={batchRestoreMutation.isPending}
                onClick={beginBulkRestore}
              >
                批量恢复
              </Button>
              <Button type="link" size="small" onClick={onCleanSelected}>取消选择</Button>
            </Space>
          ) : (
            <Space size={8} wrap={false}>
              {canUpdate && (
                <Button
                  size="small"
                  icon={<CheckCircleOutlined />}
                  disabled={batchStatusMutation.isPending || batchDeleteMutation.isPending}
                  loading={batchStatusMutation.isPending && batchStatusMutation.variables?.isActive}
                  onClick={() => beginBulkStatusChange(true)}
                >
                  批量启用
                </Button>
              )}
              {canUpdate && (
                <Button
                  size="small"
                  danger
                  icon={<StopOutlined />}
                  disabled={batchStatusMutation.isPending || batchDeleteMutation.isPending}
                  loading={batchStatusMutation.isPending && !batchStatusMutation.variables?.isActive}
                  onClick={() => beginBulkStatusChange(false)}
                >
                  批量停用
                </Button>
              )}
              {canDelete && (
                <Button
                  size="small"
                  danger
                  icon={<DeleteOutlined />}
                  disabled={batchStatusMutation.isPending || batchDeleteMutation.isPending}
                  loading={batchDeleteMutation.isPending}
                  onClick={beginBulkDelete}
                >
                  批量删除
                </Button>
              )}
              <Button type="link" size="small" onClick={onCleanSelected}>取消选择</Button>
            </Space>
          )}
          toolBarRender={() => [(
            <div className="responsive-table-toolbar users-table-toolbar" key="user-toolbar">
              {canCreate && (
                <Button
                  className="table-toolbar-create"
                  type="primary"
                  icon={<PlusOutlined />}
                  onClick={() => {
                    createMutation.reset();
                    createForm.resetFields();
                    createForm.setFieldsValue({ is_active: true });
                    setCreating(true);
                  }}
                >
                  新建用户
                </Button>
              )}
              <Segmented<UserLifecycle>
                className="table-toolbar-desktop-lifecycle"
                aria-label="用户生命周期"
                options={[
                  { label: "全部", value: "all" },
                  { label: "启用", value: "active" },
                  { label: "停用", value: "inactive" },
                  { label: "回收站", value: "deleted" },
                ]}
                value={lifecycle}
                onChange={changeLifecycle}
              />
              <Select<UserLifecycle>
                className="table-toolbar-mobile-lifecycle"
                aria-label="用户生命周期（移动端）"
                options={[
                  { label: "全部用户", value: "all" },
                  { label: "启用用户", value: "active" },
                  { label: "停用用户", value: "inactive" },
                  { label: "用户回收站", value: "deleted" },
                ]}
                value={lifecycle}
                onChange={changeLifecycle}
              />
              <Input.Search
                className="table-toolbar-search"
                allowClear
                aria-label="搜索用户"
                placeholder="用户名、昵称或手机号"
                style={{ width: 240 }}
                value={searchDraft}
                onChange={(event) => setSearchDraft(event.target.value)}
                onSearch={submitSearch}
              />
              <Button className="table-toolbar-reset" onClick={resetSearch}>重置</Button>
            </div>
          )]}
          scroll={{ x: "max-content" }}
          onChange={(_pagination, _filters, sorter) => {
            const active = Array.isArray(sorter) ? sorter[0] : sorter;
            const field = active && isUserSortField(active.columnKey) ? active.columnKey : undefined;
            const nextOrder: UserSortOrder | undefined =
              active?.order === "ascend" ? "asc" : active?.order === "descend" ? "desc" : undefined;
            const nextField = nextOrder ? field : undefined;
            if (nextField !== sortBy || nextOrder !== sortOrder) {
              setSortBy(nextField);
              setSortOrder(nextOrder);
              setPage(1);
              setSelectedRowKeys([]);
            }
          }}
          pagination={{
            current: page,
            pageSize: 20,
            total: users.data.total,
            showSizeChanger: false,
            onChange: (nextPage) => {
              setPage(nextPage);
              setSelectedRowKeys([]);
            },
          }}
          columns={[
            {
              title: "用户名",
              key: "username",
              dataIndex: "username",
              sorter: true,
              sortDirections: ["ascend", "descend"],
              sortOrder: sortOrderFor("username"),
              onHeaderCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }),
              onCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }),
              render: (_, row) => (
                <Button type="link" style={{ paddingInline: 0, height: "auto" }} onClick={() => setDetailId(row.id)}>
                  {row.username}
                </Button>
              ),
            },
            {
              title: "手机号",
              key: "phone_e164",
              dataIndex: "phone_e164",
              width: 120,
              sorter: true,
              sortDirections: ["ascend", "descend"],
              sortOrder: sortOrderFor("phone_e164"),
              onHeaderCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }),
              onCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }),
              render: (_, row) => formatPhoneDisplay(row.phone_e164),
            },
            {
              title: "会员等级",
              key: "member_level",
              dataIndex: "member_level_name",
              width: 120,
              sorter: true,
              sortDirections: ["ascend", "descend"],
              sortOrder: sortOrderFor("member_level"),
              onHeaderCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }),
              onCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }),
              render: (_, row) =>
                row.member_level_name ? (
                  <Tag color="gold">{row.member_level_name}</Tag>
                ) : (
                  <Typography.Text type="secondary">普通会员</Typography.Text>
                ),
            },
            {
              title: "积分",
              key: "available_points",
              dataIndex: "available_points",
              width: 100,
              sorter: true,
              sortDirections: ["ascend", "descend"],
              sortOrder: sortOrderFor("available_points"),
              onHeaderCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }),
              onCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }),
              render: (_, row) => {
                const pointsText =
                  row.available_points !== null && row.available_points !== undefined ? row.available_points : "-";
                if (!canReadPoints) return pointsText;
                return (
                  <Button
                    type="link"
                    style={{ paddingInline: 0, height: "auto" }}
                    onClick={() => setPointsUser(row)}
                  >
                    {row.available_points ?? 0}
                  </Button>
                );
              },
            },
            {
              title: "状态",
              key: "is_active",
              dataIndex: "is_active",
              width: 104,
              sorter: true,
              sortDirections: ["ascend", "descend"],
              sortOrder: sortOrderFor("is_active"),
              onHeaderCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }),
              onCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }),
              render: (_value, row) => {
                if (lifecycle === "deleted") {
                  if (row.can_restore) return <Tag color="warning">可恢复</Tag>;
                  return <Tag>不可恢复</Tag>;
                }
                return (
                  <StatusToggleTag
                    active={row.is_active}
                    ariaLabel={`${row.is_active ? "停用" : "启用"}用户：${row.username}`}
                    interactive={canUpdate}
                    loading={statusMutation.isPending && statusMutation.variables?.userId === row.id}
                    readOnlyReason="没有修改用户的权限"
                    onToggle={() => statusMutation.mutate({ userId: row.id, isActive: !row.is_active })}
                  />
                );
              },
            },
            {
              title: "创建时间",
              key: "created_at",
              dataIndex: "created_at",
              width: 175,
              sorter: true,
              sortDirections: ["ascend", "descend"],
              sortOrder: sortOrderFor("created_at"),
              onHeaderCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }),
              onCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }),
              render: (_, row) => formatTime(row.created_at),
            },
            ...(lifecycle === "deleted" ? [
              {
                title: "删除时间",
                key: "deleted_at",
                dataIndex: "deleted_at",
                width: 175,
                sorter: true,
                sortDirections: ["ascend", "descend"] as ("ascend" | "descend")[],
                sortOrder: sortOrderFor("deleted_at"),
                onHeaderCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }),
                onCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }),
                render: (_: unknown, row: AdminUserRead) => formatTime(row.deleted_at),
              },
              {
                title: "删除主体",
                key: "deleted_by_type",
                dataIndex: "deleted_by_type",
                width: 110,
                sorter: true,
                sortDirections: ["ascend", "descend"] as ("ascend" | "descend")[],
                sortOrder: sortOrderFor("deleted_by_type"),
                onHeaderCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }),
                onCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }),
                render: (_: unknown, row: AdminUserRead) => deletionActorLabel(row.deleted_by_type),
              },
              {
                title: "删除原因",
                key: "deletion_reason",
                dataIndex: "deletion_reason",
                width: 120,
                sorter: true,
                sortDirections: ["ascend", "descend"] as ("ascend" | "descend")[],
                sortOrder: sortOrderFor("deletion_reason"),
                onHeaderCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }),
                onCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }),
                render: (_: unknown, row: AdminUserRead) => deletionReasonLabel(row.deletion_reason),
              },
            ] : []),
            { title: "操作", key: "actions", width: lifecycle === "deleted" ? 90 : 315, onHeaderCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }), onCell: () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } }), render: (_, row) => lifecycle === "deleted" ? (
              canRestore && (
                <Button
                  type="link"
                  size="small"
                  icon={<UndoOutlined />}
                  disabled={!row.can_restore}
                  loading={restoreMutation.isPending && restoreMutation.variables === row.id}
                  onClick={() => void restoreMutation.mutateAsync(row.id).catch((error: unknown) => message.error(errorMessage(error)))}
                >
                  恢复
                </Button>
              )
            ) : (
              <Space className="table-actions" size={[4, 0]} wrap={false}>
                {canUpdate && <Button type="link" size="small" icon={<EditOutlined />} onClick={() => {
                  editMutation.reset();
                  setEditing(row);
                  editForm.setFieldsValue({
                    phone_number: formatPhoneDisplay(row.phone_e164, ""),
                    username: row.username,
                    display_name: row.display_name ?? undefined,
                  });
                }}>编辑</Button>}
                 {canUpdate && <Button type="link" size="small" icon={<PoweroffOutlined />} danger={row.is_active} loading={statusMutation.isPending && statusMutation.variables?.userId === row.id} disabled={statusMutation.isPending && statusMutation.variables?.userId === row.id} onClick={() => statusMutation.mutate({ userId: row.id, isActive: !row.is_active })}>{row.is_active ? "停用" : "启用"}</Button>}
                {canAccess(current, "users:sessions:read") && <Button type="link" size="small" disabled={revokeSessionsMutation.isPending} icon={<LaptopOutlined />} onClick={() => { setSessionPage(1); setSelected(row); }}>会话</Button>}
                {canAccess(current, "users:credentials:reset") && <Button type="link" size="small" icon={<KeyOutlined />} onClick={() => { setPasswordTarget(row); passwordForm.resetFields(); }}>重置密码</Button>}
                {canDelete && <Button type="link" size="small" danger icon={<DeleteOutlined />} loading={batchDeleteMutation.isPending && batchDeleteMutation.variables?.userIds.length === 1 && batchDeleteMutation.variables.userIds[0] === row.id} onClick={() => { setDeleteTargets([row.id]); deleteReasonForm.resetFields(); }}>删除</Button>}
              </Space>
            ) },
          ]}
        />
      )}

      <Modal
        open={creating}
        title="新建用户"
        okText="创建"
        mask={{ closable: false }}
        closable={!createMutation.isPending}
        keyboard={!createMutation.isPending}
        cancelButtonProps={{ disabled: createMutation.isPending }}
        confirmLoading={createMutation.isPending}
        onCancel={() => {
          if (createMutation.isPending) return;
          setCreating(false);
          createForm.resetFields();
          createMutation.reset();
        }}
        onOk={() => createForm.submit()}
      >
        {createMutation.isError && <Alert showIcon type="error" style={{ marginBottom: 16 }} title={errorMessage(createMutation.error)} />}
        <Form<CreateUserFormValues>
          form={createForm}
          layout="vertical"
          disabled={createMutation.isPending}
          initialValues={{ is_active: true }}
          onFinish={(values) => createMutation.mutate(values)}
        >
          <Form.Item
            label="手机号"
            name="phone_number"
            required
            rules={[
              {
                validator: (_, value: string | undefined) => validatePhoneNumber(value),
              },
            ]}
          >
            <Input autoComplete="off" inputMode="tel" maxLength={16} placeholder="请输入 8 位香港手机号" />
          </Form.Item>
          <Form.Item
            label="用户名"
            name="username"
            rules={[
              { required: true, message: "请输入用户名" },
              { min: 3, max: 30, message: "用户名必须为 3 至 30 个字符" },
              { pattern: USERNAME_PATTERN, message: "用户名仅支持英文字母、数字、点号、下划线或连字符" },
            ]}
          >
            <Input autoComplete="off" maxLength={30} placeholder="3 至 30 个字符" />
          </Form.Item>
          <Form.Item
            label="初始密码"
            name="initial_password"
            rules={[
              { required: true, message: "请输入初始密码" },
              { min: 6, max: 16, message: "密码必须为 6 至 16 个字符" },
            ]}
          >
            <Input.Password autoComplete="new-password" maxLength={16} placeholder="6 至 16 个字符" />
          </Form.Item>
          <Form.Item
            label="确认初始密码"
            name="confirm_password"
            dependencies={["initial_password"]}
            rules={[
              { required: true, message: "请再次输入初始密码" },
              ({ getFieldValue }) => ({
                validator(_, value) {
                  return !value || getFieldValue("initial_password") === value
                    ? Promise.resolve()
                    : Promise.reject(new Error("两次输入的密码不一致"));
                },
              }),
            ]}
          >
            <Input.Password autoComplete="new-password" maxLength={16} placeholder="请再次输入密码" />
          </Form.Item>
          <Form.Item label="显示名称" name="display_name">
            <Input autoComplete="off" maxLength={100} placeholder="选填" />
          </Form.Item>
          <Form.Item name="is_active" valuePropName="checked">
            <Checkbox>允许登录</Checkbox>
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        open={Boolean(editing)}
        title="编辑用户资料"
        okText="保存"
        mask={{ closable: false }}
        closable={!editMutation.isPending}
        keyboard={!editMutation.isPending}
        cancelButtonProps={{ disabled: editMutation.isPending }}
        onCancel={() => {
          if (editMutation.isPending) return;
          setEditing(null);
        }}
        confirmLoading={editMutation.isPending}
        onOk={() => editForm.submit()}
      >
        {editMutation.isError && <Alert showIcon type="error" style={{ marginBottom: 16 }} title={errorMessage(editMutation.error)} />}
        <Form<EditUserFormValues>
          form={editForm}
          layout="vertical"
          disabled={editMutation.isPending}
          onFinish={(values) => editMutation.mutate(values)}
        >
          <Form.Item
            label="手机号"
            name="phone_number"
            required
            rules={[
              {
                validator: (_, value: string | undefined) => validatePhoneNumber(value),
              },
            ]}
          >
            <Input autoComplete="off" inputMode="tel" maxLength={16} placeholder="请输入 8 位香港手机号" />
          </Form.Item>
          <Form.Item
            label="用户名"
            name="username"
            rules={[
              { required: true, message: "请输入用户名" },
              { min: 3, max: 30, message: "用户名必须为 3 至 30 个字符" },
              { pattern: USERNAME_PATTERN, message: "用户名仅支持英文字母、数字、点号、下划线或连字符" },
            ]}
          >
            <Input autoComplete="off" maxLength={30} placeholder="3 至 30 个字符" />
          </Form.Item>
          <Form.Item label="显示名称" name="display_name">
            <Input autoComplete="off" maxLength={100} placeholder="选填" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal open={Boolean(passwordTarget)} title="设置新的临时密码" okText="确定" confirmLoading={resetPasswordMutation.isPending} onCancel={() => setPasswordTarget(null)} onOk={() => passwordForm.submit()}>
        {resetPasswordMutation.isError && <Alert showIcon type="error" title={errorMessage(resetPasswordMutation.error)} />}
        <Form form={passwordForm} layout="vertical" onFinish={({ new_password }) => {
           const target = passwordTarget;
           if (!target) return;
           resetPasswordMutation.mutate({ userId: target.id, newPassword: new_password });
         }}>
          <Form.Item label="新密码" name="new_password" rules={[{ required: true }, { min: 6, max: 64, message: "密码必须为 6 至 64 个字符" }]}><Input.Password autoComplete="new-password" maxLength={64} /></Form.Item>
        </Form>
      </Modal>

      <StandardConfirmModal
        open={Boolean(deleteTargets)}
        title={`确认将 ${deleteTargets?.length ?? 0} 名用户移入回收站`}
        description="确认后所选账户将被停用，现有登录会话将被撤销。用户资料保留，可在回收站恢复，恢复后仍为停用状态。"
        loading={batchDeleteMutation.isPending}
        onCancel={() => { setDeleteTargets(null); deleteReasonForm.resetFields(); }}
        onConfirm={async () => {
          const targets = deleteTargets;
          if (!targets?.length) throw new Error("请选择要移入回收站的用户");
          const { deletion_reason } = await deleteReasonForm.validateFields();
          await batchDeleteMutation.mutateAsync({ userIds: targets, deletionReason: deletion_reason?.trim() || null });
        }}
      >
        <Form
          form={deleteReasonForm}
          layout="vertical"
          disabled={batchDeleteMutation.isPending}
        >
          <Form.Item label="删除原因" name="deletion_reason" extra="可留空，最多 100 个字符">
            <Input.TextArea maxLength={100} showCount autoFocus />
          </Form.Item>
        </Form>
      </StandardConfirmModal>

      <Drawer open={Boolean(selected)} closable={!revokeSessionsMutation.isPending} keyboard={!revokeSessionsMutation.isPending} mask={{ closable: !revokeSessionsMutation.isPending }} styles={{ wrapper: { width: 560 } }} title={selected ? `${selected.username} 的会话` : "用户会话"} onClose={() => { if (revokeSessionsMutation.isPending) return; setSelected(null); setSessionPage(1); }} extra={selected && canAccess(current, "users:sessions:revoke") ? <Button danger disabled={sessions.isFetching || sessions.isError || !sessions.data} loading={revokeSessionsMutation.isPending} onClick={() => revokeSessionsMutation.mutate(selected.id)}>撤销全部</Button> : null}>
        <QueryState loading={sessions.isLoading} error={sessions.isError ? errorMessage(sessions.error) : undefined} empty={sessions.data?.items.length === 0} onRetry={() => void sessions.refetch()} />
        {!sessions.isError && sessions.data?.items.map((session) => <div className="session-row" key={session.id}><Flex justify="space-between"><Typography.Text strong>{session.device_name || "未知设备"}</Typography.Text>{session.revoked_at ? <Tag>已撤销</Tag> : <Tag color="success">有效</Tag>}</Flex><Typography.Text type="secondary">{session.ip_masked || "未知地址"} · 最近活动 {formatTime(session.last_seen_at)}</Typography.Text></div>)}
        {!sessions.isError && sessions.data && sessions.data.total_pages > 1 && <Pagination disabled={revokeSessionsMutation.isPending} current={sessionPage} pageSize={sessions.data.page_size} total={sessions.data.total} showSizeChanger={false} onChange={setSessionPage} />}
      </Drawer>

      <UserDetailDrawer key={detailId} id={detailId} onClose={() => setDetailId(undefined)} />
      <UserPointsDrawer key={pointsUser?.id ?? "none"} user={pointsUser} onClose={() => setPointsUser(null)} />
    </PageFrame>
  );
}

export default UsersPage;
