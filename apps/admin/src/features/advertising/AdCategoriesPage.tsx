import type { AdCategoryCreate, AdCategoryRead, AdCategoryUpdate } from "@ckcoral/api-client";
import {
  CopyOutlined,
  DeleteOutlined,
  EditOutlined,
  PlusOutlined,
  ReloadOutlined,
  SearchOutlined,
} from "@ant-design/icons";
import { history } from "@umijs/max";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  App,
  Button,
  Col,
  Flex,
  Form,
  Input,
  InputNumber,
  Row,
  Select,
  Space,
  Switch,
  Tag,
  Tooltip,
  Typography,
} from "antd";
import type { Key } from "react";
import { useRef, useState } from "react";

import { EditorModal } from "@/components/EditorModal";
import { PageFrame } from "@/components/PageFrame";
import { ResourceTable } from "@/components/ResourceTable";
import { StandardConfirmModal } from "@/components/StandardConfirmModal";
import { canAccess, useCurrentAdmin } from "@/features/auth";
import { advertisingApi } from "@/lib/api/advertising";
import { errorMessage } from "@/lib/api/http";
import { AD_LAYOUT_LABELS, AD_LAYOUT_OPTIONS, formatLocalDateTime } from "./constants";

function AdCategoryEditorModal({
  target,
  done,
  close,
}: {
  target: AdCategoryRead | null;
  done: () => Promise<void>;
  close: () => void;
}) {
  const { message } = App.useApp();
  const [form] = Form.useForm();

  return (
    <EditorModal
      title={target ? "编辑广告分类" : "新建广告分类"}
      width={620}
      onClose={close}
      onSave={async () => {
        const values = await form.validateFields();
        const common = {
          name: values.name.trim(),
          description: values.description?.trim() || "",
          layout_type: values.layout_type ?? "carousel",
          max_items: values.max_items ?? 5,
          recommended_width: values.recommended_width ?? null,
          recommended_height: values.recommended_height ?? null,
          sort_order: values.sort_order ?? null,
          is_active: values.is_active ?? true,
        };
        if (target) {
          const updatePayload: AdCategoryUpdate = {
            ...common,
            revision: target.revision,
          };
          await advertisingApi.updateCategory(target.id, updatePayload);
        } else {
          const createPayload: AdCategoryCreate = {
            ...common,
            code: values.code.trim().toLowerCase(),
          };
          await advertisingApi.createCategory(createPayload);
        }
        message.success(target ? "广告分类已更新" : "广告分类已创建");
        await done();
        close();
      }}
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{
          code: target?.code ?? "",
          name: target?.name ?? "",
          description: target?.description ?? "",
          layout_type: target?.layout_type ?? "carousel",
          max_items: target?.max_items ?? 5,
          recommended_width: target?.recommended_width ?? null,
          recommended_height: target?.recommended_height ?? null,
          sort_order: target?.sort_order ?? null,
          is_active: target?.is_active ?? true,
        }}
      >
        <Row gutter={16}>
          <Col span={12}>
            <Form.Item
              name="code"
              label="调用编码 (code)"
              tooltip={
                target
                  ? "创建后编码已锁定，避免影响前端页面调用"
                  : "小程序首页固定调用 home，我的页面固定调用 mine，也可自定义其他英文编码"
              }
              rules={[
                { required: true, message: "请输入调用编码" },
                {
                  pattern: /^[a-z][a-z0-9_-]{1,63}$/,
                  message: "须以小写字母开头，由 2 至 64 位小写字母、数字、下划线或短横线组成",
                },
              ]}
            >
              <Input maxLength={64} disabled={Boolean(target)} placeholder="如 home、mine" />
            </Form.Item>
          </Col>
          <Col span={12}>
            <Form.Item
              name="name"
              label="广告分类名称"
              rules={[{ required: true, whitespace: true, max: 100, message: "请输入广告分类名称" }]}
            >
              <Input maxLength={100} placeholder="例如：首页、我的" />
            </Form.Item>
          </Col>
        </Row>

        <Row gutter={16}>
          <Col span={12}>
            <Form.Item name="layout_type" label="展示形态">
              <Select options={AD_LAYOUT_OPTIONS} />
            </Form.Item>
          </Col>
          <Col span={12}>
            <Form.Item
              name="max_items"
              label="单次最大展示条数"
              rules={[{ required: true, type: "number", min: 1, max: 20 }]}
            >
              <InputNumber min={1} max={20} precision={0} style={{ width: "100%" }} />
            </Form.Item>
          </Col>
        </Row>

        <Row gutter={16}>
          <Col span={8}>
            <Form.Item
              name="recommended_width"
              label="建议宽（px，选填）"
              tooltip="与建议高同时填写时，作为上传参考并锁定小程序广告位展示比例；留空则自动按首图比例适配"
            >
              <InputNumber min={1} max={10000} precision={0} style={{ width: "100%" }} placeholder="如 750" />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item
              name="recommended_height"
              label="建议高（px，选填）"
              tooltip="与建议宽同时填写时生效，用于锁定小程序广告位展示比例"
            >
              <InputNumber min={1} max={10000} precision={0} style={{ width: "100%" }} placeholder="如 300" />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="sort_order" label="排序权重（选填）">
              <InputNumber min={0} max={1000000} precision={0} style={{ width: "100%" }} placeholder="留空排最后" />
            </Form.Item>
          </Col>
        </Row>

        <Form.Item name="description" label="位置说明与备注（选填）" rules={[{ max: 300 }]}>
          <Input maxLength={300} placeholder="例如：首页搜索栏下方轮播区，建议 5:2 宽图" />
        </Form.Item>

        <Form.Item name="is_active" label="启用状态" valuePropName="checked">
          <Switch checkedChildren="启用" unCheckedChildren="停用" />
        </Form.Item>
      </Form>
    </EditorModal>
  );
}

export function AdCategoriesPage() {
  const { message } = App.useApp();
  const admin = useCurrentAdmin();
  const client = useQueryClient();

  const allowed = canAccess(admin, "ads:read");
  const canCreate = canAccess(admin, "ads:create");
  const canUpdate = canAccess(admin, "ads:update");
  const canDelete = canAccess(admin, "ads:delete");

  const [page, setPage] = useState(1);
  const [searchDraft, setSearchDraft] = useState("");
  const [search, setSearch] = useState("");
  const [activeFilter, setActiveFilter] = useState<"all" | "active" | "inactive">("all");
  const [selectedKeys, setSelectedKeys] = useState<Key[]>([]);
  const [selectedRows, setSelectedRows] = useState<AdCategoryRead[]>([]);
  const [edit, setEdit] = useState<{ target: AdCategoryRead | null }>();
  const [deleteTarget, setDeleteTarget] = useState<AdCategoryRead | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [batchLoading, setBatchLoading] = useState(false);
  const writeLock = useRef(false);

  const query = useQuery({
    queryKey: ["ad-categories", page, search, activeFilter],
    queryFn: () =>
      advertisingApi.categories({
        page,
        search: search || undefined,
        is_active: activeFilter === "all" ? undefined : activeFilter === "active",
      }),
    enabled: allowed,
  });

  const refresh = async () => {
    await Promise.all([
      client.invalidateQueries({ queryKey: ["ad-categories"] }),
      client.invalidateQueries({ queryKey: ["ad-categories-all"] }),
      client.invalidateQueries({ queryKey: ["ads-list"] }),
    ]);
  };

  const clearSelection = () => {
    setSelectedKeys([]);
    setSelectedRows([]);
  };

  const handleBatchStatus = async (isActive: boolean) => {
    if (!selectedRows.length || writeLock.current) return;
    writeLock.current = true;
    setBatchLoading(true);
    try {
      const result = await advertisingApi.categoriesStatusBatch({
        targets: selectedRows.map((row) => ({ id: row.id, revision: row.revision })),
        is_active: isActive,
      });
      message.success(`已批量${isActive ? "启用" : "停用"} ${result.completed_count} 个广告分类`);
      clearSelection();
      await refresh();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      writeLock.current = false; setBatchLoading(false);
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget || writeLock.current) return;
    writeLock.current = true;
    setDeleting(true);
    try {
      await advertisingApi.deleteCategory(deleteTarget.id);
      message.success(`已删除广告分类「${deleteTarget.name}」`);
      setDeleteTarget(null);
      clearSelection();
      await refresh();
    } catch (caught) {
      message.error(errorMessage(caught));
    } finally {
      writeLock.current = false; setDeleting(false);
    }
  };

  const copyCode = async (code: string) => {
    try {
      await globalThis.navigator.clipboard.writeText(code);
      message.success(`已复制调用编码：${code}`);
    } catch {
      message.info(`调用编码：${code}`);
    }
  };

  return (
    <PageFrame
      title="广告分类"
      description="按页面与业务位置维护广告分类及调用编码（如小程序首页对应 home、我的页面对应 mine），数据库默认为空，按需创建。"
    >
      {!allowed ? (
        <Alert type="warning" title="无权查看广告分类" />
      ) : (
        <Flex vertical gap={16}>
          <Flex gap={8} wrap="wrap" align="center">
            <Input
              allowClear
              prefix={<SearchOutlined />}
              placeholder="搜索分类名称或调用编码"
              value={searchDraft}
              onChange={(e) => setSearchDraft(e.target.value)}
              onPressEnter={() => {
                setPage(1);
                setSearch(searchDraft.trim());
                clearSelection();
              }}
              style={{ width: 240 }}
            />
            <Select
              value={activeFilter}
              style={{ width: 140 }}
              onChange={(value) => {
                setActiveFilter(value);
                setPage(1);
                clearSelection();
              }}
              options={[
                { value: "all", label: "全部状态" },
                { value: "active", label: "仅已启用" },
                { value: "inactive", label: "仅已停用" },
              ]}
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
                setSearchDraft("");
                setSearch("");
                setActiveFilter("all");
                setPage(1);
                clearSelection();
              }}
            >
              重置
            </Button>
          </Flex>

          <ResourceTable
            title="广告分类列表"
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
              canUpdate
                ? {
                    keys: selectedKeys,
                    onChange: (keys, rows) => {
                      setSelectedKeys(keys);
                      setSelectedRows(rows);
                    },
                    disabled: batchLoading,
                  }
                : undefined
            }
            toolbar={[
              canUpdate && selectedRows.length > 0 && (
                <Space key="batch">
                  <Button loading={batchLoading} onClick={() => void handleBatchStatus(true)}>
                    批量启用
                  </Button>
                  <Button loading={batchLoading} onClick={() => void handleBatchStatus(false)}>
                    批量停用
                  </Button>
                </Space>
              ),
              canCreate && (
                <Button
                  key="new"
                  type="primary"
                  icon={<PlusOutlined />}
                  onClick={() => setEdit({ target: null })}
                >
                  新建广告分类
                </Button>
              ),
            ]}
            columns={[
              {
                title: "分类名称",
                dataIndex: "name",
                render: (_, row) => (
                  <Space size={6}>
                    <Typography.Text strong>{row.name}</Typography.Text>
                  </Space>
                ),
              },
              {
                title: "调用编码",
                dataIndex: "code",
                render: (_, row) => (
                  <Space size={4}>
                    <Tag color="blue" style={{ marginInlineEnd: 0 }}>
                      {row.code}
                    </Tag>
                    <Tooltip title="复制调用编码">
                      <Button
                        type="text"
                        size="small"
                        icon={<CopyOutlined />}
                        onClick={() => void copyCode(row.code)}
                      />
                    </Tooltip>
                  </Space>
                ),
              },
              {
                title: "展示形态",
                dataIndex: "layout_type",
                render: (_, row) => AD_LAYOUT_LABELS[row.layout_type],
              },
              {
                title: "建议尺寸",
                dataIndex: "recommended_width",
                render: (_, row) =>
                  row.recommended_width && row.recommended_height
                    ? `${row.recommended_width} × ${row.recommended_height} px`
                    : "未限定",
              },
              {
                title: "最大条数",
                dataIndex: "max_items",
                render: (_, row) => `${row.max_items} 条`,
              },
              {
                title: "关联广告",
                dataIndex: "ad_count",
                render: (_, row) => (
                  <Button
                    type="link"
                    size="small"
                    style={{ paddingInline: 0 }}
                    onClick={() => history.push(`/content/ads?category_id=${encodeURIComponent(row.id)}`)}
                  >
                    共 {row.ad_count ?? 0} 条（投放中 {row.live_ad_count ?? 0}）
                  </Button>
                ),
              },
              {
                title: "排序权重",
                dataIndex: "sort_order",
                render: (_, row) => (row.sort_order ?? "自动"),
              },
              {
                title: "状态",
                dataIndex: "is_active",
                render: (_, row) => (
                  <Tag color={row.is_active ? "success" : "default"}>
                    {row.is_active ? "启用" : "停用"}
                  </Tag>
                ),
              },
              {
                title: "更新时间",
                dataIndex: "updated_at",
                render: (_, row) => formatLocalDateTime(row.updated_at),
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
                      <Tooltip title={(row.ad_count ?? 0) > 0 ? "分类下仍有广告，须先移除或删除下属广告" : undefined}>
                        <Button
                          type="link"
                          size="small"
                          danger
                          icon={<DeleteOutlined />}
                          disabled={(row.ad_count ?? 0) > 0}
                          onClick={() => setDeleteTarget(row)}
                        >
                          删除
                        </Button>
                      </Tooltip>
                    )}
                  </Space>
                ),
              },
            ]}
          />
        </Flex>
      )}

      {edit && (
        <AdCategoryEditorModal
          target={edit.target}
          done={refresh}
          close={() => setEdit(undefined)}
        />
      )}

      <StandardConfirmModal
        open={Boolean(deleteTarget)}
        title="确认删除广告分类"
        description={
          deleteTarget
            ? `确定永久删除广告分类「${deleteTarget.name}」（编码：${deleteTarget.code}）吗？此操作不可恢复。`
            : ""
        }
        loading={deleting}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
      />
    </PageFrame>
  );
}

export default AdCategoriesPage;
