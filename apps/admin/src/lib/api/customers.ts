import type { AddressRead, AddressUpdate, AdminAddressCreate, BatchCompleted, CustomerOverviewRead, PageResultAdminAddressRead, VersionedBatch } from "@ckcoral/api-client";
import { apiRequest } from "./http";

export type AddressRegionFilter = {
  provinceCode?: string;
  cityCode?: string;
  districtCode?: string;
};

export const customersApi = {
  overview: (id: string) => apiRequest<CustomerOverviewRead>(`/api/v1/admin/users/${id}/overview`),
  addresses: (page: number, search: string, userId?: string, region?: AddressRegionFilter) => {
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    if (search) params.set("search", search);
    if (userId) params.set("user_id", userId);
    if (region?.provinceCode) params.set("province_code", region.provinceCode);
    if (region?.cityCode) params.set("city_code", region.cityCode);
    if (region?.districtCode) params.set("district_code", region.districtCode);
    return apiRequest<PageResultAdminAddressRead>(`/api/v1/admin/user-addresses?${params.toString()}`);
  },
  createAddress: (value: AdminAddressCreate) => apiRequest<AddressRead>("/api/v1/admin/user-addresses", { method: "POST", body: JSON.stringify(value) }),
  updateAddress: (id: string, value: AddressUpdate) => apiRequest<AddressRead>(`/api/v1/admin/user-addresses/${id}`, { method: "PUT", body: JSON.stringify(value) }),
  deleteAddresses: (value: VersionedBatch) => apiRequest<BatchCompleted>("/api/v1/admin/user-addresses/delete/batch", { method: "POST", body: JSON.stringify(value) }),
};
