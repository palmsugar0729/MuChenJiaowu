<script setup>
/**
 * 逐节明细（「我的 → 本月计薪 → 查看逐节明细」进来的新页面）。
 *
 * ★ 2026-12-21 用户反馈：原来逐节明细全堆在「我的」页里，课上多了要滑很久；
 *   改成只留一个按钮，点进来单独一页，并且分页 + 可选每页 5 / 10 / 全部。
 *
 * 状态都放 URL：
 *   - `month`：看哪个月（从「我的」页带过来）
 *   - `page` / `size`：分页（`composables/pagination.js`）
 * 名字 `me-payroll` 以 `me` 开头 —— TabBar 前缀匹配点亮「我的」。
 */

import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { myPayroll } from '@/api/payroll'
import AppHeader from '@/components/AppHeader.vue'
import TabBar from '@/components/TabBar.vue'
import { usePagination, PAGE_SIZE, PAGE_SIZE_OPTIONS } from '@/composables/pagination'
import { formatDate, formatTime, monthOf, shiftMonths, todayISO } from '@/utils/date'

const route = useRoute()
const router = useRouter()

// ⚠️ 用 monthOf(todayISO()) 按**本地时间**取当月，不是 toISOString().slice(0, 7)
const month = computed(() => route.query.month || monthOf(todayISO()))

const mine = ref(null)
const loading = ref(true)
const error = ref('')

/** 传给 usePagination 的完整列表（空月份给空数组）。 */
const lessons = computed(() => mine.value?.lessons || [])

/** 默认一页 5 条，可切 5 / 10 / 全部（跟班级 / 学生列表同一套） */
const {
  page,
  totalPages,
  pageItems,
  pageSize,
  setPageSize,
  goPage,
} = usePagination(lessons)

/** 超过 5 条，或主动选了非默认条数时，才显示分页条 */
const showPager = computed(
  () => lessons.value.length > PAGE_SIZE || pageSize.value !== PAGE_SIZE,
)

const backTo = computed(() => `/me?month=${encodeURIComponent(month.value)}`)

const fmtHours = (value) => String(Number(value ?? 0))
const fmtMoney = (value) => Number(value ?? 0).toFixed(2)

async function load(value) {
  loading.value = true
  error.value = ''
  try {
    mine.value = await myPayroll(value)
  } catch (e) {
    error.value = e.message
    mine.value = null
  } finally {
    loading.value = false
  }
}

watch(month, load, { immediate: true })

function goMonth(offset) {
  const query = { ...route.query, month: shiftMonths(month.value, offset) }
  delete query.page // 换月份回第 1 页，保留每页条数
  router.replace({ query })
}

function onMonthChange(event) {
  const value = event.target.value
  if (value && value !== month.value) {
    const query = { ...route.query, month: value }
    delete query.page
    router.replace({ query })
  }
}
</script>

<template>
  <div class="page page--top page--tabbed">
    <div class="page__inner">
      <AppHeader title="逐节明细" :to="backTo" />

      <div class="month">
        <button class="btn btn--ghost btn--sm" type="button" @click="goMonth(-1)">
          上月
        </button>
        <input
          class="field__input month__input"
          type="month"
          :value="month"
          @change="onMonthChange"
        />
        <button class="btn btn--ghost btn--sm" type="button" @click="goMonth(1)">
          下月
        </button>
      </div>

      <p v-if="error" class="alert">{{ error }}</p>
      <p v-if="loading" class="hint">加载中…</p>

      <template v-else-if="mine">
        <div class="card">
          <p class="section">{{ month }} 计薪</p>
          <div class="stats">
            <div class="stat">
              <div class="stat__value">{{ fmtHours(mine.total_hours) }}</div>
              <div class="stat__label">课时数</div>
            </div>
            <div class="stat">
              <div class="stat__value">{{ fmtMoney(mine.total_salary) }}</div>
              <div class="stat__label">课时费（元）</div>
            </div>
          </div>
        </div>

        <p v-if="!lessons.length" class="empty">{{ month }} 没有已完成的课程</p>

        <template v-else>
          <p class="section">逐节明细（{{ lessons.length }} 节）</p>

          <div class="list">
            <div
              v-for="item in pageItems"
              :key="item.lesson_id"
              class="list__item"
            >
              <p class="list__title">
                {{ formatDate(item.lesson_date) }} {{ formatTime(item.start_time) }}
              </p>
              <p class="list__meta">
                {{ item.class_name }} · {{ item.class_type }} ·
                {{ fmtHours(item.hours) }} 课时 × {{ fmtMoney(item.rate) }} 元
              </p>
              <p class="list__meta list__meta--quiet">
                薪酬 {{ fmtMoney(item.salary) }} 元
                <template v-if="item.note"> · {{ item.note }}</template>
              </p>
            </div>
          </div>

          <div v-if="showPager" class="pager pager--stack">
            <div class="pager__sizes">
              <span class="pager__label">每页</span>
              <button
                v-for="option in PAGE_SIZE_OPTIONS"
                :key="option.value"
                class="pager__size"
                :class="{ 'pager__size--on': pageSize === option.value }"
                type="button"
                @click="setPageSize(option.value)"
              >
                {{ option.label }}
              </button>
            </div>

            <div v-if="totalPages > 1" class="pager__nav">
              <button
                class="btn btn--ghost btn--sm pager__nav-btn"
                type="button"
                :disabled="page === 1"
                @click="goPage(-1)"
              >
                上一页
              </button>
              <span class="pager__page">
                第 {{ page }} 页，共 {{ totalPages }} 页
              </span>
              <button
                class="btn btn--ghost btn--sm pager__nav-btn"
                type="button"
                :disabled="page === totalPages"
                @click="goPage(1)"
              >
                下一页
              </button>
            </div>
          </div>
        </template>

        <p class="hint">下载工资表请回「我的」页。</p>
      </template>
    </div>

    <TabBar />
  </div>
</template>

<style scoped>
/* 月份选择：同 MineView —— 两边上月/下月，中间原生 month 输入框 */
.month {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 16px;
}

.month__input {
  flex: 1;
  min-width: 0;
  text-align: center;
}
</style>
