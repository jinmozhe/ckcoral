import { useState } from "react";
import type { CustomerOrderSummary, PointsLedgerRead, WalletLedgerRead } from "@ckcoral/api-client";
import { useQuery } from "@tanstack/react-query";
import { Button, Descriptions, Drawer, Space, Table, Typography } from "antd";
import { UnorderedListOutlined } from "@ant-design/icons";
import { QueryState, formatTime } from "@/components/PageFrame";
import { customersApi } from "@/lib/api/customers";
import { commerceApi } from "@/lib/api/commerce";
import { errorMessage } from "@/lib/api/http";
import { formatPhoneDisplay } from "@/lib/phone";

export function UserDetailDrawer({ id, onClose }: { id?: string; onClose: () => void }) {
  const [ledger, setLedger] = useState<{ type: "points" | "wallet"; id: string }>();
  const [page, setPage] = useState(1);
  const overview = useQuery({ queryKey: ["customer-overview", id], queryFn: () => customersApi.overview(id!), enabled: !!id });
  const points = useQuery({ queryKey: ["customer-points", ledger?.id, page], queryFn: () => commerceApi.pointsLedgers(ledger!.id, page), enabled: !!id && ledger?.type === "points" });
  const wallet = useQuery({ queryKey: ["customer-wallet", ledger?.id, page], queryFn: () => commerceApi.ledgers(ledger!.id, page), enabled: !!id && ledger?.type === "wallet" });
  const data = overview.data;
  const busy = ledger?.type === "points" ? points.isLoading : wallet.isLoading;
  const error = ledger?.type === "points" ? points.error : wallet.error;
  const cell = () => ({ style: { whiteSpace: "nowrap", verticalAlign: "middle" } });
  return <Drawer open={!!id} title="用户综合详情" size={880} onClose={() => { setLedger(undefined); onClose(); }}>
    <QueryState loading={overview.isLoading} error={overview.error ? errorMessage(overview.error) : undefined} onRetry={() => void overview.refetch()} />
    {data && <Space orientation="vertical" size={20} style={{ width: "100%" }}>
      <Descriptions column={2} items={[
        { key: "name", label: "用户", children: data.user.display_name || data.user.username },
        { key: "phone", label: "手机号", children: formatPhoneDisplay(data.user.phone_e164) },
        { key: "id", label: "用户标识", children: <Typography.Text copyable>{data.user.id}</Typography.Text> },
        { key: "state", label: "状态", children: data.user.deleted_at ? "回收站" : data.user.is_active ? "启用" : "停用" },
      ]} />
      {data.allowed_sections.includes("members") && <section><Typography.Title level={5}>会员与推荐关系</Typography.Title>{data.member ? <p>等级：{data.level_name ?? "暂无等级"}；邀请码：{data.member.invitation_code}；推荐人：{data.member.inviter_id ?? "未绑定"}</p> : <p>会员档案缺失，请核对账户。</p>}</section>}
      {data.allowed_sections.includes("points") && <section><Typography.Title level={5}>积分</Typography.Title>{data.points ? <Space><span>可用 {data.points.available_points} / 冻结 {data.points.frozen_points} / 欠款 {data.points.debt_points}</span><Button icon={<UnorderedListOutlined />} onClick={() => { setPage(1); setLedger({ type: "points", id: data.points!.id }); }}>积分流水</Button></Space> : <p>积分账户缺失</p>}</section>}
      {data.allowed_sections.includes("wallets") && <section><Typography.Title level={5}>钱包</Typography.Title>{data.wallets?.map((row) => <p key={row.id}>{row.wallet_type === "commission" ? "佣金钱包" : "消费钱包"}：可用 ¥{row.available_amount} / 冻结 ¥{row.frozen_amount} / 欠款 ¥{row.debt_amount} <Button icon={<UnorderedListOutlined />} onClick={() => { setPage(1); setLedger({ type: "wallet", id: row.id }); }}>流水</Button></p>)}{!data.wallets?.length && <p>钱包账户缺失</p>}</section>}
      {data.allowed_sections.includes("orders") && <section><Typography.Title level={5}>最近十笔订单</Typography.Title><Table rowKey="id" size="small" scroll={{ x: "max-content" }} pagination={false} dataSource={data.recent_orders ?? []} columns={[
        { title: "订单号", dataIndex: "id" }, { title: "状态", dataIndex: "status" }, { title: "金额", dataIndex: "total_amount" }, { title: "创建时间", render: (_: unknown, row: CustomerOrderSummary) => formatTime(row.created_at) },
      ].map((column) => ({ ...column, onCell: cell, onHeaderCell: cell }))} /></section>}
    </Space>}
    <Drawer open={!!ledger} title={ledger?.type === "points" ? "积分流水" : "钱包流水"} size={800} onClose={() => setLedger(undefined)}>
      <QueryState loading={busy} error={error ? errorMessage(error) : undefined} onRetry={() => { if (ledger?.type === "points") void points.refetch(); else void wallet.refetch(); }} />
      {ledger?.type === "points" ? <Table rowKey="id" scroll={{ x: "max-content" }} dataSource={points.data?.items ?? []} pagination={{ current: page, pageSize: 20, total: points.data?.total, onChange: setPage, showSizeChanger: false }} columns={[
        { title: "类型", dataIndex: "entry_type" }, { title: "可用变化", dataIndex: "available_delta" }, { title: "冻结变化", dataIndex: "frozen_delta" }, { title: "欠款变化", dataIndex: "debt_delta" }, { title: "时间", render: (_: unknown, row: PointsLedgerRead) => formatTime(row.created_at) },
      ].map((column) => ({ ...column, onCell: cell, onHeaderCell: cell }))} /> : <Table rowKey="id" scroll={{ x: "max-content" }} dataSource={wallet.data?.items ?? []} pagination={{ current: page, pageSize: 20, total: wallet.data?.total, onChange: setPage, showSizeChanger: false }} columns={[
        { title: "类型", dataIndex: "entry_type" }, { title: "可用变化", dataIndex: "amount" }, { title: "冻结变化", dataIndex: "frozen_delta" }, { title: "欠款变化", dataIndex: "debt_delta" }, { title: "时间", render: (_: unknown, row: WalletLedgerRead) => formatTime(row.created_at) },
      ].map((column) => ({ ...column, onCell: cell, onHeaderCell: cell }))} />}
    </Drawer>
  </Drawer>;
}
