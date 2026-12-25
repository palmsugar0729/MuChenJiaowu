<script setup>
/**
 * 班级排课流水（班级详情页 →「详情预览」进来的页面，2026-12-25 加）。
 *
 * 展示这个班**所有状态**的课（已排课 / 已完成 / 已取消），按日期、时间排序；
 * 分页复用 `usePagination`（默认 5，可切 5 / 10 / 全部，`?page=` / `?size=` 进 URL）。
 * 每条课可以点进课程详情。
 *
 * 路由名 `class-lesson-list` 以 `class` 开头 —— TabBar 前缀匹配点亮「班级」。
 */

import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { getClass, listClassLessons } from '@/api/classes'
import AppHeader from '@/components/AppHeader.vue'
import TabBar from '@/components/TabBar.vue'
import { usePagination, PAGE_SIZE, PAGE_SIZE_OPTIONS } from '@/composables/pagination'
import { formatDate, formatTime, weekdayLabel } from '@/utils/date'

const route = useRoute()
const router = useRouter()
const classId = Number(route.params.id)

const detail = ref(null)
const lessons = ref([])
const loading = ref(true)
const error = ref('')

const STATUS_LABELS = {
  scheduled: '已排课',
  completed: '已完成',
  cancelled: '已取消',
}

const STATUS_CLASSES = {
  scheduled: '',
  completed: 'tag--solid',
  cancelled: 'tag--muted',
}

const {
  page,
  totalPages,
  pageItems,
  pageSize,
  setPageSize,
  goPage,
} = usePagination(lessons)

const showPager = computed(
  () => lessons.value.length > PAGE_SIZE || pageSize.value !== PAGE_SIZE,
)

const backTo = computed(() => `/classes/${classId}`)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [klass, rows] = await Promise.all([
      getClass(classId),
      listClassLessons(classId),
    ])
    detail.value = klass
    lessons.value = rows
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)

/** 「09:00–10:45」：开始时间 + 课时现算，跟课程详情同一套算法。 */
function timeRange(item) {
  const [h, m] = String(item.start_time).split(':').map(Number)
  const total = (h || 0) * 60 + (m || 0) + Math.round(item.hours * 60)
  const end = `${String(Math.floor(total / 60) % 24).padStart(2, '0')}:${String(
    total % 60,
  ).padStart(2, '0')}`
  return `${formatTime(item.start_time)}–${end}`
}

function openLesson(item) {
  router.push({
    name: 'lesson-detail',
    params: { id: item.id },
    query: { date: item.lesson_date },
  })
}
</script>

<template>
  <div class="page page--top page--tabbed">
    <div class="page__inner">
      <AppHeader title="排课流水" :to="backTo" />

      <p v-if="error" class="alert">{{ error }}</p>
      <p v-if="loading" class="hint">加载中…</p>

      <template v-else-if="detail">
        <div class="card">
          <p class="list__title">{{ detail.name }}</p>
          <p class="list__meta">
            <span class="tag">{{ detail.class_type }}</span>
            ¥{{ detail.rate }}/课时 · 共 {{ lessons.length }} 节
          </p>
        </div>

        <p v-if="!lessons.length" class="empty">这个班还没有排课记录</p>

        <template v-else>
          <div class="list">
            <button
              v-for="item in pageItems"
              :key="item.id"
              class="list__item"
              type="button"
              @click="openLesson(item)"
            >
              <div class="row">
                <strong>
                  {{ formatDate(item.lesson_date) }} {{ weekdayLabel(item.lesson_date) }}
                  {{ timeRange(item) }}
                </strong>
                <span class="tag" :class="STATUS_CLASSES[item.status]">
                  {{ STATUS_LABELS[item.status] }}
                </span>
              </div>
              <p class="list__meta">
                {{ item.teacher_name }} · {{ item.hours }} 课时
              </p>
              <p v-if="item.content" class="lesson__content">{{ item.content }}</p>
              <p v-else-if="item.note" class="list__meta list__meta--quiet">
                备注：{{ item.note }}
              </p>
            </button>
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
