import { useEffect, useState } from 'react'
import Taro, { useDidHide, useDidShow, usePullDownRefresh } from '@tarojs/taro'
import { Image, Input, Text, View } from '@tarojs/components'
import { useQuery } from '@tanstack/react-query'
import type { ResponseModelListCategoryRead, ResponseModelListPublicProductRead } from '@ckcoral/api-client'
import { getPublic } from '@/lib/api'
import { queryClient } from '@/lib/query'
import { priceLabel } from '@/lib/money'
import { QueryState } from '@/components/QueryState'
import { Button } from '@/components/Button'
import { ProductImage } from '@/components/ProductImage'
import { assetUrl } from '@/platform/media'
import { StoreContent } from '@/features/content'
import { openCatalogTab } from '@/lib/catalog-navigation'
import { CategoryPage } from './CategoryPage'
import { openCategoryTab } from './navigation'

function CategoryIcon({
  url,
  className = 'category-icon',
  fallbackText,
}: {
  url?: string | null
  className?: string
  fallbackText?: string
}) {
  const [failed, setFailed] = useState(false)
  useEffect(() => { setFailed(false) }, [url])
  if (!url || failed) {
    return fallbackText ? <View className='home-category-fallback'>{fallbackText.slice(0, 1)}</View> : null
  }
  let source: string
  try {
    source = assetUrl(url)
  } catch {
    return fallbackText ? <View className='home-category-fallback'>{fallbackText.slice(0, 1)}</View> : <Text className='muted'>图标来源无效</Text>
  }
  return <Image className={className} src={source} mode='aspectFit' onError={() => setFailed(true)} />
}

function ProductPage({ visible }: { visible: boolean }) {
  const query = useQuery({
    queryKey: ['catalog', 'home-recommendations'],
    queryFn: ({ signal }) => getPublic<ResponseModelListPublicProductRead>('/products/recommended', signal),
    enabled: visible,
    gcTime: 0,
  })
  const data = query.data
  return <View>
    {query.isPending && <QueryState title={query.fetchStatus === 'paused' ? '等待网络连接' : '正在加载商品'} />}
    {query.isError && <QueryState title='商品加载失败' error={query.error} retry={() => { void query.refetch() }} />}
    {data && !query.isError && <>
      {!data.length ? <View className='state'>
        <View className='state-title'>暂无推荐商品</View>
        <Button fill='outline' type='primary' onClick={() => {
          void Taro.switchTab({ url: '/pages/category/index' }).catch(() => {
            void Taro.showToast({ title: '切换分类失败，请重试', icon: 'none' })
          })
        }}>去分类逛逛</Button>
      </View> : <View className='catalog-grid'>
        {data.map((product) => <View key={product.id} className='product-card' onClick={() => { void Taro.navigateTo({ url: `/subpackages/catalog/detail/index?id=${encodeURIComponent(product.id)}` }) }}>
          <ProductImage url={product.thumbnail_images?.[0] ?? product.images[0]} />
          <View className='product-card-body'>
            <View className='product-name'>{product.name}</View>
            <View className='price-small'>{priceLabel(product.skus.filter((sku) => sku.is_active).map((sku) => sku.price))}</View>
            <Text className='label'>{product.product_type === 'physical' ? '实物商品' : '虚拟商品'}</Text>
          </View>
        </View>)}
      </View>}
    </>}
  </View>
}

export function CatalogPage({ categoryMode = false, initialCategory }: { categoryMode?: boolean; initialCategory?: string }) {
  return categoryMode ? <CategoryPage initialCategory={initialCategory} /> : <HomeCatalogPage />
}

function HomeCatalogPage() {
  const [visible, setVisible] = useState(true)
  const [search, setSearch] = useState('')
  const [searchError, setSearchError] = useState('')
  async function searchProducts() {
    setSearchError('')
    try { await openCatalogTab(undefined, search) }
    catch { setSearchError('打开搜索失败，请重试') }
  }
  useDidShow(() => { setVisible(true) })
  useDidHide(() => { setVisible(false); void queryClient.cancelQueries({ queryKey: ['catalog', 'home-recommendations'] }) })
  const categories = useQuery({ queryKey: ['catalog', 'categories'], queryFn: ({ signal }) => getPublic<ResponseModelListCategoryRead>('/product-categories', signal), enabled: visible })
  usePullDownRefresh(() => {
    void Promise.all([
      queryClient.invalidateQueries({ queryKey: ['catalog', 'home-recommendations'] }),
      queryClient.invalidateQueries({ queryKey: ['catalog', 'categories'] }),
      queryClient.invalidateQueries({ queryKey: ['content'] }),
    ]).finally(() => Taro.stopPullDownRefresh())
  })
  const homeCategories = categories.data?.filter((item) => !item.parent_id).slice(0, 8) ?? []

  return <View className='page'>
    <View className='title'>拼捷商城</View>
    <View className='muted'>认真挑选，安心生活</View>
    <View className='category-search'>
      <Input className='category-search-input' ariaLabel='搜索商品名称' placeholder='搜索商品名称' maxlength={200} value={search} confirmType='search' onInput={(event) => setSearch(event.detail.value)} onConfirm={() => { void searchProducts() }} />
      <Button type='primary' onClick={() => { void searchProducts() }}>搜索</Button>
    </View>
    {searchError && <View role='alert'>{searchError}</View>}
    <StoreContent placement='home' />
    {categories.isPending && <QueryState title={categories.fetchStatus === 'paused' ? '等待网络连接' : '正在加载分类'} />}
    {categories.isError && <QueryState title='分类加载失败' error={categories.error} retry={() => { void categories.refetch() }} />}
    {categories.data && !categories.isError && <>
      {!homeCategories.length ? <View className='note'>暂无启用分类，商品上架后可在这里浏览。</View> : <View className='home-category-card'>
        <View className='home-category-grid'>
          {homeCategories.map((category) => <View key={category.id} className='home-category-item' onClick={() => { void openCategoryTab(category.id) }}>
            <View className='home-category-icon-wrap'>
              <CategoryIcon url={category.icon_url} className='home-category-icon' fallbackText={category.name} />
            </View>
            <Text className='home-category-name'>{category.name}</Text>
          </View>)}
        </View>
      </View>}
    </>}
    <View className='section-title'>推荐商品</View>
    <ProductPage visible={visible} />
  </View>
}
