<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { listClasses } from '@/api/classes'
import { listStudents } from '@/api/students'
import AppHeader from '@/components/AppHeader.vue'
import TabBar from '@/components/TabBar.vue'
import { usePagination, PAGE_SIZE, PAGE_SIZE_OPTIONS } from '@/composables/pagination'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

const students = ref([])
const classes = ref([])

// 从班级详情跳过来时会带 ?class_id=，直接就把筛选条件带上
const classId = ref(route.query.class_id ? Number(route.query.class_id) : '')
const keyword = ref('')
const showInactive = ref(false)

const loading = ref(true)
const error = ref('')

/**
 * 默认一页 5 个（用户 2026-11-27 定），可切 5 / 10 / 全部（2026-12-09 加）。
 * 页码在 `?page=`、每页条数在 `?size=`，刷新/返回都还在。
 */
const {
  page,
  totalPages,
  pageItems,
  pageSize,
  setPageSize,
  goPage,
  resetPage,
} = usePagination(students)

/** 条数选项只在「超过 5 个」或「用户主动选了非默认值」时出现 */
const showPager = computed(
  () => students.value.length > PAGE_SIZE || pageSize.value !== PAGE_SIZE,
)

async function load() {
  loading.value = true
  error.value = ''
  try {
    students.value = await listStudents({
      q: keyword.value.trim(),
      classId: classId.value === '' ? undefined : classId.value,
      isActive: showInactive.value ? undefined : true,
    })
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

/**
 * 换筛选条件要回第 1 页 —— 不然搜完还停在第 3 页、结果只有 2 条就是一张空白页。
 * ⚠️ 不能在 `load()` 里 reset：进页面 / 刷新也会走 load()，那样「刷新还在第 2 页」就废了。
 */
function reloadFromFirstPage() {
  resetPage()
  load()
}

onMounted(async () => {
  try {
    classes.value = await listClasses()
  } catch {
    // 班级列表只是筛选下拉的选项，拉不到不影响看学生，
    // 所以这里不设 error —— 为主列表让路，别让用户以为整页都挂了
  }
  await load()
})

watch([classId, showInactive], reloadFromFirstPage)
</script>

<template>
  <!-- ⚠️ 必须带 `page--tabbed`：底栏是 fixed 的、不占文档流，
       少了它最后一行学生会被压在底栏底下（用户 2026-11-25 报的 bug 011）。 -->
  <div class="page page--top page--tabbed">
    <div class="page__inner">
      <!-- 一级页面，没有「上一页」可退 -->
      <AppHeader title="学生" :back="false">
        <template #actions>
          <button
            v-if="auth.isAdmin"
            class="btn btn--sm"
            type="button"
            @click="router.push({ name: 'student-new' })"
          >
            新建
          </button>
        </template>
      </AppHeader>

      <p v-if="error" class="alert">{{ error }}</p>

      <!-- 搜索走 submit 而不是每次敲字都请求：一个是省流量，
           另一个是手机上输入法组字期间会触发一串没意义的中间态查询 -->
      <form class="card" @submit.prevent="reloadFromFirstPage">
        <div class="field">
          <label class="field__label" for="q">搜索</label>
          <input
            id="q"
            v-model="keyword"
            class="field__input"
            type="search"
            placeholder="姓名或手机号"
          />
        </div>

        <div class="field">
          <label class="field__label" for="class">按班级筛选</label>
          <select id="class" v-model="classId" class="field__select">
            <option value="">全部班级</option>
            <option v-for="klass in classes" :key="klass.id" :value="klass.id">
              {{ klass.name }}
            </option>
          </select>
        </div>

        <label class="checkbox">
          <input v-model="showInactive" type="checkbox" />
          <span>显示已停用</span>
        </label>

        <button class="btn" type="submit">搜索</button>
      </form>

      <p v-if="loading" class="hint">加载中…</p>

      <p v-else-if="!students.length" class="empty">没有符合条件的学生</p>

      <div v-else class="list">
        <button
          v-for="student in pageItems"
          :key="student.id"
          class="list__item"
          type="button"
          @click="router.push({ name: 'student-detail', params: { id: student.id } })"
        >
          <div class="row">
            <p class="list__title">{{ student.name }}</p>
            <span v-if="!student.is_active" class="tag tag--muted">已停用</span>
          </div>
          <p class="list__meta">
            剩 <strong>{{ student.remaining_hours }}</strong> 课时
            <template v-if="student.phone"> · {{ student.phone }}</template>
          </p>
        </button>
      </div>

      <!-- 默认一页 5 个，可切 5 / 10 / 全部（用户 2026-12-09 加） -->
      <div v-if="!loading && students.length && showPager" class="pager pager--stack">
        <div class="pager__row">
          <span class="pager__label">每页</span>
          <div class="segmented">
            <button
              v-for="option in PAGE_SIZE_OPTIONS"
              :key="option.value"
              class="segmented__btn"
              :class="{ 'segmented__btn--on': pageSize === option.value }"
              type="button"
              @click="setPageSize(option.value)"
            >
              {{ option.label }}
            </button>
          </div>
        </div>

        <div v-if="totalPages > 1" class="pager__row">
          <button
            class="btn btn--ghost btn--sm"
            type="button"
            :disabled="page === 1"
            @click="goPage(-1)"
          >
            上一页
          </button>
          <span class="pager__info">
            第 {{ page }} / {{ totalPages }} 页 · 共 {{ students.length }} 人
          </span>
          <button
            class="btn btn--ghost btn--sm"
            type="button"
            :disabled="page === totalPages"
            @click="goPage(1)"
          >
            下一页
          </button>
        </div>
        <p v-else class="pager__info">共 {{ students.length }} 人</p>
      </div>
    </div>

    <TabBar />
  </div>
</template>
