"use client";

import type { AssetRead, SiteProfileRead } from "@ckcoral/api-client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import type { ChangeEvent, FormEvent } from "react";
import { useState } from "react";

import { SiteBrand } from "@/features/site";
import { errorMessage, isSessionError } from "@/lib/api/http";
import { formatDateTime } from "@/lib/datetime";
import { directEngagementApi } from "./directApi";

export function FeedbackBoardView({ siteProfile }: { siteProfile?: SiteProfileRead }) {
  const client = useQueryClient();
  const [page, setPage] = useState(1);
  const [content, setContent] = useState("");
  const [uploadedImages, setUploadedImages] = useState<AssetRead[]>([]);
  const [uploading, setUploading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [notice, setNotice] = useState<{ kind: "error" | "success"; text: string } | undefined>();

  const listQuery = useQuery({
    queryKey: ["public-feedbacks", page],
    queryFn: () => directEngagementApi.listFeedbacks({ page, page_size: 12 }),
  });

  const eligibilityQuery = useQuery({
    queryKey: ["feedback-eligibility"],
    queryFn: () => directEngagementApi.feedbackEligibility(),
    retry: false,
  });

  const notLoggedIn = isSessionError(eligibilityQuery.error);

  async function handleFileChange(event: ChangeEvent<globalThis.HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (uploadedImages.length >= 6) {
      setNotice({ kind: "error", text: "最多可上傳 6 張反饋附圖" });
      return;
    }
    setUploading(true);
    setNotice(undefined);
    try {
      const asset = await directEngagementApi.uploadFeedbackImage(file);
      setUploadedImages((prev) => [...prev, asset]);
    } catch (caught) {
      setNotice({ kind: "error", text: errorMessage(caught) });
    } finally {
      setUploading(false);
    }
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (content.trim().length < 2) {
      setNotice({ kind: "error", text: "反饋內容不能少於 2 個字符" });
      return;
    }
    setSubmitting(true);
    setNotice(undefined);
    try {
      await directEngagementApi.createFeedback({
        content: content.trim(),
        image_asset_ids: uploadedImages.map((item) => item.id),
      });
      setContent("");
      setUploadedImages([]);
      setPage(1);
      setNotice({ kind: "success", text: "感謝您的反饋，評價已公開發布。" });
      await client.invalidateQueries({ queryKey: ["public-feedbacks"] });
    } catch (caught) {
      setNotice({ kind: "error", text: errorMessage(caught) });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="account-shell">
      <header className="home-header">
        <SiteBrand profile={siteProfile} />
        <nav>
          <Link href="/direct">直購首頁</Link> · <Link href="/direct/orders">我的直購訂單</Link> ·{" "}
          <Link href="/direct/member">會員直購中心</Link>
        </nav>
      </header>

      <section className="shop-container">
        <h1>交易後會員反饋板</h1>

        <div className="shop-panel">
          <h2>發表交易反饋</h2>
          {notLoggedIn ? (
            <p>
              已有已完成交收訂單的會員可登錄後發表反饋。{" "}
              <Link href="/login?next=%2Ffeedback">前往登錄</Link>
            </p>
          ) : eligibilityQuery.data?.can_submit ? (
            <form className="settings-form" onSubmit={(event) => void handleSubmit(event)}>
              <label htmlFor="feedback-content">反饋內容</label>
              <textarea
                id="feedback-content"
                rows={4}
                maxLength={2000}
                required
                placeholder="分享本次當面交收體驗與珊瑚狀態..."
                value={content}
                onChange={(event) => setContent(event.target.value)}
                disabled={submitting}
              />
              <label htmlFor="feedback-image-upload">
                上傳附圖（可選，最多 6 張，支援 JPG/PNG/WebP，單張 5MB 以內）
              </label>
              <input
                id="feedback-image-upload"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                disabled={uploading || submitting || uploadedImages.length >= 6}
                onChange={(event) => void handleFileChange(event)}
              />
              {uploadedImages.length > 0 && (
                <div className="shop-row">
                  {uploadedImages.map((asset) => (
                    <div key={asset.id}>
                      <img
                        src={asset.thumb_url ?? asset.url}
                        alt={asset.original_name}
                        width={72}
                        height={72}
                        style={{ objectFit: "cover", borderRadius: 6 }}
                      />
                      <button
                        type="button"
                        className="secondary-action"
                        onClick={() =>
                          setUploadedImages((prev) => prev.filter((item) => item.id !== asset.id))
                        }
                      >
                        移除
                      </button>
                    </div>
                  ))}
                </div>
              )}
              <button type="submit" className="primary-action" disabled={submitting || uploading}>
                {submitting ? "提交中..." : "發布反饋"}
              </button>
            </form>
          ) : (
            <p>{eligibilityQuery.data?.reason ?? "僅限已有已完成交易訂單的會員發表評價。"}</p>
          )}
          {notice && (
            <p className={notice.kind === "success" ? "form-success" : "form-alert"} role="alert">
              {notice.text}
            </p>
          )}
        </div>

        <div className="shop-panel">
          <h2>最新會員真實反饋</h2>
          {listQuery.error && (
            <p className="form-alert" role="alert">
              載入反饋列表失敗：{errorMessage(listQuery.error)}
            </p>
          )}
          {listQuery.data && listQuery.data.items.length === 0 && <p>暫無公開反饋。</p>}
          {listQuery.data && listQuery.data.items.length > 0 && (
            <>
              <ul className="shop-list">
                {listQuery.data.items.map((item) => (
                  <li key={item.id} className="shop-list-item">
                    <div>
                      <strong>{item.author_name}</strong> · {formatDateTime(item.created_at)}
                    </div>
                    <p style={{ whiteSpace: "pre-wrap" }}>{item.content}</p>
                    {item.images.length > 0 && (
                      <div className="shop-row">
                        {item.images.map((img) => (
                          <a key={img.asset_id} href={img.url} target="_blank" rel="noreferrer">
                            <img
                              src={img.thumb_url ?? img.url}
                              alt="反饋附圖"
                              width={96}
                              height={96}
                              style={{ objectFit: "cover", borderRadius: 6 }}
                            />
                          </a>
                        ))}
                      </div>
                    )}
                    {item.admin_reply && (
                      <div className="form-success">
                        <strong>CK 官方回覆：</strong>
                        {item.admin_reply}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
              <div className="shop-row">
                <button
                  type="button"
                  className="secondary-action"
                  disabled={page <= 1}
                  onClick={() => setPage((prev) => Math.max(1, prev - 1))}
                >
                  上一頁
                </button>
                <span>
                  第 {listQuery.data.page} / {Math.max(1, listQuery.data.total_pages)} 頁
                </span>
                <button
                  type="button"
                  className="secondary-action"
                  disabled={page >= listQuery.data.total_pages}
                  onClick={() => setPage((prev) => prev + 1)}
                >
                  下一頁
                </button>
              </div>
            </>
          )}
        </div>
      </section>
    </main>
  );
}
