import { useRef, useState } from 'react'
import Taro, { useDidHide, useDidShow } from '@tarojs/taro'
import { Swiper, SwiperItem, View } from '@tarojs/components'
import { useQuery } from '@tanstack/react-query'
import type { PublicAdRead, ResponseModelPublicAdCategoryRead, ResponseModelPublicContentBlockRead } from '@ckcoral/api-client'
import { QueryState } from '@/components/QueryState'
import { ProductImage } from '@/components/ProductImage'
import { getPublic } from '@/lib/api'
import { privateRequest, useSession } from '@/lib/session'
import { authTabPaths, safeAuthTarget } from '@/lib/auth-target'
import { openCatalogTab } from '@/lib/catalog-navigation'
import './content.scss'

async function openContentTarget(target: string) {
  if (/^https:\/\/[^\\\s]+$/i.test(target)) {
    const result = await Taro.showModal({ title: '打开外部内容', content: '小程序内无法直接打开此网页。是否复制链接后在浏览器查看？', confirmText: '复制链接' })
    if (result.confirm) await Taro.setClipboardData({ data: target })
    return
  }
  const [path, raw = ''] = target.split('?')
  if (path === '/pages/category/index') {
    const fields = raw ? raw.split('&').map((part) => part.split('=')) : []
    if (fields.some(([key, value, extra]) => key !== 'category_id' || !value || extra !== undefined) || fields.length > 1) throw new Error('分类链接参数无效')
    await openCatalogTab(fields[0] ? decodeURIComponent(fields[0][1]) : undefined)
    return
  }
  const publicPages = ['/subpackages/account/auth/index', '/subpackages/account/privacy/index', '/subpackages/service/help/index']
  if (!safeAuthTarget(target) && !publicPages.includes(target)) throw new Error('此内容链接不在允许的页面范围内')
  if (authTabPaths.has(path)) await Taro.switchTab({ url: path })
  else await Taro.navigateTo({ url: target })
}

export function StoreContent({ placement }: { placement: 'home' | 'mine' }) {
  const session = useSession()
  const [visible, setVisible] = useState(true)
  const [error, setError] = useState('')
  const navigating = useRef(false)
  useDidShow(() => setVisible(true))
  useDidHide(() => setVisible(false))
  const ads = useQuery({
    queryKey: ['content', 'ads', placement, session.epoch, !!session.user],
    queryFn: ({ signal }) => session.user
      ? privateRequest<ResponseModelPublicAdCategoryRead>(`/ads/categories/${placement}`, { signal })
      : getPublic<ResponseModelPublicAdCategoryRead>(`/ads/categories/${placement}`, signal),
    enabled: visible && !session.busy,
  })
  const block = useQuery({
    queryKey: ['content', 'block', placement],
    queryFn: ({ signal }) => getPublic<ResponseModelPublicContentBlockRead>(`/blocks/${placement}_notice`, signal),
    enabled: visible,
  })
  const items = ads.data?.items ?? []
  async function open(target: string) {
    if (navigating.current) return
    navigating.current = true; setError('')
    try { await openContentTarget(target) }
    catch (caught) { setError(caught instanceof Error ? caught.message : '内容打开失败，请重试') }
    finally { navigating.current = false }
  }
  function adTarget(ad: PublicAdRead) {
    if (ad.link_type === 'product' && ad.target_product_id) return `/subpackages/catalog/detail/index?id=${ad.target_product_id}`
    if (ad.link_type === 'category' && ad.target_category_id) return `/pages/category/index?category_id=${ad.target_category_id}`
    return ad.link_type === 'miniapp_page' ? ad.link_value : null
  }
  function card(ad: PublicAdRead) {
    const target = adTarget(ad)
    return <View className='store-content-ad' style={{ backgroundColor: ad.bg_color ?? undefined }} onClick={target ? () => { void open(target) } : undefined}>
      <ProductImage url={ad.image_url} mode='aspectFit' style={{ height: '100%' }} />
      {ad.subtitle && <View className='store-content-caption'>{ad.subtitle}</View>}
    </View>
  }
  return <View className='store-content'>
    {(ads.isPending || block.isPending) && <QueryState title='正在加载商城活动' />}
    {(ads.isError || block.isError) && <QueryState title='商城活动加载失败' error={ads.error ?? block.error} retry={() => { void ads.refetch(); void block.refetch() }} />}
    {!ads.isError && !!items.length && (ads.data?.layout_type === 'carousel'
      ? <Swiper className='store-content-carousel' indicatorDots circular autoplay={visible && items.length > 1}>{items.map((ad) => <SwiperItem key={ad.id}>{card(ad)}</SwiperItem>)}</Swiper>
      : <View className={`store-content-${ads.data?.layout_type}`}>{items.map((ad) => <View key={ad.id}>{card(ad)}</View>)}</View>)}
    {!block.isError && block.data?.exists && <View className='store-content-block'>
      <mp-html content={(block.data.content_html ?? '').replace(/<a href=/g, '<a data-target=')} domain={__ASSET_BASE_URL__} selectable copy-link={false} use-anchor={false}
        onLinktap={(event) => { const target = event.detail['data-target']; if (target) void open(target) }} />
    </View>}
    {error && <View className='note' role='alert'>{error}</View>}
  </View>
}
