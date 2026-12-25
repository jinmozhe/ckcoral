import { notFound } from "next/navigation";
import { OrderDetailPage } from "@/features/orders";
export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^[0-9a-f-]{36}$/i.test(id)) notFound();
  return <OrderDetailPage id={id} />;
}
