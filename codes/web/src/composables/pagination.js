/**
 * 列表分页（用户 2026-11-27 定：**班级、学生一页最多 5 个**，「不然看着太多了」；
 * 2026-12-09 追加：每页可切 **5 / 10 / 全部**，班级加学生的候选名单也分页）。
 *
 * ★ 页码 / 每页条数放 **`route.query.page` / `route.query.size`**，跟其他视图状态
 *   一个待遇：刷新还在第 2 页、进详情再返回不掉、链接能直接发人。
 *   `size=all` 表示全部显示；省略 = 默认 5。
 * ⚠️ 分页在**前端切**：班级 / 学生列表本来就是一次拉全部的（后端没有
 *   offset/limit 契约），几十条数据犯不上为它加一套分页接口。
 * ⚠️ 手改出来的乱七八糟页码（`?page=abc` / `?page=99`）一律夹回合法范围 ——
 *   不夹的话会显示一张空白页，看着像「没数据了」。
 * ⚠️ 班级加学生的候选名单是同一页面里临时打开的面板，不占 URL：
 *   用 `usePagination(candidates, { syncUrl: false })`，页码 / 条数走组件内状态。
 */
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

/** 默认一页几条。用户 2026-11-27 定的数 */
export const PAGE_SIZE = 5

/** 每页条数可选项。`value: 0` = 全部（URL 里写 `size=all`） */
export const PAGE_SIZE_OPTIONS = [
  { value: 5, label: '5 条' },
  { value: 10, label: '10 条' },
  { value: 0, label: '全部' },
]

/**
 * @param {import('vue').Ref<Array>} items 已经筛好的完整列表
 * @param {object} [options]
 * @param {number} [options.perPage] 默认一页几条
 * @param {boolean} [options.syncUrl] true = 页码 / 条数进 URL；false = 组件内状态
 */
export function usePagination(
  items,
  { perPage = PAGE_SIZE, syncUrl = true } = {},
) {
  const route = useRoute()
  const router = useRouter()

  /** syncUrl=false 时用的本地状态 */
  const localPage = ref(1)
  const localSize = ref(perPage)

  /** 当前每页条数；0 = 全部 */
  const pageSize = computed(() => {
    if (!syncUrl) return localSize.value

    const raw = route.query.size
    if (raw === 'all') return 0
    const wanted = Number(raw)
    // 只认 5 / 10 两个数字；其它（空、乱写、0）一律回默认
    return wanted === 5 || wanted === 10 ? wanted : perPage
  })

  /** 真正参与切片的条数。全部时用列表长度兜底，避免除以 0 */
  const effectiveSize = computed(() =>
    pageSize.value === 0 ? Math.max(1, items.value.length) : pageSize.value,
  )

  const totalPages = computed(() =>
    Math.max(1, Math.ceil(items.value.length / effectiveSize.value)),
  )

  /** 当前页（已夹到 1~totalPages）。URL 里没有就第 1 页 */
  const page = computed(() => {
    if (!syncUrl) {
      return Math.min(Math.max(1, localPage.value), totalPages.value)
    }

    const raw = Number(route.query.page)
    if (!Number.isInteger(raw) || raw < 1) return 1
    return Math.min(raw, totalPages.value)
  })

  const pageItems = computed(() => {
    if (pageSize.value === 0) return items.value
    const start = (page.value - 1) * effectiveSize.value
    return items.value.slice(start, start + effectiveSize.value)
  })

  /** 改页码。第 1 页就把参数去掉，保持地址栏干净 */
  function setPage(n) {
    if (!syncUrl) {
      localPage.value = Math.min(Math.max(1, n), totalPages.value)
      return
    }

    const query = { ...route.query }
    if (n <= 1) delete query.page
    else query.page = String(n)
    router.replace({ query })
  }

  /**
   * 换每页条数：**回到第 1 页**（不然停在第 3 页、换成 5 条可能就空白了）。
   * 默认值 5 不写进 URL；`all` 写成 `size=all`。
   */
  function setPageSize(value) {
    if (!PAGE_SIZE_OPTIONS.some((option) => option.value === value)) return

    if (!syncUrl) {
      localSize.value = value
      localPage.value = 1
      return
    }

    const query = { ...route.query }
    delete query.page
    if (value === perPage) delete query.size
    else query.size = value === 0 ? 'all' : String(value)
    router.replace({ query })
  }

  function goPage(offset) {
    const target = page.value + offset
    if (target < 1 || target > totalPages.value) return
    setPage(target)
  }

  /**
   * 换筛选条件 / 重新搜索时调一次 —— 不然搜完还停在第 3 页，
   * 结果只有 2 条就是一张空白页。**每页条数保留**，只回第 1 页。
   */
  function resetPage() {
    if (!syncUrl) {
      localPage.value = 1
      return
    }
    if (route.query.page === undefined) return
    const query = { ...route.query }
    delete query.page
    router.replace({ query })
  }

  if (syncUrl) {
    // 数据变少 / 手改 URL 时把越界的页码修回来。
    // ⚠️ 盯的是**原始值**（不是夹过之后的 page），否则 `?page=99` 会被显示成最后一页，
    //    但地址栏一直挂着 99，刷新回来又变一次。
    watch([() => route.query.page, totalPages], () => {
      const raw = Number(route.query.page)
      if (!Number.isInteger(raw) || raw < 1) return
      if (raw > totalPages.value) setPage(totalPages.value)
    })
  } else {
    // 本地模式（班级加学生面板）：数据变少时把页码夹回来
    watch(totalPages, (total) => {
      if (localPage.value > total) localPage.value = total
    })
  }

  return {
    page,
    totalPages,
    pageItems,
    pageSize,
    setPageSize,
    goPage,
    resetPage,
  }
}
