import { useState } from "react";
import { Descriptions, Drawer, Space, Tag, Typography, Button } from "antd";
import { EyeOutlined } from "@ant-design/icons";
import type { DurableTaskRead } from "@ckcoral/api-client";
import { formatDateTime } from "@ckcoral/datetime";
import { CommerceList } from "@/components/CommerceList";
import { PageFrame } from "@/components/PageFrame";
import { commerceApi } from "@/lib/api/commerce";

export default function DurableTasksPage() {
  const [selectedTask, setSelectedTask] = useState<DurableTaskRead | null>(null);

  const taskStatusColorMap: Record<string, string> = {
    succeeded: "success",
    attention: "error",
    running: "processing",
  };

  return (
    <PageFrame
      title="异步任务诊断"
      description="只读监控系统持久化异步任务执行状态、重试次数、完成时间及脱敏故障摘要；定位处理卡点与异常。"
    >
      <CommerceList<DurableTaskRead>
        resource="durable-tasks"
        title="异步任务"
        rowKey="id"
        load={commerceApi.durableTasks}
        fields={[
          {
            name: "status",
            label: "任务状态",
            options: [
              { label: "待执行 (pending)", value: "pending" },
              { label: "执行中 (running)", value: "running" },
              { label: "已完成 (succeeded)", value: "succeeded" },
              { label: "需注意 (attention)", value: "attention" },
            ],
          },
          { name: "task_type", label: "任务类型" },
          { name: "business_key", label: "业务键" },
        ]}
        columns={[
          {
            title: "任务类型",
            dataIndex: "task_type",
            render: (type) => (
              <Tag color="geekblue" style={{ fontFamily: "monospace" }}>
                {String(type)}
              </Tag>
            ),
          },
          {
            title: "业务键",
            dataIndex: "business_key",
            ellipsis: true,
            render: (key) => (
              <Typography.Text copyable ellipsis style={{ maxWidth: 220 }}>
                {String(key)}
              </Typography.Text>
            ),
          },
          {
            title: "任务状态",
            dataIndex: "status",
            render: (s) => {
              const map: Record<string, { color: string; label: string }> = {
                pending: { color: "default", label: "待执行" },
                running: { color: "processing", label: "执行中" },
                succeeded: { color: "success", label: "已成功" },
                attention: { color: "error", label: "需注意" },
              };
              const item = map[String(s ?? "")] ?? { color: "default", label: String(s ?? "") };
              return <Tag color={item.color}>{item.label}</Tag>;
            },
          },
          {
            title: "执行/失败/上限",
            render: (_, record) => (
              <Space size="small">
                <span>{record.attempt_count} 次尝试</span>
                <span>/</span>
                <Typography.Text type={record.failure_count > 0 ? "danger" : "secondary"}>
                  {record.failure_count} 失败
                </Typography.Text>
                <span style={{ color: "#999" }}>(上限 {record.max_failures})</span>
              </Space>
            ),
          },
          {
            title: "可用时间",
            dataIndex: "available_at",
            render: (_, row) => formatDateTime(row.available_at),
          },
          {
            title: "完成时间",
            dataIndex: "completed_at",
            render: (_, row) =>
              row.completed_at ? formatDateTime(row.completed_at) : <span style={{ color: "#bfbfbf" }}>未完成</span>,
          },
          {
            title: "最近错误代码",
            dataIndex: "last_error_code",
            ellipsis: true,
            render: (v) => (v ? <Tag color="volcano">{v}</Tag> : "-"),
          },
          {
            title: "错误摘要",
            dataIndex: "last_error_summary",
            ellipsis: true,
            render: (v) =>
              v ? (
                <Typography.Text type="danger" ellipsis style={{ maxWidth: 180 }}>
                  {v}
                </Typography.Text>
              ) : (
                "-"
              ),
          },
          {
            title: "操作",
            key: "action",
            render: (_, record) => (
              <Button
                type="link"
                size="small"
                icon={<EyeOutlined />}
                onClick={() => setSelectedTask(record)}
              >
                诊断详情
              </Button>
            ),
          },
        ]}
      />

      <Drawer
        title="异步任务诊断详情"
        placement="right"
        size={600}
        open={selectedTask !== null}
        onClose={() => setSelectedTask(null)}
      >
        {selectedTask && (
          <Descriptions column={1} bordered size="small" items={[
            { key: "id", label: "任务标识", children: <Typography.Text copyable>{selectedTask.id}</Typography.Text> },
            { key: "task_type", label: "任务类型", children: <Tag color="geekblue">{selectedTask.task_type}</Tag> },
            { key: "business_key", label: "业务键", children: <Typography.Text copyable>{selectedTask.business_key}</Typography.Text> },
            {
              key: "status", label: "执行状态",
              children: <Tag color={taskStatusColorMap[selectedTask.status] ?? "default"}>{selectedTask.status}</Tag>,
            },
            { key: "revision", label: "状态版本 (revision)", children: selectedTask.revision },
            { key: "attempt_count", label: "尝试次数", children: selectedTask.attempt_count },
            {
              key: "failure_count", label: "失败次数",
              children: <Typography.Text type={selectedTask.failure_count > 0 ? "danger" : undefined}>{selectedTask.failure_count}</Typography.Text>,
            },
            { key: "max_failures", label: "最大重试失败上限", children: selectedTask.max_failures },
            { key: "available_at", label: "就绪可用时间", children: formatDateTime(selectedTask.available_at) },
            {
              key: "completed_at",
              label: "完成时间",
              children: formatDateTime(selectedTask.completed_at, { emptyText: "尚未完成" }),
            },
            { key: "created_at", label: "创建时间", children: formatDateTime(selectedTask.created_at) },
            { key: "updated_at", label: "最近更新时间", children: formatDateTime(selectedTask.updated_at) },
            {
              key: "last_error_code", label: "最近错误代码",
              children: selectedTask.last_error_code ? <Tag color="volcano">{selectedTask.last_error_code}</Tag> : "无",
            },
            {
              key: "last_error_summary", label: "脱敏错误摘要",
              children: selectedTask.last_error_summary ? (
                <Typography.Paragraph type="danger" copyable>{selectedTask.last_error_summary}</Typography.Paragraph>
              ) : "无异常记录",
            },
          ]} />
        )}
      </Drawer>
    </PageFrame>
  );
}
