<script setup>
/**
 * 学生课时流水（学生详情页 →「查看课时流水」进来的独立页，2026-12-25 加）。
 *
 * 原来流水直接铺在学生详情页里，条数一多要滑很久；现在拆出来单独一页，
 * 分页复用 `usePagination`（默认 5，可切 5 / 10 / 全部，`?page=` / `?size=` 进 URL）。
 * 路由名 `student-hours` 以 `student` 开头 —— TabBar 点亮「学生」。
 */

import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { getStudent } from '@/api/students'
import AppHeader from '@/components/AppHeader.vue'
import TabBar from '@/components/TabBar.vue'
import { usePagination, PAGE_SIZE, PAGE_SIZE_OPTIONS } from '@/composables/pagination'
import { formatDateTime } from '@/utils/date'

const route = useRoute()
const router = useRouter()
const studentId = Number(route.params.id)

const detail = ref(null)
const transactions = ref([])
const loading = ref(true)
const error = ref('')

const TXN_LABELS = {
  purchase: '充值',
  consume: '上课扣除',
  adjust: '调整',
}

const {
  page,
  totalPages,
  pageItems,
  pageSize,
  setPageSize,
  goPage,
} = usePagination(transactions)

const showPager = computed(
  () => transactions.value.length > PAGE_SIZE || pageSize.value !== PAGE_SIZE,
)

const backTo = computed(() => `/students/${studentId}`)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const student = await getStudent(studentId)
    detail.value = student
    transactions.value = student.transactions || []
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)

function openStudent() {
  router.push({ name: 'student-detail', params: { id: studentId } })
}

/** 金额显示：负数带减号，正数补个 +，一眼看出是进还是出 */
function signed(amount) {
  return amount > 0 ? `+${amount}` : String(amount)
}
</script>

<template>
  <div class="page page--top page--tabbed">
    <div class="page__inner">
      <AppHeader title="课时流水" :to="backTo" />

      <p v-if="error" class="alert">{{ error }}</p>
      <p v-if="loading" class="hint">加载中…</p>

      <template v-else-if="detail">
        <div class="card">
          <div class="row">
            <button class="link" type="button" @click="openStudent">
              {{ detail.name }}
            </button>
            <strong class="balance">剩 {{ detail.remaining_hours }} 课时</strong>
          </div>
          <p class="list__meta">共 {{ transactions.length }} 条流水，新的在前</p>
        </div>

        <p v-if="!transactions.length" class="empty">还没有任何流水</p>

        <template v-else>
          <div class="list">
            <div v-for="txn in pageItems" :key="txn.id" class="list__item">
              <div class="row">
                <span>
                  <span class="tag">{{ TXN_LABELS[txn.type] || txn.type }}</span>
                </span>
                <strong class="amount" :class="{ 'amount--out': txn.amount < 0 }">
                  {{ signed(txn.amount) }}
                </strong>
              </div>
              <p class="list__meta">
                {{ formatDateTime(txn.created_at) }}
                <template v-if="txn.note"> · {{ txn.note }}</template>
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
      </template>
    </div>

    <TabBar />
  </div>
</template>

<style scoped>
.link {
  padding: 0;
  border: none;
  background: none;
  color: var(--color-text);
  font-size: 16px;
  font-weight: 600;
  text-decoration: underline;
  text-decoration-color: var(--color-border);
  text-underline-offset: 3px;
  cursor: pointer;
}

.balance,
.amount {
  font-size: 18px;
}

.amount--out {
  color: var(--color-danger-text);
}
</style>
