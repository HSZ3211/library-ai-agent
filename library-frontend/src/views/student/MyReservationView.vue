<template>
  <div class="page">
    <div class="pagehead">
      <div>
        <div class="kicker">05 / RESERVATIONS</div>
        <h1>我的预约</h1>
        <div class="sub">签到码在预约开始时生效，开始后 30 分钟内完成签到 · 开始前可自行取消</div>
      </div>
      <div class="ph-right"><button class="btn btn-ink" @click="$router.push('/rooms')">去预约座位 →</button></div>
    </div>

    <div class="tabbar">
      <button v-for="tab in tabs" :key="tab.value" :class="{ on: status === tab.value }" @click="status = tab.value">
        {{ tab.label }}<em>{{ tab.count }}</em>
      </button>
    </div>

    <div v-loading="loading">
      <div v-if="tickets.length" class="ticket-grid">
        <div v-for="row in tickets" :key="row.id" class="ticket" :class="{ checked: row.status === 'CHECKED_IN' }">
          <div class="ticket-date">
            <div class="td-big">{{ dayOf(row.reserveDate) }}</div>
            <div class="td-m">{{ monthOf(row.reserveDate) }} 月 · {{ weekdayOf(row.reserveDate) }}</div>
            <div class="td-t">{{ timeOf(row.startTime) }}<br>{{ timeOf(row.endTime) }}</div>
          </div>
          <div class="ticket-main">
            <div class="room">{{ row.roomName }}<span class="seatno">{{ row.seatNo }}</span></div>
            <div class="ticket-meta">
              <div><span>预约号</span><b class="mono">{{ row.reservationNo }}</b></div>
              <div><span>时段</span><b class="mono">{{ timeOf(row.startTime) }}–{{ timeOf(row.endTime) }} · 第 {{ row.startSlot }}–{{ row.endSlot }} 段</b></div>
              <div v-if="row.status === 'PENDING'"><span>签到窗口</span><b class="mono">{{ timeOf(row.startTime) }}–{{ addMinutes(row.startTime, 30) }}</b></div>
              <div v-else><span>签到时间</span><b class="mono">{{ fmtDateTime(row.checkinTime) }}</b></div>
            </div>
          </div>
          <div class="ticket-stub">
            <template v-if="row.status === 'PENDING'">
              <div class="code-label">签到码 / CODE</div>
              <div class="code">{{ row.checkinCode }}</div>
              <button class="btn btn-sm btn-ink" @click="openCheckin(row)">签到</button>
              <button class="btn btn-sm" @click="cancel(row)">取消预约</button>
            </template>
            <template v-else>
              <div class="code-label">已签到</div>
              <div class="code">· · ·</div>
              <span class="small muted">使用至 {{ timeOf(row.endTime) }}</span>
              <button class="btn btn-sm" @click="cancel(row)">取消预约</button>
            </template>
          </div>
          <span class="stamp" :class="{ blue: row.status === 'CHECKED_IN' }">{{ row.status === 'CHECKED_IN' ? '使用中' : '待签到' }}</span>
        </div>
      </div>

      <EmptyState v-if="!tickets.length && !loading && !history.length && status === ''" text="暂无预约记录，去选一个安静的位置吧" icon="Calendar">
        <button class="btn btn-sm" @click="$router.push('/rooms')">选座预约</button>
      </EmptyState>
      <EmptyState v-else-if="!tickets.length && !loading && status === '' && history.length" text="当前没有待使用的预约" icon="Calendar" />

      <div v-if="history.length" class="history-head">
        <h3>{{ status === '' ? '历史记录' : '预约记录' }}</h3>
        <span class="small muted">共 {{ history.length }} 条</span>
      </div>
      <table v-if="history.length" class="ledger">
        <thead>
          <tr><th>预约号</th><th>房间 / 座位</th><th>日期</th><th>时段</th><th>状态</th><th>说明</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in history" :key="row.id">
            <td class="mono">{{ row.reservationNo }}</td>
            <td>{{ row.roomName }} · {{ row.seatNo }}</td>
            <td class="mono">{{ row.reserveDate }}</td>
            <td class="mono">{{ timeOf(row.startTime) }}–{{ timeOf(row.endTime) }}</td>
            <td><StatusTag :value="row.status" kind="reservation" /></td>
            <td class="muted small">{{ historyNote(row) }}</td>
          </tr>
        </tbody>
      </table>

      <div v-if="status === 'PENDING' && !tickets.length && !loading" class="soft-empty">暂无待签到的预约</div>
    </div>

    <div class="home-foot">
      <span>取消规则：预约开始时间之前可自行取消；开始之后需联系馆员处理</span>
      <span>签到码为 6 位数字，仅在“我的预约”中显示</span>
      <span>开始后 30 分钟内未签到判定爽约，扣 10 分信用</span>
    </div>

    <el-dialog v-model="checkinVisible" title="签到" width="400px">
      <p class="muted" style="font-size: 13px">
        {{ checkingRow?.roomName }} · {{ checkingRow?.seatNo }}<br>
        {{ checkingRow?.reserveDate }} {{ timeOf(checkingRow?.startTime) }} 开始
      </p>
      <el-input v-model="checkinCode" maxlength="6" placeholder="请输入 6 位签到码" style="margin-top: 14px" @keyup.enter="doCheckin">
        <template #prefix><el-icon><Key /></el-icon></template>
      </el-input>
      <div class="muted" style="font-size: 11px; margin-top: 8px">签到需在开始时间前后 30 分钟窗口内完成。</div>
      <template #footer>
        <el-button @click="checkinVisible = false">取消</el-button>
        <el-button type="primary" :loading="checking" @click="doCheckin">确认签到</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { cancelReservation, checkin, myReservations } from '../../api/reservation'
import { fmtDateTime } from '../../utils/format'
import StatusTag from '../../components/StatusTag.vue'
import EmptyState from '../../components/EmptyState.vue'

const status = ref('')
const allRows = ref([])
const loading = ref(false)
const checkinVisible = ref(false)
const checking = ref(false)
const checkingRow = ref(null)
const checkinCode = ref('')

const tabs = computed(() => [
  { label: '全部', value: '', count: allRows.value.length },
  { label: '待签到', value: 'PENDING', count: allRows.value.filter((r) => r.status === 'PENDING').length },
  { label: '使用中', value: 'CHECKED_IN', count: allRows.value.filter((r) => r.status === 'CHECKED_IN').length },
  { label: '已完成', value: 'COMPLETED', count: allRows.value.filter((r) => r.status === 'COMPLETED').length },
  { label: '已取消', value: 'CANCELLED', count: allRows.value.filter((r) => r.status === 'CANCELLED').length },
  { label: '爽约', value: 'NO_SHOW', count: allRows.value.filter((r) => r.status === 'NO_SHOW').length }
])

const filteredRows = computed(() => status.value ? allRows.value.filter((r) => r.status === status.value) : allRows.value)
const tickets = computed(() => filteredRows.value.filter((r) => ['PENDING', 'CHECKED_IN'].includes(r.status)))
const history = computed(() => filteredRows.value.filter((r) => !['PENDING', 'CHECKED_IN'].includes(r.status)))

function dayOf(value) { return String(value || '').slice(8, 10) || '--' }
function monthOf(value) { return String(value || '').slice(5, 7) || '-' }
function weekdayOf(value) {
  const d = new Date(`${String(value || '').slice(0, 10)}T00:00:00`)
  return Number.isNaN(d.getTime()) ? '' : ['周日', '周一', '周二', '周三', '周四', '周五', '周六'][d.getDay()]
}
function timeOf(value) { return value ? String(value).slice(11, 16) : '--:--' }
function addMinutes(value, minutes) {
  if (!value) return '--:--'
  const d = new Date(String(value).replace(' ', 'T'))
  if (Number.isNaN(d.getTime())) return '--:--'
  d.setMinutes(d.getMinutes() + minutes)
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}
function historyNote(row) {
  if (row.status === 'NO_SHOW') return '超过 30 分钟未签到，扣 10 分信用'
  if (row.status === 'CANCELLED') return '开始前取消，座位已释放'
  if (row.checkinTime) return `签到 ${String(row.checkinTime).slice(11, 16)} · 按时签到 +1 分`
  return '已结束'
}

async function load() {
  loading.value = true
  try {
    const data = await myReservations()
    allRows.value = data?.list || []
  } finally {
    loading.value = false
  }
}

function openCheckin(row) {
  checkingRow.value = row
  checkinCode.value = row.checkinCode || ''
  checkinVisible.value = true
}

async function doCheckin() {
  if (!checkinCode.value) return ElMessage.warning('请输入签到码')
  checking.value = true
  try {
    await checkin(checkingRow.value.id, { code: checkinCode.value })
    ElMessage.success('签到成功，祝你学习顺利')
    checkinVisible.value = false
    await load()
  } catch (e) {
    // interceptor shows reason
  } finally {
    checking.value = false
  }
}

async function cancel(row) {
  try {
    await ElMessageBox.confirm(
      `确认取消 ${row.reserveDate} ${timeOf(row.startTime)} 的预约？取消后座位将被释放。`,
      '取消预约',
      { type: 'warning' }
    )
  } catch (e) { return }
  try {
    await cancelReservation(row.id)
    ElMessage.success('预约已取消')
    load()
  } catch (e) { /* handled */ }
}

onMounted(load)
</script>
