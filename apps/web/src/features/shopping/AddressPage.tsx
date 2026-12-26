"use client";

import type { AddressInput, AddressRead } from "@ckcoral/api-client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { areaList } from "@vant/area-data";
import { useRef, useState } from "react";
import { ShopFrame, ShopState } from "@/components/ShopFrame";
import { shopApi } from "@/lib/api/commerce";
import { errorMessage } from "@/lib/api/http";

function AddressEditor({ target, done, cancel }: { target: AddressRead | null; done: () => void; cancel: () => void }) {
  const [province, setProvince] = useState(target?.province_code ?? "");
  const [city, setCity] = useState(target?.city_code ?? "");
  const [district, setDistrict] = useState(target?.district_code ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);
  const cities = Object.entries(areaList.city_list).filter(([code]) => code.slice(0, 2) === province.slice(0, 2));
  const districts = Object.entries(areaList.county_list).filter(([code]) => code.slice(0, 4) === city.slice(0, 4));
  return <form className="shop-panel settings-form" onSubmit={async (event) => {
    event.preventDefault();
    if (lock.current) return;
    const form = new FormData(event.currentTarget);
    const provinceName = province ? (areaList.province_list[province] ?? "") : "";
    const cityName = city ? (areaList.city_list[city] ?? "") : "";
    const districtName = district ? (areaList.county_list[district] ?? "") : "";
    if (
      (province && !provinceName)
      || (city && (!province || !cityName))
      || (district && (!city || !districtName))
    ) {
      setError("所选省市区层级不完整，请重新选择或留空下级区域");
      return;
    }
    const input: AddressInput = {
      receiver_name: String(form.get("receiver_name")), mobile: String(form.get("mobile")),
      province_code: province, city_code: city, district_code: district,
      province: provinceName, city: cityName, district: districtName,
      street_address: String(form.get("street_address")), is_default: form.get("is_default") === "on",
    };
    lock.current = true; setBusy(true); setError("");
    try { if (target) await shopApi.updateAddress(target.id, { ...input, revision: target.revision }); else await shopApi.addAddress(input); done(); }
    catch (caught) { setError(errorMessage(caught)); }
    finally { lock.current = false; setBusy(false); }
  }}>
    <h2>{target ? "编辑收货地址" : "新增收货地址"}</h2>
    {error && <p role="alert">{error}</p>}
    <label htmlFor="receiver">收件人</label><input id="receiver" name="receiver_name" required maxLength={100} defaultValue={target?.receiver_name} disabled={busy} />
    <label htmlFor="mobile">联系电话</label><input id="mobile" name="mobile" required pattern="\+?[0-9]{6,20}" defaultValue={target?.mobile} disabled={busy} />
    <label htmlFor="province">省份（可选）</label><select id="province" value={province} disabled={busy} onChange={(event) => { setProvince(event.target.value); setCity(""); setDistrict(""); }}><option value="">不选</option>{Object.entries(areaList.province_list).map(([code, name]) => <option key={code} value={code}>{name}</option>)}</select>
    <label htmlFor="city">城市（可选）</label><select id="city" value={city} disabled={busy || !province} onChange={(event) => { setCity(event.target.value); setDistrict(""); }}><option value="">不选</option>{cities.map(([code, name]) => <option key={code} value={code}>{name}</option>)}</select>
    <label htmlFor="district">区县（可选）</label><select id="district" value={district} disabled={busy || !city} onChange={(event) => setDistrict(event.target.value)}><option value="">不选</option>{districts.map(([code, name]) => <option key={code} value={code}>{name}</option>)}</select>
    <label htmlFor="street">详细地址</label><input id="street" name="street_address" required maxLength={300} defaultValue={target?.street_address} disabled={busy} />
    <label><input type="checkbox" name="is_default" defaultChecked={target?.is_default} disabled={busy} />设为默认地址</label>
    <div className="shop-row"><button className="primary-action" disabled={busy}>保存地址</button><button type="button" disabled={busy} onClick={cancel}>取消</button></div>
  </form>;
}

export function AddressPage() {
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["addresses"], queryFn: shopApi.addresses });
  const [edit, setEdit] = useState<{ target: AddressRead | null }>();
  const [remove, setRemove] = useState<AddressRead>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);
  return <ShopFrame title="收货地址">
    <ShopState pending={query.isPending} error={query.error} retry={() => void query.refetch()} />
    {error && <p role="alert">{error}</p>}
    {!edit && <button className="primary-action" disabled={busy || !query.data || query.data.length >= 20} onClick={() => setEdit({ target: null })}>新增地址</button>}
    {edit && <AddressEditor target={edit.target} cancel={() => setEdit(undefined)} done={() => { setEdit(undefined); void client.invalidateQueries({ queryKey: ["addresses"] }); }} />}
    {query.data?.map((item) => <div className="shop-panel" key={item.id}><h2>{item.receiver_name} · {item.mobile}{item.is_default ? " · 默认" : ""}</h2><p>{[item.province, item.city, item.district, item.street_address].filter(Boolean).join(" ")}</p><div className="shop-row"><button disabled={busy || !!edit} onClick={() => setEdit({ target: item })}>编辑</button><button disabled={busy || !!edit} onClick={() => setRemove(item)}>删除</button></div></div>)}
    {query.data?.length === 0 && <p className="shop-panel">暂无地址，请先添加收货地址。</p>}
    {remove && <div className="form-alert" role="alert">确定删除 {remove.receiver_name} 的地址？历史订单地址不受影响。<button disabled={busy} onClick={async () => {
      if (lock.current) return; lock.current = true; setBusy(true); setError("");
      try { await shopApi.removeAddress(remove.id, remove.revision); setRemove(undefined); await query.refetch(); }
      catch (caught) { setError(errorMessage(caught)); }
      finally { lock.current = false; setBusy(false); }
    }}>确定</button><button disabled={busy} onClick={() => setRemove(undefined)}>取消</button></div>}
  </ShopFrame>;
}
