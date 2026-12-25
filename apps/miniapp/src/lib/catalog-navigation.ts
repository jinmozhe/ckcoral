import Taro from '@tarojs/taro'

type CatalogIntent = { categoryId?: string; keyword: string }
let pending: CatalogIntent | undefined

export function takeCatalogIntent() {
  const intent = pending
  pending = undefined
  return intent
}

export async function openCatalogTab(categoryId?: string, keyword = '') {
  const intent = { categoryId, keyword: keyword.trim() }
  pending = intent
  try {
    await Taro.switchTab({ url: '/pages/category/index' })
  } catch (error) {
    if (pending === intent) pending = undefined
    throw error
  }
}
