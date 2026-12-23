<script setup>
/**
 * 课程日视图。老师每天真正要用的那个页面。
 *
 * 选中的日期放在 **URL 的 query 里**（`/lessons?date=2026-10-05`），不放组件状态：
 * 这样「进详情 → 返回」不会把日期丢掉，刷新页面也还在同一天，链接还能直接发给人。
 */

import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { listApprovals } from '@/api/approvals'
import { listLessons } from '@/api/lessons'
import AppHeader from '@/components/AppHeader.vue'
import LessonTimeline from '@/components/LessonTimeline.vue'
import TabBar from '@/components/TabBar.vue'
import { useAuthStore } from '@/stores/auth'
import { formatTime, shiftDays, todayISO, weekdayLabel } from '@/utils/date'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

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

/** 默认今天。⚠️ 用 todayISO()，不是 toISOString().slice(0,10) —— 那是 UTC 日期。 */
const date = computed(() => route.query.date || todayISO())

const list = ref([])
const loading = ref(true)
const error = ref('')

async function load() {
  loading.value = true
  error.value = ''
  try {
    list.value = await listLessons({ date: date.value })
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

/** 管理员待办角标：还有几条申请（排课 / 改期）没人处理。老师恒为 0（他也不该看见）。 */
const pendingCount = ref(0)

async function loadPending() {
  if (!auth.isAdmin) return
  try {
    pendingCount.value = (await listApprovals('pending')).length
  } catch {
    // ⚠️ 故意吞掉：这个角标只是提醒，坏了不该把整个课程页拖下水
    //    （课程列表本身是好的，弹一屏红字反而更糟）。
  }
}

onMounted(async () => {
  await load()
  // ★ 放在 onMounted 里，**不进 load()** —— load() 是日期驱动的（翻一天跑一次），
  //   而审批数跟看哪天毫无关系，塞进去就变成翻一天拉一次审批。
  await loadPending()
})

// 日期变化就重拉。用 watch 而不是在每个入口手动调 load()：
// 浏览器前进/后退也会改 query，那也得跟着走。
watch(date, load)

function openApprovals() {
  // 从审批页返回会重新挂载本页 → onMounted 重跑 → 角标自动刷新，
  // 不用在这里手工对账。
  router.push({ name: 'lesson-approval-list' })
}

function goTo(next) {
  if (!next) return // <input type="date"> 被清空时给的就是空串
  // ★ 2026-12-23 修复：在时间轴档里翻日期（前一天 / 后一天 / 日历选天 / 今天）
  //   要把 `view=timeline` 一起带走，否则会掉回列表 —— 切哪一档只能由用户手动点。
  const query = { date: next }
  if (dayView.value === 'timeline') query.view = 'timeline'
  router.replace({ name: 'lesson-list', query })
}

/**
 * 日视图内部的两档：列表 / 时间轴。
 *
 * ⚠️ 放在 **URL 的 query 里**（`?date=…&view=timeline`），和其他视图状态一个待遇：
 *    进详情再返回、刷新页面都还在时间轴上，不会莫名其妙掉回列表。
 *    默认是列表 —— 老师点进某节课还是列表里最顺手，时间轴是「看一眼今天怎么排的」。
 */
const dayView = computed(() => (route.query.view === 'timeline' ? 'timeline' : 'list'))

function goDayView(kind) {
  router.replace({
    name: 'lesson-list',
    query: { date: date.value, ...(kind === 'timeline' ? { view: 'timeline' } : {}) },
  })
}

/**
 * 切到月视图。带上当天，让月历直接落在这一天的那个月，并选中它 ——
 * 否则从 3 月某天切过去会掉回「今天所在的月」，人就找不着自己刚才在看哪儿了。
 *
 * ★ 月视图的月份是**从 date 派生**的，不另传 month 参数 ——
 *   两个参数会变成两个真相源（网格和下面的列表能各说各话）。
 */
function goMonthView() {
  router.replace({ name: 'lesson-month', query: { date: date.value } })
}

function dayLabel() {
  return date.value === todayISO() ? '今天' : weekdayLabel(date.value)
}

/** 从详情页返回时把当天的日期带上，别让人回到「今天」再重新找一遍。 */
function openLesson(item) {
  router.push({
    name: 'lesson-detail',
    params: { id: item.id },
    // 把「现在看的是哪天、哪一档」一起带走，详情页返回才知道该回哪儿
    query: { date: date.value, ...(dayView.value === 'timeline' ? { view: 'timeline' } : {}) },
  })
}

function addLesson() {
  router.push({ name: 'lesson-new', query: { date: date.value } })
}
</script>

<template>
  <div class="page page--top page--tabbed">
    <div class="page__inner">
      <!-- 一级页面，没有「上一页」可退 -->
      <AppHeader title="课程" :back="false">
        <template #actions>
          <button
            class="btn btn--sm btn--ghost"
            type="button"
            @click="addLesson"
          >
            {{ auth.isAdmin ? '排课' : '申请排课' }}
          </button>
        </template>
      </AppHeader>

      <!-- 管理员待办横幅。⚠️ 日视图和月视图**各放一条** —— 它们是同一个
           「课程」页的两种视图，只放一边等于切过去就看不见待办了。
           整条是个 <button>，触控区天然够大。 -->
      <button
        v-if="auth.isAdmin && pendingCount > 0"
        class="banner"
        type="button"
        @click="openApprovals"
      >
        ⚠ 有 {{ pendingCount }} 条申请待处理 ›
      </button>

      <p v-if="error" class="alert">{{ error }}</p>

      <!-- 日 / 月 视图切换。两处各写一遍不抽组件 —— 见 AGENTS.md
           「三态分段控件、分类卡都用 CSS 类不抽组件」。 -->
      <div class="segmented">
        <button class="segmented__btn segmented__btn--on" type="button">日</button>
        <button class="segmented__btn" type="button" @click="goMonthView">月</button>
      </div>

      <!-- 日视图内部再分两档。列表是默认：点进某节课最快 -->
      <div class="segmented">
        <button
          class="segmented__btn"
          :class="{ 'segmented__btn--on': dayView === 'list' }"
          type="button"
          @click="goDayView('list')"
        >
          列表
        </button>
        <button
          class="segmented__btn"
          :class="{ 'segmented__btn--on': dayView === 'timeline' }"
          type="button"
          @click="goDayView('timeline')"
        >
          时间轴
        </button>
      </div>

      <div class="card">
        <div class="field">
          <label class="field__label" for="lesson-date">
            {{ dayLabel() }} · {{ date }}
          </label>
          <input
            id="lesson-date"
            class="field__input"
            type="date"
            :value="date"
            @change="goTo($event.target.value)"
          />
        </div>

        <div class="toolbar">
          <button
            class="btn btn--ghost"
            type="button"
            @click="goTo(shiftDays(date, -1))"
          >
            前一天
          </button>
          <button class="btn btn--ghost" type="button" @click="goTo(todayISO())">
            今天
          </button>
          <button
            class="btn btn--ghost"
            type="button"
            @click="goTo(shiftDays(date, 1))"
          >
            后一天
          </button>
        </div>
      </div>

      <p v-if="loading" class="hint">加载中…</p>

      <template v-else>
        <p v-if="!list.length" class="empty">这一天没有课</p>

        <LessonTimeline
          v-else-if="dayView === 'timeline'"
          :lessons="list"
          :colored="auth.isAdmin"
          @open="openLesson"
        />

        <div v-else class="list">
          <button
            v-for="item in list"
            :key="item.id"
            class="list__item"
            type="button"
            @click="openLesson(item)"
          >
            <div class="row">
              <strong>{{ formatTime(item.start_time) }} · {{ item.class_name }}</strong>
              <span class="tag" :class="STATUS_CLASSES[item.status]">
                {{ STATUS_LABELS[item.status] }}
              </span>
            </div>
            <p class="list__meta">
              {{ item.teacher_name }} · {{ item.hours }} 课时 · ¥{{ item.rate }}/时
            </p>

            <!-- ★ 上课内容（「这节课上到哪了」）。只有上过的课才有，
                 排课时的 note 不在这儿显示 —— 那是给排课的人看的内部备注 -->
            <p v-if="item.content" class="lesson__content">{{ item.content }}</p>
          </button>
        </div>

        <p v-if="!auth.isAdmin" class="hint">这里只有你自己的课</p>
      </template>
    </div>

    <TabBar />
  </div>
</template>

