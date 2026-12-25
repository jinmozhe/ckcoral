"use client";

import type { DirectProductCardRead, DirectProductDetailRead, SiteProfileRead } from "@ckcoral/api-client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { SiteBrand } from "@/features/site";
import { errorMessage } from "@/lib/api/http";
import { directApi } from "./api";

function newRequestId(): string {
  if (typeof globalThis.crypto !== "undefined" && typeof globalThis.crypto.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }
  return "00000000-0000-4000-8000-000000000000";
}

function isNormalGoods(item: Pick<DirectProductCardRead, "purchase_mode">): boolean {
  return item.purchase_mode === "normal_goods";
}

function formatLineEstimate(unitPrice: string | number, quantity: number): string {
  const cents = Math.round(Number(unitPrice) * 100);
  if (!Number.isFinite(cents)) return String(unitPrice);
  return ((cents * quantity) / 100).toFixed(2);
}

export function DirectShopView({ siteProfile }: { siteProfile?: SiteProfileRead }) {
  const router = useRouter();
  const client = useQueryClient();
  const [page, setPage] = useState(1);
  const [selectedCategoryId, setSelectedCategoryId] = useState<string | undefined>(undefined);
  const [searchDraft, setSearchDraft] = useState("");
  const [search, setSearch] = useState("");
  const [detailId, setDetailId] = useState<string | null>(null);
  const [confirmTarget, setConfirmTarget] = useState<DirectProductCardRead | DirectProductDetailRead | null>(null);
  const [buyQuantity, setBuyQuantity] = useState(1);
  const [buyPending, setBuyPending] = useState(false);
  const [feedback, setFeedback] = useState<{ kind: "error" | "success"; text: string } | undefined>();
  const lock = useRef(false);

  const categoriesQuery = useQuery({
    queryKey: ["direct-categories"],
    queryFn: () => directApi.listCategories(),
  });

  const listQuery = useQuery({
    queryKey: ["direct-products", page, selectedCategoryId ?? "", search],
    queryFn: () =>
      directApi.listProducts({
        page,
        page_size: 15,
        category_id: selectedCategoryId,
        search: search || undefined,
      }),
  });

  const detailQuery = useQuery({
    queryKey: ["direct-product-detail", detailId],
    queryFn: () => directApi.productDetail(detailId!),
    enabled: Boolean(detailId),
  });

  function openConfirm(target: DirectProductCardRead | DirectProductDetailRead) {
    setConfirmTarget(target);
    setBuyQuantity(1);
  }

  async function confirmBuy() {
    if (!confirmTarget || lock.current) return;
    const normal = isNormalGoods(confirmTarget);
    const maxQty = Math.max(1, confirmTarget.available_stock);
    const quantity = normal ? Math.min(Math.max(1, Math.trunc(buyQuantity)), maxQty) : 1;
    if (normal && (!Number.isInteger(buyQuantity) || buyQuantity < 1 || buyQuantity > confirmTarget.available_stock)) {
      setFeedback({ kind: "error", text: `請輸入有效的購買數量（1 至 ${confirmTarget.available_stock} 件）` });
      return;
    }

    lock.current = true;
    setBuyPending(true);
    setFeedback(undefined);
    try {
      const order = await directApi.createOrder({
        product_id: confirmTarget.id,
        quantity,
        request_id: newRequestId(),
      });
      setConfirmTarget(null);
      if (!normal) {
        setDetailId(null);
      }
      setFeedback({
        kind: "success",
        text: `下單成功！單號 ${order.order_no ?? order.id}（共 ${order.quantity ?? quantity} 件），待交易額 HKD ${order.total_amount}（已自動抵扣 ${order.points_used} 積分），請聯繫 CK 客服當面交收。`,
      });
      await Promise.all([
        client.invalidateQueries({ queryKey: ["direct-products"] }),
        client.invalidateQueries({ queryKey: ["direct-product-detail"] }),
      ]);
    } catch (caught) {
      const msg = errorMessage(caught);
      if (msg.includes("登录") || msg.includes("登錄") || msg.includes("401")) {
        router.push(`/login?next=${encodeURIComponent("/direct")}`);
        return;
      }
      setFeedback({ kind: "error", text: msg });
      setConfirmTarget(null);
      // 併發庫存不足或狀態變更時即時刷新商品與詳情庫存
      await Promise.all([
        client.invalidateQueries({ queryKey: ["direct-products"] }),
        client.invalidateQueries({ queryKey: ["direct-product-detail"] }),
      ]);
    } finally {
      lock.current = false;
      setBuyPending(false);
    }
  }

  const confirmNormal = confirmTarget ? isNormalGoods(confirmTarget) : false;

  return (
    <main className="account-shell">
      <header className="home-header">
        <SiteBrand profile={siteProfile} />
        <nav>
          <Link href="/direct">直購首頁</Link> · <Link href="/direct/orders">我的直購訂單</Link> ·{" "}
          <Link href="/direct/member">會員直購中心</Link> · <Link href="/feedback">交易反饋板</Link> ·{" "}
          <Link href="/account">賬號設置</Link>
        </nav>
      </header>

      <section className="shop-container">
        <h1>CK Coral 會員直購商城（HKD）</h1>

        <form
          className="shop-row"
          onSubmit={(event) => {
            event.preventDefault();
            setPage(1);
            setSearch(searchDraft.trim());
          }}
        >
          <input
            type="search"
            placeholder="輸入貨號或商品名稱搜索"
            value={searchDraft}
            onChange={(event) => setSearchDraft(event.target.value)}
          />
          <button type="submit" className="primary-action">
            搜索
          </button>
          {search && (
            <button
              type="button"
              className="secondary-action"
              onClick={() => {
                setSearchDraft("");
                setSearch("");
                setPage(1);
              }}
            >
              清空
            </button>
          )}
        </form>

        {categoriesQuery.data && categoriesQuery.data.length > 0 && (
          <div className="shop-row" style={{ flexWrap: "wrap", gap: 8, marginTop: 12 }}>
            <button
              type="button"
              className={!selectedCategoryId ? "primary-action" : "secondary-action"}
              onClick={() => {
                setSelectedCategoryId(undefined);
                setPage(1);
              }}
            >
              全部分類
            </button>
            {categoriesQuery.data.map((cat) => (
              <button
                key={cat.id}
                type="button"
                className={selectedCategoryId === cat.id ? "primary-action" : "secondary-action"}
                onClick={() => {
                  setSelectedCategoryId(cat.id);
                  setPage(1);
                }}
              >
                {cat.name}
              </button>
            ))}
          </div>
        )}

        {feedback && (
          <div className={feedback.kind === "success" ? "form-success" : "form-alert"} role="alert">
            {feedback.text}{" "}
            {feedback.kind === "success" && <Link href="/direct/orders">查看我的訂單</Link>}
          </div>
        )}

        {listQuery.isPending && <p role="status">正在載入現貨商品...</p>}
        {listQuery.error && (
          <div role="alert" className="form-alert">
            {errorMessage(listQuery.error)}{" "}
            <button type="button" onClick={() => void listQuery.refetch()}>
              重試
            </button>
          </div>
        )}

        {listQuery.data && listQuery.data.items.length === 0 && <p>目前暫無符合條件的在售商品。</p>}

        {listQuery.data && listQuery.data.items.length > 0 && (
          <>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))", gap: 16 }}>
              {listQuery.data.items.map((item) => {
                const normal = isNormalGoods(item);
                const buyLabel = item.can_buy ? "確定購買" : normal ? "暫無庫存" : "已售出";
                return (
                  <article key={item.id} className="shop-panel" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                    <button
                      type="button"
                      style={{ border: "none", padding: 0, background: "transparent", cursor: "pointer", position: "relative" }}
                      onClick={() => setDetailId(item.id)}
                    >
                      {item.thumb_url ? (
                        <img
                          src={item.thumb_url}
                          alt={item.name}
                          style={{ width: "100%", height: 180, objectFit: "cover", borderRadius: 6 }}
                        />
                      ) : (
                        <div style={{ width: "100%", height: 180, background: "#f3f4f6", display: "grid", placeItems: "center", borderRadius: 6 }}>
                          暫無圖片
                        </div>
                      )}
                      {item.has_video && (
                        <span
                          style={{
                            position: "absolute",
                            right: 8,
                            bottom: 8,
                            background: "rgba(0,0,0,0.7)",
                            color: "#fff",
                            padding: "2px 8px",
                            borderRadius: 4,
                            fontSize: 12,
                          }}
                        >
                          ▶ 視頻
                        </span>
                      )}
                    </button>
                    <div>
                      <strong>{item.sn ?? "未編號"}</strong> {item.name}
                    </div>
                    {normal && (
                      <div className="field-hint" style={{ margin: 0 }}>
                        庫存：<strong>{item.available_stock}</strong> 件
                      </div>
                    )}
                    <div className="shop-row" style={{ justifyContent: "space-between", alignItems: "center" }}>
                      <strong>HKD$ {item.price}</strong>
                      <button
                        type="button"
                        className="primary-action"
                        disabled={!item.can_buy || buyPending}
                        onClick={() => openConfirm(item)}
                      >
                        {buyLabel}
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>

            <div className="shop-pagination" style={{ marginTop: 16 }}>
              <button type="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                上一頁
              </button>
              <span>
                第 {page} / {Math.max(1, listQuery.data.total_pages)} 頁（共 {listQuery.data.total} 件）
              </span>
              <button type="button" disabled={page >= listQuery.data.total_pages} onClick={() => setPage(page + 1)}>
                下一頁
              </button>
            </div>
          </>
        )}
      </section>

      {detailId && (
        <div
          role="dialog"
          aria-modal="true"
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(0,0,0,0.7)",
            display: "grid",
            placeItems: "center",
            padding: 16,
            zIndex: 50,
          }}
        >
          <div
            className="shop-panel"
            style={{ maxWidth: 760, width: "100%", maxHeight: "90vh", overflowY: "auto", background: "#fff" }}
          >
            <div className="shop-row" style={{ justifyContent: "space-between", alignItems: "center" }}>
              <h2>{detailQuery.data ? `${detailQuery.data.sn ?? ""} ${detailQuery.data.name}` : "商品詳情"}</h2>
              <button type="button" className="secondary-action" onClick={() => setDetailId(null)}>
                關閉
              </button>
            </div>

            {detailQuery.isPending && <p>正在載入詳情...</p>}
            {detailQuery.error && <p role="alert">{errorMessage(detailQuery.error)}</p>}
            {detailQuery.data && (
              <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                {detailQuery.data.has_video && detailQuery.data.video_url ? (
                  <video
                    src={detailQuery.data.video_url}
                    poster={detailQuery.data.thumb_url ?? undefined}
                    controls
                    style={{ width: "100%", maxHeight: 420, background: "#000" }}
                  />
                ) : detailQuery.data.original_image_url ? (
                  <img
                    src={detailQuery.data.original_image_url}
                    alt={detailQuery.data.name}
                    style={{ width: "100%", maxHeight: 420, objectFit: "contain" }}
                  />
                ) : null}

                <p>
                  貨號：<strong>{detailQuery.data.sn ?? "-"}</strong> · 價格：
                  <strong>HKD$ {detailQuery.data.price}</strong>
                  {isNormalGoods(detailQuery.data) && (
                    <>
                      {" "}
                      · 庫存：<strong>{detailQuery.data.available_stock}</strong> 件
                    </>
                  )}
                </p>

                {detailQuery.data.gallery.map((photo) => (
                  <img key={photo.asset_id} src={photo.url} alt="" style={{ width: "100%", borderRadius: 4 }} />
                ))}

                <div className="shop-row">
                  <button
                    type="button"
                    className="primary-action"
                    disabled={!detailQuery.data.can_buy || buyPending}
                    onClick={() => openConfirm(detailQuery.data)}
                  >
                    {detailQuery.data.can_buy
                      ? "確定購買"
                      : isNormalGoods(detailQuery.data)
                        ? "暫無庫存"
                        : "已售出"}
                  </button>
                  <button type="button" className="secondary-action" onClick={() => setDetailId(null)}>
                    關閉返回
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {confirmTarget && (
        <div
          role="dialog"
          aria-modal="true"
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(0,0,0,0.75)",
            display: "grid",
            placeItems: "center",
            padding: 16,
            zIndex: 60,
          }}
        >
          <div className="shop-panel" style={{ maxWidth: 460, width: "100%", background: "#fff" }}>
            <h3>{confirmNormal ? "填寫購買數量並確認下單" : "確認購買此商品？"}</h3>
            <p>
              貨號：<strong>{confirmTarget.sn ?? "-"}</strong> · {confirmTarget.name}
            </p>
            {confirmNormal ? (
              <>
                <p>
                  單價：<strong>HKD$ {confirmTarget.price}</strong> · 當前可用庫存：
                  <strong>{confirmTarget.available_stock}</strong> 件
                </p>
                <div className="shop-row" style={{ alignItems: "center", gap: 8 }}>
                  <label htmlFor="direct-buy-quantity">購買數量：</label>
                  <button
                    type="button"
                    className="secondary-action"
                    disabled={buyPending || buyQuantity <= 1}
                    onClick={() => setBuyQuantity((prev) => Math.max(1, prev - 1))}
                  >
                    -
                  </button>
                  <input
                    id="direct-buy-quantity"
                    type="number"
                    min={1}
                    max={Math.max(1, confirmTarget.available_stock)}
                    step={1}
                    value={buyQuantity}
                    disabled={buyPending}
                    style={{ width: 88, textAlign: "center" }}
                    onChange={(event) => {
                      const next = Number.parseInt(event.target.value, 10);
                      if (Number.isNaN(next)) {
                        setBuyQuantity(1);
                      } else {
                        setBuyQuantity(Math.min(Math.max(1, next), Math.max(1, confirmTarget.available_stock)));
                      }
                    }}
                  />
                  <button
                    type="button"
                    className="secondary-action"
                    disabled={buyPending || buyQuantity >= confirmTarget.available_stock}
                    onClick={() => setBuyQuantity((prev) => Math.min(confirmTarget.available_stock, prev + 1))}
                  >
                    +
                  </button>
                </div>
                <p>
                  預計原價：<strong>HKD$ {formatLineEstimate(confirmTarget.price, buyQuantity)}</strong>
                  （提交後將自動按會員等級打折並抵扣可用積分）
                </p>
                <p className="form-alert">
                  提示：點擊確認即立即扣減 {buyQuantity} 件庫存並生成待交易訂單，客戶不可自行取消，如需取消請聯繫 CK 客服處理。
                </p>
              </>
            ) : (
              <>
                <p>
                  標價：<strong>HKD$ {confirmTarget.price}</strong>（提交後將自動按會員等級打折並抵扣可用積分）
                </p>
                <p className="form-alert">
                  提示：點擊確認即立即生成待交易訂單並鎖定下架該商品，客戶不可自行取消，如需取消請聯繫 CK 客服處理。
                </p>
              </>
            )}
            <div className="shop-row">
              <button
                type="button"
                className="primary-action"
                disabled={buyPending || (confirmNormal && confirmTarget.available_stock <= 0)}
                onClick={() => void confirmBuy()}
              >
                {buyPending ? "正在提交..." : "確認下單"}
              </button>
              <button
                type="button"
                className="secondary-action"
                disabled={buyPending}
                onClick={() => setConfirmTarget(null)}
              >
                放棄
              </button>
            </div>
          </div>
        </div>
      )}
    </main>
  );
}
