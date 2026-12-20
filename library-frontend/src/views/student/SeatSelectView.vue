<template>
  <div class="page">
    <div class="pagehead">
      <div>
        <div class="kicker">04 / READING ROOM</div>
        <h1>自习空间</h1>
        <div class="sub">今天起 7 天内可预约 · 08:00—22:00 共 14 个整点时段 · 选择时段与座位完成预约</div>
      </div>
      <div class="ph-right">
        <button class="btn btn-sm" @click="$router.push('/rooms')">← 全部自习空间</button>
        <span class="tag">每日最多 2 次 / 6 段</span>
        <span class="tag red">爽约扣 10 分</span>
      </div>
    </div>

    <!-- 日期卡片 -->
    <div class="date-cards">
      <button
        v-for="day in dateOptions"
        :key="day.value"
        class="date-card"
        :class="{ on: date === day.value }"
        @click="chooseDate(day.value)"
      >
        <div class="dc-top">
          <span>{{ day.label }}</span>
          <em v-if="day.isToday">今天</em>
        </div>
        <div class="dc-week">{{ day.week }}</div>
      </button>
    </div>

    <!-- 时段选择 -->
    <section class="slot-card">
      <div class="slot-head">
        <div>
          <h3>选择时段</h3>
          <p>最多连续 4 个时段，点击可重新选择范围</p>
        </div>
        <span class="picked-badge">已选 {{ endSlot - startSlot + 1 }} 段 · {{ timeRangeText }}</span>
      </div>
      <div class="slot-grid">
        <button
          v-for="slot in slotList"
          :key="slot.index"
          class="slot-btn"
          :class="{ on: isPicked(slot.index), disabled: !slot.enabled }"
          :disabled="!slot.enabled"
          @click="pickSlot(slot.index)"
        >
          <b>{{ slot.start }}</b>
          <span>{{ slot.end }}</span>
        </button>
      </div>
    </section>

    <!-- 座位图 -->
    <section class="seat-card">
      <div class="seat-head">
        <div>
          <h3>{{ room.name || '自习室' }}</h3>
          <p>{{ fmtTime(room.openStart) }}–{{ fmtTime(room.openEnd) }} · 余 {{ freeCount }} / {{ seats.length }} 座 · 开放型自习区，禁止饮食与占座</p>
        </div>
        <span class="date-pill">{{ dateLabel }}</span>
      </div>

      <div class="seat-map-box" v-loading="loadingMap">
        <div class="seat-cardinal">讲台 / 入口</div>
        <div class="seat-plan">
          <div v-for="row in seatRows" :key="row.label" class="seat-row">
            <span class="row-letter">{{ row.label }}</span>
            <div class="seat-row-grid">
              <button
                v-for="seat in row.seats"
                :key="seat.id"
                class="seat-btn"
                :class="seatClass(seat)"
                :style="seat.colNo === 4 ? { marginLeft: '18px' } : null"
                :disabled="seatDisabled(seat)"
                :title="seatTitle(seat)"
                @click="selectSeat(seat)"
              >
                {{ seatLabel(seat) }}
              </button>
            </div>
          </div>
          <EmptyState v-if="!loadingMap && !seats.length" text="该日期暂无可展示的座位" icon="School" />
        </div>
      </div>

      <div class="seat-legend">
        <span><i class="lg lg-free"></i>可预约</span>
        <span><i class="lg lg-sel"></i>已选中</span>
        <span><i class="lg lg-busy"></i>已占用</span>
        <span><i class="lg lg-off"></i>不可用 / 已过时段</span>
        <button class="link" style="margin-left: auto" :disabled="!freeCount" @click="autoPick">自动选择空位</button>
      </div>

      <div class="seat-submit">
        <div class="summary">
          <span class="sm-title">预约信息</span>
          <span>读者 <b>{{ readerLabel }}</b></span>
          <span>日期 <b class="mono">{{ date }} {{ weekdayOf(date) }}</b></span>
          <span>时段 <b class="mono">{{ timeRangeText }}（第 {{ startSlot }}–{{ endSlot }} 段）</b></span>
          <span>座位 <b class="mono">{{ selectedSeat?.seatNo || '未选择' }}</b></span>
        </div>
        <div class="actions">
          <button class="btn" @click="askAI">让小渡帮我约</button>
          <button class="btn btn-ink" :disabled="!selectedSeat || submitting" @click="submit()">
            {{ submitting ? '提交中…' : '提交预约 →' }}
          </button>
        </div>
      </div>

      <div class="home-foot" style="margin-top: 12px">
        <span>开始前可自行取消，开始后请联系馆员</span>
        <span>每天最多 2 次、累计 6 个时段</span>
        <span>开始后 30 分钟内凭 6 位签到码签到，逾期未签到扣 10 分</span>
      </div>
    </section>

    <el-dialog v-model="conflictVisible" title="该座位已被预约" width="430px">
      <p class="muted" style="margin-bottom: 14px">换一个备选座位即可继续提交：</p>
      <div class="flex wrap">
        <button v-for="alt in alternatives" :key="alt.seatId" class="btn btn-sm" @click="chooseAlternative(alt)">{{ alt.seatNo }}</button>
      </div>
      <template #footer><el-button @click="conflictVisible = false">取消</el-button></template>
    </el-dialog>

    <el-dialog v-model="resultVisible" title="预约成功" width="430px">
      <div style="text-align: center; padding: 8px 0 12px">
        <span class="stamp blue">已预约</span>
        <div style="font-size: 18px; font-weight: 700; margin-top: 12px">{{ result?.roomName }} · {{ result?.seatNo }}</div>
        <div class="muted" style="margin-top: 7px">{{ result?.reserveDate }} {{ String(result?.startTime || '').slice(11, 16) }}–{{ String(result?.endTime || '').slice(11, 16) }}</div>
        <div class="checkin-box">
          <div class="muted" style="font-size: 12px">签到码</div>
          <div class="checkin-code">{{ result?.checkinCode }}</div>
          <div class="muted" style="font-size: 11px">预约号 {{ result?.reservationNo }}</div>
        </div>
      </div>
      <template #footer>
        <el-button @click="resultVisible = false">继续选座</el-button>
        <el-button type="primary" @click="$router.push('/my-reservations')">查看我的预约</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { getRoom, getSeatMap, getTimeSlots } from '../../api/room'
import { createReservation } from '../../api/reservation'
import { addDays, fmtTime, today } from '../../utils/format'
import { FALLBACK_SLOTS } from '../../utils/constants'
import { useAgentStore } from '../../stores/agent'
import { useUserStore } from '../../stores/user'
import EmptyState from '../../components/EmptyState.vue'

const route = useRoute()
const agent = useAgentStore()
const user = useUserStore()

const todayDate = today()
const room = ref({})
const slots = ref(FALLBACK_SLOTS)
const date = ref(todayDate)
const startSlot = ref(1)
const endSlot = ref(2)
const seats = ref([])
const selectedSeat = ref(null)
const loadingMap = ref(false)
const submitting = ref(false)
const alternatives = ref([])
const conflictVisible = ref(false)
const resultVisible = ref(false)
const result = ref(null)

const minSlot = computed(() => Number(room.value.openSlotStart || 1))
const maxSlot = computed(() => Number(room.value.openSlotEnd || 14))
const slotIndexes = Array.from({ length: 14 }, (_, i) => i + 1)

const dateOptions = computed(() => {
  const base = today()
  const weeks = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
  return Array.from({ length: 7 }, (_, i) => {
    const value = addDays(base, i)
    const d = new Date(`${value}T00:00:00`)
    return {
      value,
      day: d.getDate(),
      month: d.getMonth() + 1,
      label: `${d.getMonth() + 1}月${d.getDate()}日`,
      week: weeks[d.getDay()],
      isToday: i === 0
    }
  })
})

const slotList = computed(() => slotIndexes.map((index) => ({
  index,
  start: startTimeOf(index),
  end: endTimeOf(index),
  enabled: isSlotEnabled(index)
})))

const timeRangeText = computed(() => `${startTimeOf(startSlot.value)}–${endTimeOf(endSlot.value)}`)
const dateLabel = computed(() => `${Number(date.value.slice(5, 7))}月${Number(date.value.slice(8, 10))}日 ${weekdayOf(date.value)}`)

const readerLabel = computed(() => {
  const type = user.user?.readerType === 'GRADUATE' ? '研究生' : user.user?.readerType === 'STAFF' ? '教职工' : '本科生'
  return `${user.user?.realName || '读者'}（${type}）`
})

const freeCount = computed(() => seats.value.filter((s) => s.status === 1 && !hasOccupiedInRange(s, startSlot.value, endSlot.value)).length)

const seatRows = computed(() => {
  const map = new Map()
  for (const seat of seats.value) {
    const prefix = String(seat.seatNo || '').match(/^[A-Za-z]+/)?.[0]
    const key = prefix ? prefix.toUpperCase() : String(seat.rowNo ?? '1')
    if (!map.has(key)) map.set(key, { label: key, order: Number(seat.rowNo ?? 0), seats: [] })
    map.get(key).seats.push(seat)
  }
  return [...map.values()]
    .sort((a, b) => (a.order - b.order) || a.label.localeCompare(b.label))
    .map((row) => ({ ...row, seats: row.seats.slice().sort((a, b) => Number(a.colNo || 0) - Number(b.colNo || 0)) }))
})

function slotOf(index) {
  return slots.value.find((s) => Number(s.slotIndex) === Number(index)) || FALLBACK_SLOTS[index - 1] || { startTime: '', endTime: '' }
}
function startTimeOf(index) { return fmtTime(slotOf(index).startTime) }
function endTimeOf(index) { return fmtTime(slotOf(index).endTime) }

function weekdayOf(value) {
  const d = new Date(`${String(value).slice(0, 10)}T00:00:00`)
  return Number.isNaN(d.getTime()) ? '' : ['周日', '周一', '周二', '周三', '周四', '周五', '周六'][d.getDay()]
}

function isPastSlot(index) {
  if (date.value !== todayDate) return false
  const start = slotOf(index).startTime || '08:00'
  const now = new Date()
  const [h, m] = String(start).split(':').map(Number)
  return now.getHours() * 60 + now.getMinutes() >= h * 60 + (m || 0)
}
function isSlotEnabled(index) {
  return index >= minSlot.value && index <= maxSlot.value && !isPastSlot(index)
}
function isPicked(index) {
  return index >= startSlot.value && index <= endSlot.value
}

function hasOccupiedInRange(seat, from, to) {
  const busy = seat.occupiedSlots || []
  for (let i = from; i <= to; i++) {
    if (busy.includes(i)) return true
  }
  return false
}

function seatLabel(seat) {
  const m = String(seat.seatNo || '').match(/(\d+)$/)
  return m ? m[1].padStart(2, '0') : seat.seatNo
}
function seatClass(seat) {
  const cls = []
  if (seat.status !== 1) return ['disabled']
  if (selectedSeat.value?.id === seat.id) cls.push('selected')
  if (hasOccupiedInRange(seat, startSlot.value, endSlot.value)) cls.push('busy')
  return cls
}
function seatDisabled(seat) {
  return seat.status !== 1 || hasOccupiedInRange(seat, startSlot.value, endSlot.value)
}
function seatTitle(seat) {
  if (seat.status !== 1) return `${seat.seatNo} · 不可用`
  return `${seat.seatNo} · ${hasOccupiedInRange(seat, startSlot.value, endSlot.value) ? '已占用' : '可预约'}`
}

function allSlotsEnabled(from, to) {
  for (let i = from; i <= to; i++) {
    if (!isSlotEnabled(i)) return false
  }
  return true
}

function ensureSelectionClearIfBusy() {
  if (selectedSeat.value && (selectedSeat.value.status !== 1 || hasOccupiedInRange(selectedSeat.value, startSlot.value, endSlot.value))) {
    selectedSeat.value = null
  }
}

function ensureRangeValid() {
  const enabled = slotIndexes.filter(isSlotEnabled)
  if (isSlotEnabled(startSlot.value) && isSlotEnabled(endSlot.value) && allSlotsEnabled(startSlot.value, endSlot.value)) return
  const first = enabled[0] || minSlot.value
  startSlot.value = first
  endSlot.value = enabled.includes(first + 1) ? first + 1 : first
}

function pickSlot(index) {
  if (!isSlotEnabled(index)) return
  if (startSlot.value === endSlot.value) {
    if (index !== startSlot.value) {
      const s = Math.min(startSlot.value, index)
      const e = Math.max(startSlot.value, index)
      if (e - s + 1 <= 4 && allSlotsEnabled(s, e)) {
        startSlot.value = s
        endSlot.value = e
      } else {
        startSlot.value = index
        endSlot.value = index
      }
    }
  } else {
    const includes = index >= startSlot.value && index <= endSlot.value
    if (includes) {
      startSlot.value = index
      endSlot.value = index
    } else if (index < startSlot.value) {
      if (endSlot.value - index + 1 <= 4 && allSlotsEnabled(index, endSlot.value)) {
        startSlot.value = index
      } else {
        startSlot.value = index
        endSlot.value = index
      }
    } else {
      if (index - startSlot.value + 1 <= 4 && allSlotsEnabled(startSlot.value, index)) {
        endSlot.value = index
      } else {
        startSlot.value = index
        endSlot.value = index
      }
    }
  }
  ensureSelectionClearIfBusy()
}

function chooseDate(value) {
  date.value = value
  selectedSeat.value = null
  ensureRangeValid()
  loadMap()
}

function selectSeat(seat) {
  if (seatDisabled(seat)) return
  selectedSeat.value = selectedSeat.value?.id === seat.id ? null : seat
}

function autoPick() {
  const seat = seats.value.find((s) => s.status === 1 && !hasOccupiedInRange(s, startSlot.value, endSlot.value))
  if (seat) {
    selectedSeat.value = seat
  } else {
    ElMessage.info('所选时段暂无空位，请更换时段或日期')
  }
}

async function loadMap() {
  if (!room.value.id) return
  loadingMap.value = true
  try {
    const data = await getSeatMap(room.value.id, {
      date: date.value,
      startSlot: minSlot.value,
      endSlot: maxSlot.value
    })
    seats.value = data?.seats || []
    ensureSelectionClearIfBusy()
  } catch (e) {
    seats.value = []
  } finally {
    loadingMap.value = false
  }
}

async function loadRoom() {
  try {
    const [roomData, slotData] = await Promise.all([getRoom(route.params.id), getTimeSlots()])
    room.value = roomData || {}
    if (Array.isArray(slotData) && slotData.length) slots.value = slotData
    selectedSeat.value = null
    const enabled = slotIndexes.filter(isSlotEnabled)
    const first = enabled[0] || minSlot.value
    startSlot.value = first
    endSlot.value = enabled.includes(first + 1) ? first + 1 : first
    await loadMap()
  } catch (e) {
    ElMessage.error('加载自习室失败')
  }
}

async function submit(seatId) {
  if (!seatId && !selectedSeat.value) return
  submitting.value = true
  try {
    const data = await createReservation({
      roomId: room.value.id,
      seatId: seatId || selectedSeat.value.id,
      date: date.value,
      startSlot: startSlot.value,
      endSlot: endSlot.value
    })
    result.value = data
    resultVisible.value = true
    conflictVisible.value = false
    selectedSeat.value = null
    await loadMap()
    window.dispatchEvent(new CustomEvent('reservation-updated'))
  } catch (error) {
    if (error.code === 40902) {
      alternatives.value = error.data?.alternatives || []
      conflictVisible.value = true
    } else {
      ElMessage.error(error.message || '预约失败')
    }
  } finally {
    submitting.value = false
  }
}

function chooseAlternative(alt) {
  selectedSeat.value = seats.value.find((s) => s.id === alt.seatId) || { id: alt.seatId, seatNo: alt.seatNo }
  submit(alt.seatId)
}

function askAI() {
  agent.drawerOpen = true
  agent.send(`帮我预约 ${date.value} 第${startSlot.value}到第${endSlot.value}个时段，${room.value.name}`)
}

watch(() => route.params.id, () => {
  loadRoom()
})

onMounted(loadRoom)
</script>

<style scoped>
/* 日期卡片行 */
.date-cards { display: grid; grid-template-columns: repeat(7, 1fr); gap: 12px; margin-bottom: 18px; }
.date-card {
  background: var(--paper-3); border: 1px solid var(--line); padding: 11px 14px 10px;
  text-align: left; cursor: pointer; color: var(--ink-2); transition: border-color .15s, background .15s;
}
.date-card:hover { border-color: var(--blue); }
.date-card .dc-top { display: flex; align-items: center; gap: 6px; font-size: 13.5px; font-weight: 600; white-space: nowrap; }
.date-card .dc-top em {
  font-style: normal; font-size: 10px; line-height: 1; padding: 3px 5px; font-weight: 500;
  background: var(--red); color: #F5F1E6;
}
.date-card .dc-week { font-size: 12px; color: var(--muted); margin-top: 5px; }
.date-card.on { background: var(--blue-wash); border-color: var(--blue); color: var(--blue); }
.date-card.on .dc-week { color: var(--blue); opacity: .8; }

/* 时段卡片 */
.slot-card {
  background: var(--paper-3); border: 1px solid var(--line);
  padding: 18px 22px 20px; margin-bottom: 18px;
}
.slot-head, .seat-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; }
.slot-head h3, .seat-head h3 { font-family: var(--serif); font-size: 19px; font-weight: 700; letter-spacing: .04em; margin: 0; }
.slot-head p, .seat-head p { margin: 5px 0 0; font-size: 12.5px; color: var(--muted); }
.picked-badge {
  font-size: 12px; white-space: nowrap; padding: 6px 12px;
  background: var(--blue-wash); color: var(--blue); border: 1px solid var(--blue);
  font-family: var(--mono); letter-spacing: .02em;
}
.slot-grid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 10px; margin-top: 16px; }
.slot-btn {
  border: 1px solid var(--line); background: var(--paper-3); color: var(--ink);
  padding: 9px 0 8px; cursor: pointer; display: flex; flex-direction: column; align-items: center; gap: 3px;
  transition: border-color .12s, background .12s, color .12s;
}
.slot-btn b { font: 600 13.5px/1.2 var(--mono); letter-spacing: .02em; }
.slot-btn span { font: 11px/1 var(--mono); color: var(--muted); }
.slot-btn:hover:not(:disabled) { border-color: var(--blue); }
.slot-btn.on { background: var(--blue); border-color: var(--blue); color: #F7F3E8; }
.slot-btn.on span { color: #E4D8C7; }
.slot-btn.disabled, .slot-btn:disabled { opacity: .38; border-style: dashed; cursor: not-allowed; }

/* 座位卡片 */
.seat-card { background: var(--paper-3); border: 1px solid var(--line); padding: 18px 22px 18px; }
.seat-head { align-items: center; }
.date-pill {
  font-size: 12px; white-space: nowrap; padding: 6px 12px; color: var(--ink-2);
  background: var(--paper); border: 1px solid var(--line); font-family: var(--mono);
}
.seat-map-box {
  margin-top: 16px; border: 1px dashed var(--line); background: #F8F4EA;
  padding: 16px 20px 22px; overflow-x: auto; min-height: 280px;
}
.seat-cardinal {
  width: 190px; margin: 0 auto 14px; text-align: center; padding: 8px 0;
  background: var(--blue-wash); color: var(--blue); font-size: 12px; letter-spacing: .12em;
  border: 1px solid #D8CBB4;
}
.seat-plan { display: flex; flex-direction: column; gap: 10px; align-items: center; }
.seat-row { display: flex; align-items: center; gap: 14px; }
.row-letter { width: 16px; text-align: center; font: 600 12px/1 var(--mono); color: var(--muted); }
.seat-row-grid { display: flex; gap: 8px; align-items: center; }
.seat-btn {
  width: 42px; height: 38px; border: 1px solid var(--line); background: var(--paper-3);
  color: var(--ink-2); font: 500 12.5px/1 var(--mono); cursor: pointer;
  transition: border-color .12s, background .12s, color .12s;
}
.seat-btn:hover:not(:disabled) { border-color: var(--blue); color: var(--blue); }
.seat-btn.selected { background: var(--blue); border-color: var(--blue); color: #F7F3E8; font-weight: 600; }
.seat-btn.busy { background: #E6DBC8; border-color: #D3C8B4; color: #A99D8B; cursor: not-allowed; }
.seat-btn.disabled { opacity: .35; border-style: dashed; cursor: not-allowed; }

.seat-legend {
  display: flex; gap: 20px; align-items: center; flex-wrap: wrap;
  margin-top: 14px; padding-bottom: 12px; font-size: 12px; color: var(--ink-2);
}
.seat-legend .lg { display: inline-block; width: 13px; height: 13px; margin-right: 6px; vertical-align: -2px; border: 1px solid var(--line); }
.lg-free { background: var(--paper-3); }
.lg-sel { background: var(--blue); border-color: var(--blue); }
.lg-busy { background: #E6DBC8; }
.lg-off { background: transparent; border-style: dashed; opacity: .6; }

.seat-submit {
  display: flex; justify-content: space-between; align-items: center; gap: 18px; flex-wrap: wrap;
  border-top: 1px solid var(--line); padding-top: 14px;
}
.seat-submit .summary { display: flex; align-items: baseline; gap: 8px 20px; flex-wrap: wrap; font-size: 12.5px; color: var(--muted); }
.seat-submit .summary b { color: var(--ink); font-weight: 600; margin-left: 4px; }
.seat-submit .summary b.mono { font-family: var(--mono); font-weight: 500; }
.seat-submit .sm-title { font: 600 10px/1 var(--mono); letter-spacing: .12em; color: var(--red); }
.seat-submit .actions { display: flex; gap: 10px; align-items: center; }

@media (max-width: 1000px) {
  .date-cards { grid-template-columns: repeat(4, 1fr); }
  .slot-grid { grid-template-columns: repeat(4, 1fr); }
}
@media (max-width: 640px) {
  .date-cards { grid-template-columns: repeat(2, 1fr); }
  .slot-grid { grid-template-columns: repeat(2, 1fr); }
  .slot-head, .seat-head { flex-direction: column; }
}
</style>
