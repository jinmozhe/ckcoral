import type { AddressRead, AddressUpdate, AdminAddressCreate, BatchCompleted, CustomerOverviewRead, PageResultAdminAddressRead, VersionedBatch } from "@ckcoral/api-client";
import { apiRequest } from "./http";

export const customersApi = {
  overview: (id: string) => apiRequest<CustomerOverviewRead>(`/api/v1/admin/users/${id}/overview`),
  addresses: (page: number, search: string, userId?: string) => apiRequest<PageResultAdminAddressRead>(`/api/v1/admin/user-addresses?page=${page}&page_size=20&search=${encodeURIComponent(search)}${userId ? `&user_id=${userId}` : ""}`),
  createAddress: (value: AdminAddressCreate) => apiRequest<AddressRead>("/api/v1/admin/user-addresses", { method: "POST", body: JSON.stringify(value) }),
  updateAddress: (id: string, value: AddressUpdate) => apiRequest<AddressRead>(`/api/v1/admin/user-addresses/${id}`, { method: "PUT", body: JSON.stringify(value) }),
  deleteAddresses: (value: VersionedBatch) => apiRequest<BatchCompleted>("/api/v1/admin/user-addresses/delete/batch", { method: "POST", body: JSON.stringify(value) }),
};
