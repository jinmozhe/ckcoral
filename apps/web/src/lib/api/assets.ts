"use client";

import type { ConsumerAvatarAssetRead, UploadScene } from "@ckcoral/api-client";

import { webRequest } from "./http";

export function uploadAsset(
  file: globalThis.File,
  scene: UploadScene = "avatar",
  signal?: globalThis.AbortSignal,
): Promise<ConsumerAvatarAssetRead> {
  if (scene !== "avatar") return Promise.reject(new Error("消费者网页仅支持上传本人头像"));
  const body = new FormData();
  body.set("file", file);
  return webRequest<ConsumerAvatarAssetRead>("/api/v1/users/me/avatar-assets", { method: "POST", body }, true, signal);
}

export const assetApi = { upload: uploadAsset };
