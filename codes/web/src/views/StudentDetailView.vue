<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import {
  addStudentHours,
  deactivateStudent,
  exportStudentLessons,
  getStudent,
  updateStudent,
} from '@/api/students'
import AppHeader from '@/components/AppHeader.vue'
import TabBar from '@/components/TabBar.vue'
import { confirmAction } from '@/composables/confirm'
import { useAuthStore } from '@/stores/auth'
import { formatDateTime } from '@/utils/date'
import { saveBlob } from '@/utils/download'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

const studentId = Number(route.params.id)

const detail = ref(null)
const loading = ref(true)
const error = ref('')
const notice = ref('')
const busy = ref(false)
/** 导出上课记录中 —— 只锁那个按钮 */
const downloadingRecords = ref(false)

/** 记账面板。默认「充值」—— 那是 99% 的用法，调整是纠错才用的。 */
const charging = ref(false)
const form = ref({ type: 'purchase', amount: '', note: '' })

const TXN_LABELS = {
  purchase: '充值',
  consume: '上课扣除',
  adjust: '调整',
}

const isAdjust = computed(() => form.value.type === 'adjust')

async function load() {
  loading.value = true
  error.value = ''
  try {
    detail.value = await getStudent(studentId)
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)

function openCharge() {
  charging.value = true
  error.value = ''
  notice.value = ''
  form.value = { type: 'purchase', amount: '', note: '' }
}

async function submitCharge() {
  // ★ 两条提示是**互斥**的：上一次「已充值」还挂在屏幕上、下面又冒一条红字，
  //   看着像「充值成功的同时又失败了」（用户 2026-11-25 报的 C11）。
  //   所以每次动手之前两条都清掉，不管这次走的是哪条分支。
  error.value = ''
  notice.value = ''

  const amount = Number(form.value.amount)
  if (!form.value.amount || !Number.isFinite(amount) || amount === 0) {
    error.value = isAdjust.value ? '请填写调整数量' : '请填写充值数量'
    return
  }
  if (!isAdjust.value && amount < 0) {
    error.value = '充值数量必须大于 0'
    return
  }
  // 后端也拦（400），这里先拦一道，省得白跑一趟还看不清是哪个字段的错
  if (isAdjust.value && !form.value.note.trim()) {
    error.value = '调整必须填写备注（说清为什么要改）'
    return
  }

  busy.value = true
  try {
    await addStudentHours(studentId, {
      type: form.value.type,
      amount,
      note: form.value.note.trim(),
    })
    await load()
    notice.value = isAdjust.value ? '已调整课时' : `已充值 ${amount} 课时`
    charging.value = false
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

/**
 * 停用 / 启用。
 *
 * ⚠️ 两条路走的是**不同接口**：停用是 `DELETE`（后端语义是软删），
 *    启用只能走 `PATCH is_active=true` —— 没有 `DELETE` 的反操作。
 */
async function toggleActive() {
  const turningOff = detail.value.is_active

  if (turningOff) {
    const ok = await confirmAction({
      title: '停用学生',
      message:
        `确定停用「${detail.value.name}」？\n` +
        '停用后不会再出现在默认名单里，但资料和课时流水都保留着。',
      confirmText: '停用',
    })
    if (!ok) return
  }

  error.value = ''
  notice.value = '' // 同上：别让上一次的成功提示留在新错误上面
  try {
    if (turningOff) await deactivateStudent(studentId)
    else await updateStudent(studentId, { is_active: true })

    await load()
    notice.value = turningOff ? '已停用' : '已启用'
  } catch (e) {
    error.value = e.message
  }
}

/**
 * 导出上课记录（.xlsx）。
 *
 * 只含**已完成**的课；请假 / 缺勤也列出来并标明状态。
 * 没有记录时后端 400，把原话显示出来就行 —— 不生成空表。
 */
async function downloadRecords() {
  error.value = ''
  notice.value = ''
  downloadingRecords.value = true
  try {
    const { blob, filename } = await exportStudentLessons(studentId)
    saveBlob(blob, filename || `${detail.value.name}_上课记录.xlsx`)
    notice.value = '上课记录已开始下载，请到「下载」里查看'
  } catch (e) {
    error.value = e.message
  } finally {
    downloadingRecords.value = false
  }
}

/** 金额显示：负数带减号，正数补个 +，一眼看出是进还是出 */
function signed(amount) {
  return amount > 0 ? `+${amount}` : String(amount)
}
</script>

<template>
  <div class="page page--top page--tabbed">
    <div class="page__inner">
      <AppHeader :title="detail?.name || '学生'" to="/students">
        <template #actions>
          <button
            v-if="auth.isAdmin && detail"
            class="btn btn--sm btn--ghost"
            type="button"
            @click="router.push({ name: 'student-edit', params: { id: studentId } })"
          >
            编辑
          </button>
        </template>
      </AppHeader>

      <p v-if="error" class="alert">{{ error }}</p>
      <p v-if="notice" class="notice">{{ notice }}</p>
      <p v-if="loading" class="hint">加载中…</p>

      <template v-else-if="detail">
        <div class="card">
          <div class="row">
            <span>剩余课时</span>
            <strong class="balance">{{ detail.remaining_hours }}</strong>
          </div>
          <div class="row">
            <span>性别</span>
            <span>{{ detail.gender || '—' }}</span>
          </div>
          <div class="row">
            <span>是否成年</span>
            <span>{{ detail.is_adult === null ? '—' : detail.is_adult ? '是' : '否' }}</span>
          </div>
          <div class="row">
            <span>级别</span>
            <span>{{ detail.level || '—' }}</span>
          </div>
          <div class="row">
            <span>手机号</span>
            <span>{{ detail.phone || '—' }}</span>
          </div>
          <div class="row">
            <span>状态</span>
            <span>
              <span v-if="!detail.is_active" class="tag tag--muted">已停用</span>
              <span v-else class="tag">在册</span>
            </span>
          </div>
          <p v-if="detail.note" class="list__meta">{{ detail.note }}</p>
        </div>

        <div v-if="auth.isAdmin && !charging" class="toolbar">
          <button class="btn" type="button" @click="openCharge">充值 / 调整</button>
        </div>

        <div v-if="charging" class="card">
          <div class="field">
            <label class="field__label" for="type">类型</label>
            <select id="type" v-model="form.type" class="field__select">
              <option value="purchase">充值</option>
              <option value="adjust">调整</option>
            </select>
            <p class="field__hint">
              <template v-if="isAdjust">
                纠错用的，正数为加课时，负数为减课时，必须写清原因。
              </template>
              <template v-else> 买课时。扣课时不在这里，走「完成上课」。 </template>
            </p>
          </div>

          <div class="field">
            <label class="field__label" for="amount">数量</label>
            <input
              id="amount"
              v-model="form.amount"
              class="field__input"
              type="number"
              inputmode="decimal"
              step="0.05"
              :placeholder="isAdjust ? '可为负数，例如 -2' : '例如 10'"
            />
          </div>

          <div class="field">
            <label class="field__label" for="note">
              备注{{ isAdjust ? '（必填）' : '' }}
            </label>
            <input
              id="note"
              v-model="form.note"
              class="field__input"
              type="text"
              placeholder=""
            />
          </div>

          <div class="toolbar">
            <button class="btn" type="button" :disabled="busy" @click="submitCharge">
              确认
            </button>
            <button class="btn btn--ghost" type="button" @click="charging = false">
              取消
            </button>
          </div>
        </div>

        <!-- 所属班级 -->
        <p class="section">所属班级</p>

        <p v-if="!detail.classes.length" class="empty">还没有加入任何班级</p>

        <div v-else class="list">
          <button
            v-for="klass in detail.classes"
            :key="klass.id"
            class="list__item"
            type="button"
            @click="router.push({ name: 'class-detail', params: { id: klass.id } })"
          >
            <div class="row">
              <p class="list__title">{{ klass.name }}</p>
              <span class="tag">{{ klass.class_type }}</span>
            </div>
            <p class="list__meta">¥{{ klass.rate }}/课时</p>
          </button>
        </div>

        <!-- 出勤统计 -->
        <p class="section">出勤统计</p>

        <div class="stats">
          <div class="stat">
            <div class="stat__value">{{ detail.attendance.present }}</div>
            <div class="stat__label">出勤</div>
          </div>
          <div class="stat">
            <div class="stat__value">{{ detail.attendance.leave }}</div>
            <div class="stat__label">请假</div>
          </div>
          <div class="stat">
            <div class="stat__value">{{ detail.attendance.absent }}</div>
            <div class="stat__label">缺勤</div>
          </div>
        </div>
        <!--
          ⚠️ 这里**不要**写死扣课时的口径：1对1 / 1对2 只扣出勤，其他班型全员扣，
          而且一个学生可能同时在两种班型里，按学生维度根本说不出一句通用的话。
          真正带口径的提示在课程详情页（按 lesson.class_type 动态生成）。
          这里只说「这三个数不影响余额」，永远是实话。
        -->
        <p class="hint">
          这三个数只做统计，不影响余额 —— 每节课扣不扣、扣多少，看那节课的班型和考勤。
        </p>

        <!-- 上课记录导出（2026-12-09 试运行反馈） -->
        <p class="section">上课记录</p>

        <div class="toolbar">
          <button
            class="btn btn--ghost"
            type="button"
            :disabled="downloadingRecords"
            @click="downloadRecords"
          >
            {{ downloadingRecords ? '正在导出…' : '导出上课记录（Excel）' }}
          </button>
        </div>
        <p class="hint">
          导出这个学生所有已上完的课：日期、星期、开始时间、课时、班级、班型、
          任课老师、出勤、上课内容。请假 / 缺勤也会列出来并标明状态。
        </p>

        <!-- 课时流水 -->
        <p class="section">课时流水</p>

        <p v-if="!detail.transactions.length" class="empty">还没有任何流水</p>

        <div v-else class="list">
          <div v-for="txn in detail.transactions" :key="txn.id" class="list__item">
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

        <template v-if="auth.isAdmin">
          <div class="toolbar">
            <button class="btn btn--ghost" type="button" @click="toggleActive">
              {{ detail.is_active ? '停用学生' : '启用学生' }}
            </button>
          </div>
          <p class="hint">
            停用是软删：资料和课时流水都留着，以后还能查，也能再启用回来。
          </p>
        </template>
      </template>
    </div>

    <TabBar />
  </div>
</template>

<style scoped>
/* 余额 / 流水金额：比正文重一档，扫一眼就能看到 */
.balance,
.amount {
  font-size: 18px;
}

/* 扣课时。用 danger 那组「深字」而不是新引一个红色相 */
.amount--out {
  color: var(--color-danger-text);
}
</style>
