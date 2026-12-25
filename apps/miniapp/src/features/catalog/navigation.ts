import Taro from '@tarojs/taro'
import { openCatalogTab } from '@/lib/catalog-navigation'

export async function openCategoryTab(categoryId: string) {
  try {
    await openCatalogTab(categoryId)
  } catch {
    void Taro.showToast({ title: '切换分类失败，请重试', icon: 'none' })
  }
}
