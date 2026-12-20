<template>
  <div class="proposal-card" :class="{ confirmed: local.status === 'CONFIRMED', conflict: local.status === 'CONFLICT' }">
    <span class="stamp p-stamp" :class="{ blue: local.status === 'CONFIRMED' }">{{ statusText }}</span>
    <div class="p-head">
      <span class="p-title">座位预约申请单</span>
      <span class="mono small muted">NO. {{ local.proposalId }}</span>
    </div>
    <div class="proposal-grid">
      <div class="k">房间</div>
      <div class="v">{{ local.roomName || `房间 #${local.roomId}` }}</div>
      <div class="k">座位</div>
      <div class="v">
        <b class="mono">{{ local.seatNo || `#${local.seatId}` }}</b>
        <span v-if="local.alternatives && local.alternatives.length && ['PENDING', 'CONFLICT'].includes(local.status)" class="muted small">
          　备选：{{ local.alternatives.map((a) => a.seatNo).join('、') }}
        </span>
      </div>
      <div class="k">日期</div>
      <div class="v mono">{{ local.date }}</div>
      <div class="k">时段</div>
      <div class="v mono">{{ timeRange }}（第 {{ local.startSlot }}–{{ local.endSlot }} 段）</div>
      <template v-if="local.status === 'CONFIRMED'">
        <div class="k">预约号</div>
        <div class="v mono">{{ local.reservationNo }}</div>
        <div class="k">签到码</div>
        <div class="v mono" style="font-size: 16px; letter-spacing: .16em; color: var(--blue)">{{ local.checkinCode }}</div>
      </template>
    </div>

    <div v-if="local.status === 'PENDING'" class="p-expire">
      {{ remaining > 0 ? `至 ${expireTime} 失效（剩余 ${countdownText}）· 超时申请单失效` : '申请单已过期，请重新发起预约' }}
    </div>
    <div v-if="local.status === 'CONFLICT'" class="p-expire">该座位刚被占用，可以使用备选座位重新申请。</div>
    <div v-if="local.status === 'CONFIRMED'" class="p-expire" style="color: var(--blue)">已确认并创建预约 · 请在开始后 30 分钟内签到</div>

    <div class="proposal-actions">
      <template v-if="local.status === 'PENDING'">
        <button class="btn btn-ink btn-sm" :disabled="confirming || remaining <= 0" @click="confirm">
          {{ confirming ? '确认中…' : '确认预约 →' }}
        </button>
        <button v-if="local.alternatives && local.alternatives.length" class="btn btn-sm" :disabled="changing" @click="changeSeat">换一个座位</button>
        <button class="btn btn-sm" style="border-color: transparent; color: var(--muted)" @click="cancelProposal">忽略</button>
        <span class="small muted" style="margin-left: auto">确认动作走后端 ReservationService</span>
      </template>
      <template v-else-if="local.status === 'CONFLICT'">
        <button v-if="local.alternatives && local.alternatives.length" class="btn btn-ink btn-sm" :disabled="changing" @click="changeSeat">换一个座位</button>
        <button class="btn btn-sm" @click="cancelProposal">关闭</button>
      </template>
      <template v-else-if="local.status === 'CONFIRMED'">
        <button class="btn btn-sm" @click="$router.push('/my-reservations')">查看我的预约 →</button>
      </template>
      <span v-else class="small muted">该申请单已失效，请在对话框重新发起预约。</span>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { useAgentStore } from '../../stores/agent'
import { fmtDateTime } from '../../utils/format'

const props = defineProps({ proposal: { type: Object, required: true } })
const agent = useAgentStore()
const local = ref({ ...props.proposal })
const confirming = ref(false)
const changing = ref(false)
const remaining = ref(0)
let timer = null

const STATUS_TEXT = { PENDING: '待确认', CONFIRMED: '已确认', CONFLICT: '座位冲突', EXPIRED: '已过期', CANCELLED: '已取消' }
const statusText = computed(() => STATUS_TEXT[local.value.status] || local.value.status)
const expireTime = computed(() => (local.value.expiresAt ? fmtDateTime(local.value.expiresAt).slice(11, 16) : '--:--'))

watch(
  () => props.proposal,
  (value) => { local.value = { ...value } },
  { deep: true }
)

const timeRange = computed(() => {
  if (local.value.startTime && local.value.endTime) {
    return `${fmtDateTime(local.value.startTime).slice(11, 16)}–${fmtDateTime(local.value.endTime).slice(11, 16)}`
  }
  return `第 ${local.value.startSlot}–${local.value.endSlot} 段`
})

const countdownText = computed(() => {
  const minutes = Math.floor(remaining.value / 60)
  const seconds = remaining.value % 60
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`
})

function tick() {
  if (local.value.status !== 'PENDING' || !local.value.expiresAt) {
    remaining.value = 0
    return
  }
  const expire = new Date(String(local.value.expiresAt).replace(' ', 'T')).getTime()
  remaining.value = Math.max(0, Math.floor((expire - Date.now()) / 1000))
}

onMounted(() => {
  tick()
  timer = setInterval(tick, 1000)
})
onBeforeUnmount(() => timer && clearInterval(timer))

async function confirm() {
  confirming.value = true
  try {
    const reservation = await agent.confirm(local.value.proposalId)
    local.value = {
      ...local.value,
      status: 'CONFIRMED',
      reservationId: reservation.id,
      reservationNo: reservation.reservationNo,
      checkinCode: reservation.checkinCode
    }
    ElMessage.success(`预约成功，签到码 ${reservation.checkinCode}`)
  } catch (error) {
    if (error.code === 40902) {
      local.value = { ...local.value, status: 'CONFLICT', alternatives: error.data?.alternatives || local.value.alternatives || [] }
      const message = agent.findProposal(local.value.proposalId)
      if (message) message.proposal = { ...local.value }
      ElMessage.warning('座位刚被占用，可以使用备选座位')
    } else if (error.code === 41001) {
      local.value = { ...local.value, status: 'EXPIRED' }
    } else {
      ElMessage.error(error.message || '确认失败')
    }
  } finally {
    confirming.value = false
  }
}

async function changeSeat() {
  changing.value = true
  try {
    await agent.alternative(local.value.proposalId)
    local.value = { ...local.value, status: 'CANCELLED' }
    ElMessage.success('已生成新的备选申请单')
  } catch (error) {
    ElMessage.error(error.message || '换座失败')
  } finally {
    changing.value = false
  }
}

async function cancelProposal() {
  try {
    await agent.cancelProposal(local.value.proposalId)
    local.value = { ...local.value, status: 'CANCELLED' }
  } catch (error) {
    ElMessage.error(error.message || '取消失败')
  }
}
</script>
