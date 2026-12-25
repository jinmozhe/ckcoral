import { useRef, useState } from "react";
import type { ProductRead } from "@ckcoral/api-client";
import { useQueries } from "@tanstack/react-query";
import { Alert, Button, Modal, Space } from "antd";
import { DeleteOutlined } from "@ant-design/icons";
import { StandardConfirmModal } from "@/components/StandardConfirmModal";
import { commerceApi } from "@/lib/api/commerce";
import { errorMessage } from "@/lib/api/http";

export function ProductDeleteModal({ products, close, done }: { products: ProductRead[]; close: () => void; done: () => Promise<unknown> }) {
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  const checks = useQueries({ queries: products.map((product) => ({ queryKey: ["product-delete-check", product.id, product.revision], queryFn: () => commerceApi.productDeleteCheck(product.id), staleTime: 0 })) });
  const ready = products.length > 0 && products.length <= 100 && checks.every((query, index) => query.isSuccess && !query.isFetching && query.data.deletable && query.data.revision === products[index]?.revision);
  return <>
    <Modal open={!confirm} title="商品删除预检" onCancel={close} footer={<Space><Button onClick={close}>取消</Button><Button danger icon={<DeleteOutlined />} disabled={!ready} onClick={() => setConfirm(true)}>确认删除范围</Button></Space>}>
      <p>仅能删除非在售、零库存且无业务引用的商品。订单、库存历史及资金记录保留，素材文件保留。</p>
      {checks.map((query, index) => <div key={products[index]?.id}><strong>{products[index]?.name}</strong>
        {query.isPending && <p>正在检查引用</p>}
        {query.error && <Alert type="error" title={errorMessage(query.error)} action={<Button onClick={() => void query.refetch()}>重试</Button>} />}
        {query.data && <>{query.data.revision !== products[index]?.revision && <p>商品已变更，请关闭窗口并刷新列表后重新选择。</p>}{query.data.blockers.map((blocker) => <p key={blocker.code}>{blocker.message}（{blocker.count} 条）</p>)}{query.data.deletable && <p>当前检查允许删除；提交时再次核对版本与引用。</p>}</>}
      </div>)}
    </Modal>
    <StandardConfirmModal open={confirm} title="永久删除商品" description={`永久删除已预检的 ${products.length} 个商品及其规格、图片绑定和空库存账户，无法恢复。素材文件和所有业务历史保留。`} loading={busy} onCancel={() => setConfirm(false)} onConfirm={async () => {
      if (lock.current) return;
      lock.current = true; setBusy(true);
      try { await commerceApi.deleteProducts({ targets: products.map(({ id, revision }) => ({ id, revision })) }); await done(); close(); }
      finally { lock.current = false; setBusy(false); }
    }} />
  </>;
}
