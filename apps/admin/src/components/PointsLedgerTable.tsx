import type { PointsLedgerRead } from "@ckcoral/api-client";
import { formatDateTime } from "@ckcoral/datetime";
import { Space, Table, Tag, Tooltip, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";

import { plainTextPreview } from "@/lib/text";

interface PointsLedgerTableProps {
  items: PointsLedgerRead[];
  loading: boolean;
  page: number;
  pageSize?: number;
  total: number;
  showPagination?: boolean;
  onPageChange: (nextPage: number) => void;
}

/** 积分流水条目类型到中文标签与颜色的映射。 */
const ENTRY_TYPE_META: Record<string, { label: string; color: string }> = {
  grant: { label: "发放", color: "green" },
  spend: { label: "消费扣除", color: "blue" },
  release: { label: "退回释放", color: "cyan" },
  reverse: { label: "扣减冲销", color: "red" },
  expire: { label: "过期失效", color: "default" },
};

/** 积分流水来源类型的中文标签映射。 */
const SOURCE_TYPE_LABELS: Record<string, string> = {
  order: "订单",
  manual: "人工",
  invite: "邀请",
  refund: "退款",
  redemption: "兑换",
  register: "注册",
};

const CELL_STYLE = () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } as const });

/** 精简版积分不可变流水列表（5 列高密度展示，不含冻结与欠额变动列）。 */
export function PointsLedgerTable({
  items,
  loading,
  page,
  pageSize = 20,
  total,
  showPagination = true,
  onPageChange,
}: PointsLedgerTableProps) {
  const columns: ColumnsType<PointsLedgerRead> = [
    {
      title: "发生时间",
      dataIndex: "created_at",
      key: "created_at",
      width: 175,
      render: (_, row) => formatDateTime(row.created_at),
    },
    {
      title: "条目类型",
      dataIndex: "entry_type",
      key: "entry_type",
      width: 108,
      render: (value: string) => {
        const meta = ENTRY_TYPE_META[value];
        return <Tag color={meta?.color ?? "default"}>{meta?.label ?? value}</Tag>;
      },
    },
    {
      title: "积分变动",
      dataIndex: "available_delta",
      key: "available_delta",
      width: 108,
      render: (value: number) => {
        if (value > 0) return <Typography.Text strong type="success">+{value}</Typography.Text>;
        if (value < 0) return <Typography.Text strong type="danger">{value}</Typography.Text>;
        return <span>0</span>;
      },
    },
    {
      title: "来源",
      key: "source",
      width: 190,
      render: (_, row) => (
        <Space size={6}>
          <Tag>{SOURCE_TYPE_LABELS[row.source_type] ?? row.source_type}</Tag>
          <Typography.Text copyable={{ text: row.source_id }}>{row.source_id.slice(0, 8)}</Typography.Text>
          {row.reverses_ledger_id && (
            <Tooltip title={`冲销原流水：${row.reverses_ledger_id}`}>
              <Tag color="red">冲销</Tag>
            </Tooltip>
          )}
        </Space>
      ),
    },
    {
      title: "说明备注",
      dataIndex: "note",
      key: "note",
      render: (value: string | null) => {
        if (!value) return "-";
        const text = plainTextPreview(value, 120);
        if (!text) return "-";
        return (
          <Typography.Text style={{ maxWidth: 320 }} ellipsis={{ tooltip: text }}>
            {text}
          </Typography.Text>
        );
      },
    },
  ];

  return (
    <Table<PointsLedgerRead>
      rowKey="id"
      loading={loading}
      dataSource={items}
      columns={columns.map((column) => ({
        ...column,
        onHeaderCell: CELL_STYLE,
        onCell: CELL_STYLE,
      }))}
      scroll={{ x: "max-content" }}
      pagination={
        showPagination
          ? {
              current: page,
              pageSize,
              showSizeChanger: false,
              total,
              onChange: onPageChange,
              showTotal: (count) => `共 ${count} 条积分流水`,
            }
          : false
      }
    />
  );
}
