<template>
  <div class="page">
    <div class="pagehead">
      <div>
        <div class="kicker">ADMIN / RESERVATIONS</div>
        <h1>预约监控</h1>
        <div class="sub">查看每日座位预约、签到情况，必要时强制取消 · 开始后 30 分钟内未签到判定爽约并扣 10 分</div>
      </div>
      <div class="ph-right"><button class="btn btn-sm" @click="load">刷新</button></div>
    </div>

    <div class="search-row">
      <div class="search-box">
        <span class="sb-prefix">检索</span>
        <input v-model="keyword" placeholder="学号 / 姓名 / 预约号" @keyup.enter="search(1)">
      </div>
      <input v-model="date" type="date" class="date-input" @change="search(1)">
      <select v-model="roomId" @change="search(1)">
        <option value="">全部房间</option>
        <option v-for="room in rooms" :key="room.id" :value="room.id">{{ room.name }}</option>
      </select>
      <select v-model="status" @change="search(1)">
        <option value="">全部状态</option>
        <option value="PENDING">待签到</option>
        <option value="CHECKED_IN">使用中</option>
        <option value="COMPLETED">已完成</option>
        <option value="CANCELLED">已取消</option>
        <option value="NO_SHOW">爽约</option>
      </select>
      <button class="btn btn-ink" style="padding: 0 24px" @click="search(1)">检索</button>
    </div>

    <div class="borrow-summary">
      <span>共 <b>{{ total }}</b> 条预约记录</span>
      <span>日期 <b class="mono">{{ date || '全部' }}</b></span>
      <span class="muted">强制作废会释放座位并通知读者 · 签到码为 6 位数字</span>
    </div>

    <div v-loading="loading">
      <div v-if="rows.length" class="ticket-grid">
        <div v-for="row in rows" :key="row.id" class="ticket" :class="{ checked: row.status === 'CHECKED_IN' }">
          <div class="ticket-date">
            <div class="td-big">{{ dayOf(row.reserveDate) }}</div>
            <div class="td-m">{{ monthOf(row.reserveDate) }} 月 · {{ weekdayOf(row.reserveDate) }}</div>
            <div class="td-t">{{ timeOf(row.startTime) }}<br>{{ timeOf(row.endTime) }}</div>
          </div>
          <div class="ticket-main">
            <div class="room">{{ row.roomName }}<span class="seatno">{{ row.seatNo }}</span></div>
            <div class="ticket-meta">
              <div><span>预约号</span><b class="mono">{{ row.reservationNo }}</b></div>
              <div><span>读者</span><b>{{ row.userName || '-' }} · <span class="mono">{{ row.userNo }}</span></b></div>
              <div><span>时段</span><b class="mono">{{ timeOf(row.startTime) }}–{{ timeOf(row.endTime) }} · 第 {{ row.startSlot }}–{{ row.endSlot }} 段</b></div>
              <div v-if="row.checkinTime"><span>签到</span><b class="mono">{{ timeOf(row.checkinTime) }}</b></div>
              <div v-else><span>签到</span><b class="muted">未签到</b></div>
            </div>
          </div>
          <div class="ticket-stub">
            <StatusTag :value="row.status" kind="reservation" />
            <template v-if="row.checkinCode">
              <div class="code-label">签到码 / CODE</div>
              <div class="code" style="font-size: 20px">{{ row.checkinCode }}</div>
            </template>
            <button
              v-if="['PENDING', 'CHECKED_IN'].includes(row.status)"
              class="btn btn-sm"
              @click="cancel(row)"
            >强制取消</button>
          </div>
        </div>
      </div>
      <EmptyState v-else-if="!loading" text="该条件下暂无预约" icon="Calendar" />
    </div>

    <div v-if="total > size" class="pager" style="justify-content: flex-end">
      <el-pagination v-model:current-page="page" :page-size="size" :total="total" layout="total, prev, pager, next" background @current-change="load" />
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { adminCancelReservation, adminReservations } from '../../api/admin'
import { listRooms } from '../../api/room'
import { today } from '../../utils/format'
import StatusTag from '../../components/StatusTag.vue'
import EmptyState from '../../components/EmptyState.vue'

const rows = ref([])
const rooms = ref([])
const total = ref(0)
const page = ref(1)
const size = ref(10)
const date = ref(today())
const roomId = ref('')
const status = ref('')
const keyword = ref('')
const loading = ref(false)

function dayOf(value) { return String(value || '').slice(8, 10) || '--' }
function monthOf(value) { return String(value || '').slice(5, 7) || '-' }
function weekdayOf(value) {
  const d = new Date(`${String(value || '').slice(0, 10)}T00:00:00`)
  return Number.isNaN(d.getTime()) ? '' : ['周日', '周一', '周二', '周三', '周四', '周五', '周六'][d.getDay()]
}
function timeOf(value) { return value ? String(value).slice(11, 16) : '--:--' }

async function load() {
  loading.value = true
  try {
    const data = await adminReservations({
      date: date.value || undefined,
      roomId: roomId.value || undefined,
      status: status.value || undefined,
      keyword: keyword.value || undefined,
      page: page.value,
      size: size.value
    })
    rows.value = data?.list || []
    total.value = data?.total || 0
  } finally {
    loading.value = false
  }
}

function search(nextPage = 1) {
  page.value = nextPage
  load()
}

async function cancel(row) {
  try {
    await ElMessageBox.confirm(
      `确认强制取消 ${row.userName || row.userNo} 在 ${row.reserveDate} 的预约？`,
      '强制取消',
      { type: 'warning' }
    )
  } catch (e) { return }
  try {
    await adminCancelReservation(row.id)
    ElMessage.success('预约已取消')
    load()
  } catch (e) { /* handled */ }
}

onMounted(async () => {
  load()
  try {
    rooms.value = await listRooms()
  } catch (e) {
    rooms.value = []
  }
})
</script>

<style scoped>
.date-input {
  border: 1px solid var(--line); background: var(--paper-3);
  padding: 0 12px; font-size: 12.5px; color: var(--ink); outline: none;
  min-height: 38px; font-family: var(--mono);
}
</style>
