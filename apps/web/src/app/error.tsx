"use client";

export default function Error({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <main className="page-shell">
      <section className="status-panel" role="alert">
        <h1>页面暂时无法加载</h1>
        <p>商城服务未能返回当前信息，请稍后重试。</p>
        <button className="status-action" type="button" onClick={() => reset()}>重新加载</button>
      </section>
    </main>
  );
}
