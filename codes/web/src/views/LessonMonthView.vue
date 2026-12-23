<script setup>
/**
 * 课程月视图。老师想知道「这个月哪天有课」，不用一天一天点「后一天」翻三十下。
 *
 * ★ **`date` 是唯一真相源，`month` 由它派生** —— 不另开一个 `month` query 参数。
 *   两个参数会变成两个真相源，必然出现「网格画 10 月、下面列表列 3 月」这种
 *   自相矛盾的屏（日视图停在 3-15 切过来、翻月只改 month 不改 date、
 *   手改 URL 只给一个参数 —— 三条路都通向它）。
 *
 * 数据**一次拉整月**（`listLessons({ month })`），当天列表在本地筛：
 * 点一天不该再跑一趟接口。
 *
 * 后端零改动 —— `GET /lessons?month=YYYY-MM` 从 Phase 2 起就是给月视图预留的。
 */

import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { listApprovals } from '@/api/approvals'
import { listLessons } from '@/api/lessons'
import AppHeader from '@/components/AppHeader.vue'
import TabBar from '@/components/TabBar.vue'
import { useAuthStore } from '@/stores/auth'
import {
  MONTH_WEEKDAYS,
  formatTime,
  monthGrid,
  monthOf,
  moveDayToMonth,
  shiftMonths,
  todayISO,
  weekdayLabel,
} from '@/utils/date'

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

/** 选中日期。缺省今天。⚠️ 用 todayISO()，不是 toISOString().slice(0,10) —— 那是 UTC 日期。 */
const date = computed(() => route.query.date || todayISO())

/** ★ 网格画哪个月。从 `date` 派生，**不是**第二个 query 参数。 */
const month = computed(() => monthOf(date.value))

/**
 * 月视图内部两档（2026-12-23 加）：`月历` / `详情`。
 * 跟日视图的 `?view=timeline` 一样进 URL；默认月历。
 */
const monthView = computed(() =>
  route.query.view === 'detail' ? 'detail' : 'calendar',
)

const cells = computed(() => monthGrid(month.value))

/**
 * 把月历格子按「周」切成 7 天一组的行，给「详情」档用。
 * 每行只保留属于本月的日期（月头 / 月尾的 null 补位去掉）。
 */
const weeks = computed(() => {
  const rows = []
  for (let i = 0; i < cells.value.length; i += 7) {
    const days = cells.value.slice(i, i + 7).filter(Boolean)
    if (!days.length) continue
    rows.push({
      key: days[0].iso,
      startIso: days[0].iso,
      endIso: days[days.length - 1].iso,
      days,
    })
  }
  return rows
})

/** 详情档：哪些周是展开的（`?weeks=2026-12-01,2026-12-08`，可同时开多周） */
const expandedWeekKeys = computed(() => {
  const raw = route.query.weeks
  const text = Array.isArray(raw) ? raw.join(',') : String(raw || '')
  return new Set(text.split(',').filter(Boolean))
})

const lessons = ref([])
const loading = ref(true)
const error = ref('')

async function load() {
  loading.value = true
  error.value = ''
  try {
    lessons.value = await listLessons({ month: month.value })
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
    // ⚠️ 故意吞掉：角标坏了不该把整个课程页拖下水（同 LessonListView）。
  }
}

onMounted(async () => {
  await load()
  // ★ 放在 onMounted 里，**不进 load()** —— load() 是月份驱动的（翻一月跑一次），
  //   审批数跟看哪个月毫无关系。
  await loadPending()
})

// 只在**换月**时重拉。点某一天只改 date、不改 month，不该再跑一趟接口。
// 用 watch 而不是在每个入口手动调 load()：浏览器前进/后退也会改 query，那也得跟着走。
watch(month, load)

function openApprovals() {
  router.push({ name: 'lesson-approval-list' })
}

/**
 * 每天有几节课，用来画底色和右下角的徽标。
 *
 * ⚠️ **已取消的课不算** —— 取消了的那天其实没课，标上底色会让人白跑一趟。
 *    下面展开的列表是**另一个口径**（含已取消），见 `dayLessons`。
 */
const countByDay = computed(() => {
  const counts = {}
  for (const lesson of lessons.value) {
    if (lesson.status === 'cancelled') continue
    counts[lesson.lesson_date] = (counts[lesson.lesson_date] || 0) + 1
  }
  return counts
})

function countOf(iso) {
  return countByDay.value[iso] || 0
}

/** 一天超过 9 节课就写「9+」，格子就那么大。 */
function badge(count) {
  return count > 9 ? '9+' : String(count)
}

/**
 * ★ **故意和徽标是两个口径**：这里**含**已取消的课（带灰色「已取消」标签），
 *   跟日视图 `listLessons({ date })` 的行为一致 —— 那天本来安排了什么得看得见。
 *   顺序由后端保证（`order_by(lesson_date, start_time, id)`），前端不再排。
 */
const dayLessons = computed(() =>
  lessons.value.filter((lesson) => lesson.lesson_date === date.value),
)

/**
 * 详情档按天分组：**不显示已取消的课**（用户 2026-12-23 定）。
 * 月历格子的节数徽标本来也不数已取消的课，这里跟它同口径。
 */
const detailLessonsByDay = computed(() => {
  const map = {}
  for (const lesson of lessons.value) {
    if (lesson.status === 'cancelled') continue
    if (!map[lesson.lesson_date]) map[lesson.lesson_date] = []
    map[lesson.lesson_date].push(lesson)
  }
  return map
})

function detailDayLessons(iso) {
  return detailLessonsByDay.value[iso] || []
}

function weekCount(week) {
  return week.days.reduce((sum, day) => sum + detailDayLessons(day.iso).length, 0)
}

function isWeekOpen(key) {
  return expandedWeekKeys.value.has(key)
}

function shortDay(iso) {
  return iso.slice(5).replace('-', '/')
}

function weekRange(week) {
  if (week.startIso === week.endIso) return shortDay(week.startIso)
  return `${shortDay(week.startIso)}–${shortDay(week.endIso)}`
}

const monthLabel = computed(() => {
  const [year, mon] = month.value.split('-')
  return `${year} 年 ${Number(mon)} 月`
})

const dayLabel = computed(() => {
  const head = date.value === todayISO() ? '今天' : weekdayLabel(date.value)
  return `${head} · ${date.value}`
})

/** 格子的无障碍名。日历格子只有个数字，读屏得靠它。 */
function cellLabel(cell) {
  const count = countOf(cell.iso)
  return `${cell.iso} ${weekdayLabel(cell.iso)}，${count ? `${count} 节课` : '没有课'}`
}

/**
 * 换日期。
 * ★ 和选天、翻月一样统一用 `replace`（日视图 `goTo`、班级页 `selectTab` 也是）：
 *   视图和日期都只是「课程」这个 tab 上的过滤器，不是导航层级，
 *   别让后退键在每一天之间走一遍。代价是后退不回到日视图，直接离开课程区。
 * ★ 在详情档里翻月 / 点今天也要留住 `view=detail`（不再掉回月历）。
 */
function goDate(next, { keepWeeks = false } = {}) {
  if (!next) return // 手输 URL 被改坏、<input> 被清空都可能给空串
  const query = { date: next }
  if (monthView.value === 'detail') {
    query.view = 'detail'
    if (keepWeeks && route.query.weeks) query.weeks = route.query.weeks
  }
  router.replace({ name: 'lesson-month', query })
}

/**
 * 翻月 / 改月份输入框。
 * **把「几号」带过去**（10-31 翻到 11 月 → 11-30），否则日期会溢出到下个月，
 * 网格和下面的列表又要各说各话。
 */
function goMonth(target) {
  if (!target) return // <input type="month"> 被清空时给的就是空串
  goDate(moveDayToMonth(date.value, target))
}

/** 切月视图内部档位：月历 / 详情 */
function goMonthMode(kind) {
  if (kind === monthView.value) return
  const query = { date: date.value }
  if (kind === 'detail') query.view = 'detail'
  router.replace({ name: 'lesson-month', query })
}

/** 详情档展开 / 收起某一周（可以同时展开多周） */
function toggleWeek(key) {
  // 只保留当前月份里真的存在的周 key，防止旧月份留下的 key 越积越多
  const valid = new Set(weeks.value.map((week) => week.key))
  const next = new Set(
    [...expandedWeekKeys.value].filter((item) => valid.has(item)),
  )
  if (next.has(key)) next.delete(key)
  else next.add(key)

  const query = { ...route.query }
  if (next.size) query.weeks = [...next].sort().join(',')
  else delete query.weeks
  router.replace({ query })
}

/** 切回日视图，把选中那天带过去。 */
function goDayView() {
  router.replace({ name: 'lesson-list', query: { date: date.value } })
}

/** 把选中那天也带上，方便详情页的「返回当天课表」回到同一天。 */
function openLesson(item) {
  router.push({
    name: 'lesson-detail',
    params: { id: item.id },
    query: { date: date.value },
  })
}
</script>

<template>
  <div class="page page--top page--tabbed">
    <div class="page__inner">
      <!-- 一级页面，没有「上一页」可退 -->
      <AppHeader title="课程" :back="false" />

      <!-- 管理员待办横幅。⚠️ 日视图也有同一条 —— 它们是同一个「课程」页的
           两种视图，只放一边等于切过去就看不见待办了。样式在 base.css，
           两个视图共用（不放 scoped，同 .lesson__content 的先例）。 -->
      <button
        v-if="auth.isAdmin && pendingCount > 0"
        class="banner"
        type="button"
        @click="openApprovals"
      >
        ⚠ 有 {{ pendingCount }} 条申请待处理 ›
      </button>

      <p v-if="error" class="alert">{{ error }}</p>

      <!-- 日 / 月 视图切换（和日视图同一排）。两处各写一遍不抽组件 ——
           见 AGENTS.md「三态分段控件、分类卡都用 CSS 类不抽组件」。 -->
      <div class="segmented">
        <button class="segmented__btn" type="button" @click="goDayView">日</button>
        <button class="segmented__btn segmented__btn--on" type="button">月</button>
      </div>

      <!-- 月视图内部两档：月历 / 详情（2026-12-23 加） -->
      <div class="segmented">
        <button
          class="segmented__btn"
          :class="{ 'segmented__btn--on': monthView === 'calendar' }"
          type="button"
          @click="goMonthMode('calendar')"
        >
          月历
        </button>
        <button
          class="segmented__btn"
          :class="{ 'segmented__btn--on': monthView === 'detail' }"
          type="button"
          @click="goMonthMode('detail')"
        >
          详情
        </button>
      </div>

      <div class="card">
        <div class="field">
          <label class="field__label" for="lesson-month">{{ monthLabel }}</label>
          <input
            id="lesson-month"
            class="field__input"
            type="month"
            :value="month"
            @change="goMonth($event.target.value)"
          />
        </div>

        <div class="toolbar">
          <button
            class="btn btn--ghost"
            type="button"
            @click="goMonth(shiftMonths(month, -1))"
          >
            上月
          </button>
          <button class="btn btn--ghost" type="button" @click="goDate(todayISO())">
            今天
          </button>
          <button
            class="btn btn--ghost"
            type="button"
            @click="goMonth(shiftMonths(month, 1))"
          >
            下月
          </button>
        </div>
      </div>

      <p v-if="loading" class="hint">加载中…</p>

      <template v-else>
        <!-- ── 月历档 ───────────────────────────────── -->
        <template v-if="monthView === 'calendar'">
        <!-- ★ 月历**满宽，不套 .card**：套进去左右各 20px，360px 的安卓机上
             格子只剩 ~39px，跌破 44px 的触控目标。所以它是 .page__inner 的
             直接子元素，白底和圆角自己带。 -->
        <div class="calendar">
          <span v-for="w in MONTH_WEEKDAYS" :key="w" class="calendar__weekday">
            {{ w }}
          </span>

          <template v-for="(cell, index) in cells" :key="cell ? cell.iso : `blank-${index}`">
            <span v-if="!cell" class="calendar__blank" aria-hidden="true"></span>

            <button
              v-else
              class="calendar__day"
              :class="{
                'calendar__day--has': countOf(cell.iso) > 0,
                'calendar__day--today': cell.iso === todayISO(),
                'calendar__day--on': cell.iso === date,
              }"
              type="button"
              :aria-label="cellLabel(cell)"
              :aria-current="cell.iso === date ? 'date' : undefined"
              @click="goDate(cell.iso)"
            >
              <span class="calendar__num">{{ cell.day }}</span>
              <span v-if="countOf(cell.iso)" class="calendar__count">
                {{ badge(countOf(cell.iso)) }}
              </span>
            </button>
          </template>
        </div>

        <p class="section">{{ dayLabel }}</p>

        <p v-if="!dayLessons.length" class="empty">这一天没有课</p>

        <div v-else class="list">
          <button
            v-for="item in dayLessons"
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

        <!-- ── 详情档：按周折叠，可同时展开多周（2026-12-23 加）───── -->
        <template v-else>
          <div class="weeks">
            <div v-for="week in weeks" :key="week.key" class="week">
              <button
                class="week__head"
                type="button"
                :aria-expanded="isWeekOpen(week.key)"
                @click="toggleWeek(week.key)"
              >
                <span class="week__arrow">{{ isWeekOpen(week.key) ? '▾' : '▸' }}</span>
                <span class="week__range">{{ weekRange(week) }}</span>
                <span v-if="weekCount(week)" class="week__count">
                  {{ weekCount(week) }} 节
                </span>
              </button>

              <div v-if="isWeekOpen(week.key)" class="week__body">
                <div v-for="day in week.days" :key="day.iso" class="week-day">
                  <div class="week-day__head">
                    <span class="week-day__weekday">{{ weekdayLabel(day.iso) }}</span>
                    <span>{{ shortDay(day.iso) }}</span>
                  </div>

                  <div
                    v-if="detailDayLessons(day.iso).length"
                    class="week-day__lessons"
                  >
                    <button
                      v-for="item in detailDayLessons(day.iso)"
                      :key="item.id"
                      class="week-lesson"
                      type="button"
                      @click="openLesson(item)"
                    >
                      <span class="week-lesson__time">
                        {{ formatTime(item.start_time) }}
                      </span>
                      <span class="week-lesson__class">{{ item.class_name }}</span>
                      <span class="week-lesson__teacher">{{ item.teacher_name }}</span>
                    </button>
                  </div>
                  <!-- 没课的那天：右边空白（用户 2026-12-23 定，不写「没有课」） -->
                </div>
              </div>
            </div>
          </div>

          <p v-if="!auth.isAdmin" class="hint">这里只有你自己的课</p>
        </template>
      </template>
    </div>

    <TabBar />
  </div>
</template>

<style scoped>
/* ── 月历网格 ──────────────────────────────────────────
   满宽（左右不留 padding）是为了格子宽度 —— 见「不套 .card」那条注释。
   400px 视口：368 − 12(gap) = 50.9px/格；375px：47.3px；360px：45.1px，
   都还在 44px 触控目标之上。 */
.calendar {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 2px;
  padding: 6px 0;
  border-radius: var(--radius);
  background: var(--color-surface);
  box-shadow: 0 2px 12px rgba(47, 62, 54, 0.06);
  /* 白底 + 圆角下，边格的方角会被切整齐 */
  overflow: hidden;
}

.calendar__weekday {
  padding: 4px 0;
  color: var(--color-text-muted);
  font-size: 12px;
  text-align: center;
}

/* 补位格。留个占位好让 grid 自动排布把日期推到正确的列上 */
.calendar__blank {
  display: block;
}

.calendar__day {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: var(--tap-min);
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--color-text);
  font-size: 14px;
  cursor: pointer;
}

.calendar__day:active {
  background: var(--color-primary-light);
}

/* 那天有课。注意页面底色本身就是 --color-primary-light，
   所以网格必须垫在白底上，否则这一档完全看不出来 */
.calendar__day--has {
  background: var(--color-primary-light);
}

/* 今天：数字着色加粗。和「有课」的底色叠加也不打架 */
.calendar__day--today {
  color: var(--color-primary-dark);
  font-weight: 700;
}

/* 选中：内描边。用 box-shadow 而不是 border —— 不占布局位、不推挤数字，
   而且**没课的那天也看得见**（光靠 --has 的底色是看不出选中的） */
.calendar__day--on {
  box-shadow: inset 0 0 0 2px var(--color-primary-dark);
}

.calendar__num {
  line-height: 1;
}

.calendar__count {
  position: absolute;
  right: 3px;
  bottom: 2px;
  color: var(--color-text-muted);
  font-size: 10px;
  line-height: 1;
}

@media (hover: hover) {
  .calendar__day:hover {
    background: var(--color-primary-light);
  }
}

/* ── 详情档：按周折叠，可同时展开多周 ─────────────────── */
.weeks {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.week {
  border-radius: var(--radius);
  background: var(--color-surface);
  box-shadow: 0 2px 12px rgba(47, 62, 54, 0.06);
  overflow: hidden;
}

.week__head {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  min-height: var(--tap-min);
  padding: 12px 14px;
  border: none;
  background: transparent;
  color: var(--color-text);
  font-size: 15px;
  text-align: left;
  cursor: pointer;
}

.week__head:active {
  background: var(--color-primary-light);
}

.week__arrow {
  flex: none;
  width: 14px;
  color: var(--color-text-muted);
  font-size: 12px;
}

.week__range {
  flex: 1;
  min-width: 0;
  font-weight: 600;
}

.week__count {
  flex: none;
  font-size: 12px;
  color: var(--color-text-muted);
}

.week__body {
  padding: 0 12px 10px;
}

.week-day + .week-day {
  margin-top: 10px;
}

.week-day__head {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 2px 2px 4px;
  color: var(--color-text-muted);
  font-size: 12px;
}

.week-day__weekday {
  font-weight: 600;
}

.week-day__lessons {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.week-lesson {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  min-height: var(--tap-min);
  padding: 6px 10px;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: var(--color-primary-light);
  color: var(--color-text);
  text-align: left;
  cursor: pointer;
}

.week-lesson:active {
  border-color: var(--color-primary-dark);
  background: var(--color-surface);
}

.week-lesson__time {
  flex: none;
  width: 42px;
  font-size: 14px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.week-lesson__class {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 14px;
}

.week-lesson__teacher {
  flex: none;
  max-width: 32%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--color-text-muted);
  font-size: 13px;
}

@media (hover: hover) {
  .week__head:hover {
    background: var(--color-primary-light);
  }
}
</style>
