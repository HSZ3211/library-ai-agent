<template>
  <div class="page">
    <div class="pagehead">
      <div>
        <div class="kicker">03 / MY LOANS</div>
        <h1>我的借阅</h1>
        <div class="sub">借阅台账 · 续借 30 天须在到期前 10 天内办理 · 文学类图书不可续借</div>
      </div>
      <div class="ph-right"><button class="btn" @click="$router.push('/credit')">查看信用账簿 →</button></div>
    </div>

    <div class="borrow-summary">
      <span>共 <b>{{ rows.length }}</b> 条借阅记录</span>
      <span>在借 <b>{{ activeCount }}</b> 册</span>
      <span>逾期 <b>{{ overdueCount }}</b> 本</span>
      <span>未缴欠款 <b>{{ fmtMoney(unpaidFine) }}</b></span>
      <span class="muted">到期前 10 天内可办理续借</span>
    </div>

    <div class="tabbar">
      <button v-for="tab in tabs" :key="tab.value" :class="{ on: status === tab.value }" @click="switchTab(tab.value)">
        {{ tab.label }}
      </button>
    </div>

    <div v-loading="loading">
      <table v-if="rows.length" class="ledger">
        <thead>
          <tr>
            <th>借阅号</th>
            <th style="width: 26%">图书 / 副本</th>
            <th>借出日</th>
            <th>应还日</th>
            <th>续借</th>
            <th>超期占用费</th>
            <th style="width: 170px">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="row.id">
            <td class="mono">{{ row.recordNo }}</td>
            <td class="book-cell">
              <b>{{ row.bookTitle }}</b>
              <span>{{ row.author }} · {{ row.barcode }} · {{ row.channel === 'ADMIN' ? '柜台' : '自助' }}</span>
            </td>
            <td class="mono">{{ row.borrowDate }}</td>
            <td>
              <span class="mono" :style="{ color: row.status === 'OVERDUE' ? 'var(--red)' : '' }">{{ row.dueDate }}</span>
              <div v-if="row.status === 'RETURNED'" class="small muted">已归还 {{ row.returnDate || '' }}</div>
              <div v-else-if="row.status === 'OVERDUE'" class="small" style="color: var(--red)">已逾期 {{ row.overdueDays || 0 }} 天</div>
              <div v-else class="small muted">剩余 {{ remainDays(row.dueDate) }} 天</div>
            </td>
            <td class="mono">{{ row.renewCount || 0 }} 次</td>
            <td>
              <template v-if="Number(row.fineAmount) > 0">
                <span class="mono" style="color: var(--red)">{{ fmtMoney(row.fineAmount) }}</span>
                <StatusTag :value="row.fineStatus" kind="fine" style="margin-left: 6px" />
              </template>
              <span v-else class="muted">—</span>
            </td>
            <td>
              <template v-if="['BORROWED', 'OVERDUE'].includes(row.status)">
                <div class="actions">
                  <button class="btn btn-sm" :disabled="!canRenew(row)" :title="renewHint(row)" @click="renew(row)">续借</button>
                  <button class="btn btn-sm btn-ink" @click="returnBook(row)">归还</button>
                </div>
                <div class="small muted" style="margin-top: 5px">{{ renewHint(row) }}</div>
              </template>
              <span v-else class="small muted">{{ statusText(row.status) }}</span>
            </td>
          </tr>
        </tbody>
      </table>
      <EmptyState v-else-if="!loading" text="暂无借阅记录" icon="Reading">
        <button class="btn btn-sm" @click="$router.push('/books')">去馆藏目录看看</button>
      </EmptyState>
    </div>

    <div class="rule-notes">
      <div><span>借期</span><div>本科生 30 天；研究生与教职工 90 天，文学类图书统一 30 天。</div></div>
      <div><span>续借</span><div>续借期限 30 天，须在到期前 10 天内办理，文学类图书不得续借。</div></div>
      <div><span>超期</span><div>超期占用费 0.10 元/天/本，累计不超过书价；逾期每天扣 2 分信用分，单次最多扣 20 分。</div></div>
      <div><span>锁定</span><div>学生读者欠款达 1 元、教职工读者达 5 元时自动锁定借阅权限，缴清欠款后恢复。</div></div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { myBorrows, renewBorrow, returnBorrow } from '../../api/borrow'
import { fmtMoney, today } from '../../utils/format'
import StatusTag from '../../components/StatusTag.vue'
import EmptyState from '../../components/EmptyState.vue'

const tabs = [
  { label: '全部', value: '' },
  { label: '借阅中', value: 'BORROWED' },
  { label: '已逾期', value: 'OVERDUE' },
  { label: '已归还', value: 'RETURNED' }
]
const status = ref('')
const rows = ref([])
const loading = ref(false)

const activeCount = computed(() => rows.value.filter((r) => ['BORROWED', 'OVERDUE'].includes(r.status)).length)
const overdueCount = computed(() => rows.value.filter((r) => r.status === 'OVERDUE').length)
const unpaidFine = computed(() => rows.value.reduce((sum, r) => sum + (r.fineStatus === 'UNPAID' ? Number(r.fineAmount || 0) : 0), 0))

function switchTab(value) {
  status.value = value
  load()
}

function statusText(value) {
  return { RETURNED: '已归还', OVERDUE: '已逾期', BORROWED: '借阅中' }[value] || value
}

function remainDays(dueDate) {
  const due = new Date(`${String(dueDate).slice(0, 10)}T00:00:00`).getTime()
  const now = new Date(`${today()}T00:00:00`).getTime()
  return Math.max(0, Math.round((due - now) / 86400000))
}

function canRenew(row) {
  return row.status === 'BORROWED' && remainDays(row.dueDate) <= 10
}

function renewHint(row) {
  if (row.status === 'OVERDUE') return '逾期不可续借'
  if (remainDays(row.dueDate) > 10) return '到期前 10 天内可续借'
  return '可续借 30 天（文学类除外）'
}

async function load() {
  loading.value = true
  try {
    const data = await myBorrows({ status: status.value || undefined })
    rows.value = data?.list || []
  } finally {
    loading.value = false
  }
}

async function renew(row) {
  try {
    await ElMessageBox.confirm(`确认续借《${row.bookTitle}》？应还日期将延长 30 天（须在到期前 10 天内办理，文学类图书不可续借）。`, '续借确认', { type: 'info' })
  } catch (e) { return }
  try {
    const updated = await renewBorrow(row.id)
    ElMessage.success(`续借成功，新的应还日期 ${updated.dueDate}`)
    load()
  } catch (e) { /* handled */ }
}

async function returnBook(row) {
  try {
    await ElMessageBox.confirm(`确认归还《${row.bookTitle}》？`, '归还确认', { type: 'warning' })
  } catch (e) { return }
  try {
    const updated = await returnBorrow(row.id)
    ElMessage.success(`归还成功${Number(updated.fineAmount) > 0 ? `，产生超期占用费 ${fmtMoney(updated.fineAmount)}` : ''}`)
    load()
  } catch (e) { /* handled */ }
}

onMounted(load)
</script>
