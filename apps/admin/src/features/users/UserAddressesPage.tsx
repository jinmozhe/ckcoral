import { useRef, useState } from "react";
import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import type { AdminAddressCreate, AdminAddressRead, VersionedTarget } from "@ckcoral/api-client";
import { App, Alert, Button, Cascader, Checkbox, Form, Input, Modal, Select, Space } from "antd";
import { areaList } from "@vant/area-data";
import { DeleteOutlined, EditOutlined, PlusOutlined } from "@ant-design/icons";
import { PageFrame } from "@/components/PageFrame";
import { ResourceTable } from "@/components/ResourceTable";
import { StandardConfirmModal } from "@/components/StandardConfirmModal";
import { canAccess, useCurrentAdmin } from "@/features/auth";
import { customersApi } from "@/lib/api/customers";
import { adminApi } from "@/lib/api/admin";
import { errorMessage } from "@/lib/api/http";
import { formatPhoneDisplay, formatPhoneWithSpace } from "@/lib/phone";

const HK_PROVINCE_CODE = "810000";

const regions = Object.entries(areaList.province_list)
  .sort(([codeA], [codeB]) => (codeA === HK_PROVINCE_CODE ? -1 : codeB === HK_PROVINCE_CODE ? 1 : 0))
  .map(([value, label]) => ({
    value, label,
    children: Object.entries(areaList.city_list).filter(([city]) => city.slice(0, 2) === value.slice(0, 2)).map(([city, cityName]) => ({
      value: city, label: cityName,
      children: Object.entries(areaList.county_list).filter(([district]) => district.slice(0, 4) === city.slice(0, 4)).map(([district, districtName]) => ({ value: district, label: districtName })),
    })),
  }));
type AddressForm = AdminAddressCreate & { region?: string[] };

export default function UserAddressesPage() {
  const current = useCurrentAdmin();
  const { message } = App.useApp();
  const client = useQueryClient();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [regionFilter, setRegionFilter] = useState<string[]>([]);
  const [selection, setSelection] = useState<AdminAddressRead[]>([]);
  const [targets, setTargets] = useState<VersionedTarget[]>();
  const [editing, setEditing] = useState<AdminAddressRead | "new">();
  const [userSearch, setUserSearch] = useState("");
  const [form] = Form.useForm<AddressForm>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);
  const skipFilterDefaultOnOpen = useRef(false);
  const skipFormDefaultOnOpen = useRef(false);
  const canRead = canAccess(current, "user-addresses:read");
  const canCreate = canAccess(current, "user-addresses:create") && canAccess(current, "users:read");
  const canUpdate = canAccess(current, "user-addresses:update");
  const canDelete = canAccess(current, "user-addresses:delete");
  const [filterProvinceCode, filterCityCode, filterDistrictCode] = regionFilter;
  const query = useQuery({
    queryKey: ["user-addresses", page, search, filterProvinceCode ?? "", filterCityCode ?? "", filterDistrictCode ?? ""],
    queryFn: () => customersApi.addresses(page, search, undefined, {
      provinceCode: filterProvinceCode,
      cityCode: filterCityCode,
      districtCode: filterDistrictCode,
    }),
    placeholderData: keepPreviousData,
    enabled: canRead,
  });
  const users = useQuery({ queryKey: ["address-owner-options", userSearch], queryFn: () => adminApi.users({ page: 1, search: userSearch || undefined, lifecycle: "all" }), enabled: editing === "new" && canCreate && userSearch.trim().length >= 2 });
  function edit(value: AdminAddressRead | "new") {
    setError(""); setEditing(value); form.resetFields();
    skipFormDefaultOnOpen.current = false;
    if (value !== "new") {
      const region = [value.province_code, value.city_code, value.district_code].filter(
        (code): code is string => Boolean(code),
      );
      form.setFieldsValue({ ...value, region });
    }
  }
  async function save() {
    if (lock.current || !editing) return;
    lock.current = true; setBusy(true); setError("");
    try {
      const values = await form.validateFields();
      const { user_id, region = [], ...fields } = values;
      const [provinceCode = "", cityCode = "", districtCode = ""] = region;
      const province = provinceCode ? (areaList.province_list[provinceCode] ?? "") : "";
      const city = cityCode ? (areaList.city_list[cityCode] ?? "") : "";
      const district = districtCode ? (areaList.county_list[districtCode] ?? "") : "";
      if (
        (provinceCode && !province)
        || (cityCode && (!provinceCode || !city))
        || (districtCode && (!cityCode || !district))
      ) {
        throw new Error("所选行政区无效；历史行政区已变化时请重新选择或清空");
      }
      const address = {
        ...fields,
        province_code: provinceCode,
        city_code: cityCode,
        district_code: districtCode,
        province,
        city,
        district,
      };
      if (editing === "new") await customersApi.createAddress({ ...address, user_id });
      else await customersApi.updateAddress(editing.id, { ...address, revision: editing.revision });
      setEditing(undefined); message.success("收货地址已保存");
      await client.invalidateQueries({ queryKey: ["user-addresses"] });
    } catch (caught) { setError(errorMessage(caught)); }
    finally { lock.current = false; setBusy(false); }
  }
  return <PageFrame title="收货地址" description="平台客服协助维护用户地址，修改与删除均保留历史订单地址快照。">
    {!canRead ? <Alert type="warning" title="没有地址读取权限" /> : <ResourceTable<AdminAddressRead> title="收货地址列表" rows={query.data?.items ?? []} loading={query.isLoading} fetching={query.isFetching} error={query.error} retry={() => query.refetch()} page={page} total={query.data?.total} onPage={(value) => { setPage(value); setSelection([]); }}
      selection={canDelete ? { keys: selection.map((row) => row.id), onChange: (_, rows) => setSelection(rows), disabled: busy } : undefined}
      toolbar={[
        <Input.Search key="search" placeholder="账号、昵称、手机号或收件人" allowClear onSearch={(value) => { setSearch(value.trim()); setPage(1); setSelection([]); }} />,
        <Cascader
          key="region-filter"
          options={regions}
          value={regionFilter}
          placeholder="按省 / 市 / 区筛选"
          expandTrigger="hover"
          changeOnSelect
          allowClear
          showSearch
          style={{ minWidth: 220 }}
          onOpenChange={(open) => {
            if (!open) {
              skipFilterDefaultOnOpen.current = false;
              return;
            }
            if (skipFilterDefaultOnOpen.current) {
              skipFilterDefaultOnOpen.current = false;
              return;
            }
            if (regionFilter.length === 0) {
              setRegionFilter([HK_PROVINCE_CODE]);
              setPage(1);
              setSelection([]);
            }
          }}
          onChange={(value) => {
            const next = Array.isArray(value) ? value.map(String) : [];
            if (next.length === 0) {
              skipFilterDefaultOnOpen.current = true;
            }
            setRegionFilter(next);
            setPage(1);
            setSelection([]);
          }}
        />,
        canCreate && <Button key="new" type="primary" icon={<PlusOutlined />} onClick={() => edit("new")}>新增地址</Button>,
        canDelete && <Button key="delete" danger icon={<DeleteOutlined />} disabled={!selection.length || busy} onClick={() => setTargets(selection.map(({ id, revision }) => ({ id, revision })))}>批量删除</Button>,
      ]}
      columns={[
        { title: "所属用户", render: (_, row) => `${row.display_name || row.username}（${formatPhoneDisplay(row.user_phone_e164, row.username)}）` },
        { title: "收件人", dataIndex: "receiver_name" },
        { title: "联系电话", dataIndex: "mobile", render: (_, row) => formatPhoneWithSpace(row.mobile, "-") },
        { title: "收货地址", ellipsis: true, render: (_, row) => [row.province, row.city, row.district, row.street_address].filter(Boolean).join("") },
        { title: "默认", render: (_, row) => row.is_default ? "是" : "否" },
        { title: "操作", width: "1%", render: (_, row) => <Space>{canUpdate && <Button type="link" icon={<EditOutlined />} onClick={() => edit(row)}>编辑</Button>}{canDelete && <Button type="link" danger icon={<DeleteOutlined />} onClick={() => setTargets([{ id: row.id, revision: row.revision }])}>删除</Button>}</Space> },
      ]} />}
    <Modal open={!!editing} title={editing === "new" ? "新增收货地址" : "编辑收货地址"} onOk={() => void save()} onCancel={() => { if (!lock.current) setEditing(undefined); }} confirmLoading={busy} closable={!busy} keyboard={!busy} mask={{ closable: !busy }} cancelButtonProps={{ disabled: busy }} destroyOnHidden>
      {error && <Alert type="error" title={error} />}
      <Form form={form} layout="vertical" disabled={busy} initialValues={{ is_default: false }}>
        {editing === "new" && <Form.Item name="user_id" label="所属用户" rules={[{ required: true }]}><Select showSearch={{ filterOption: false, onSearch: setUserSearch }} placeholder="输入至少两个字符，按手机号或账号查询" loading={users.isFetching} options={users.data?.items.map((user) => ({ value: user.id, label: `${user.display_name || user.username} · ${formatPhoneDisplay(user.phone_e164, user.username)}` }))} /></Form.Item>}
        {users.error && <Alert type="error" title={errorMessage(users.error)} />}
        <Form.Item name="receiver_name" label="收件人" rules={[{ required: true, whitespace: true }]}><Input maxLength={100} /></Form.Item>
        <Form.Item name="mobile" label="联系电话" rules={[{ required: true }, { pattern: /^\+?[0-9]{6,20}$/, message: "请输入有效联系电话" }]}><Input maxLength={21} /></Form.Item>
        <Form.Item name="region" label="省市区（可选）">
          <Cascader
            options={regions}
            placeholder="可按需选择省/市/区，简略地址可留空"
            expandTrigger="hover"
            showSearch
            changeOnSelect
            allowClear
            onOpenChange={(open) => {
              if (!open) {
                skipFormDefaultOnOpen.current = false;
                return;
              }
              if (skipFormDefaultOnOpen.current) {
                skipFormDefaultOnOpen.current = false;
                return;
              }
              const currentRegion = form.getFieldValue("region");
              if (!Array.isArray(currentRegion) || currentRegion.length === 0) {
                form.setFieldValue("region", [HK_PROVINCE_CODE]);
              }
            }}
            onChange={(value) => {
              if (!Array.isArray(value) || value.length === 0) {
                skipFormDefaultOnOpen.current = true;
              }
            }}
          />
        </Form.Item>
        <Form.Item name="street_address" label="详细地址" rules={[{ required: true, whitespace: true }]}><Input maxLength={300} /></Form.Item>
        <Form.Item name="is_default" valuePropName="checked"><Checkbox>设为默认收货地址</Checkbox></Form.Item>
      </Form>
    </Modal>
    <StandardConfirmModal open={!!targets} title="永久删除收货地址" description={`确定删除所选 ${targets?.length ?? 0} 条地址？无法恢复；历史订单快照保留。删除默认地址后会指定剩余地址作为默认地址。`} loading={busy} onCancel={() => setTargets(undefined)} onConfirm={async () => {
      if (lock.current || !targets) return;
      lock.current = true; setBusy(true);
      try { await customersApi.deleteAddresses({ targets }); setTargets(undefined); setSelection([]); await query.refetch(); message.success("地址已删除"); }
      finally { lock.current = false; setBusy(false); }
    }} />
  </PageFrame>;
}
