<template>
  <div class="page" v-loading="loading">
    <div class="pagehead">
      <div>
        <div class="kicker">06 / CREDIT LEDGER</div>
        <h1>信用账簿</h1>
        <div class="sub">信用分影响借阅与预约权限，按时归还和签到可以恢复信用</div>
      </div>
      <div class="ph-right"><button class="btn" @click="askAI">问小渡：信用分为何被扣？</button></div>
    </div>

    <div class="credit-top">
      <div class="score-slab">
        <div class="ss-k"><span>CREDIT SCORE</span><span>{{ todayStr }}</span></div>
        <div>
          <div class="ss-num">{{ info.creditScore ?? '-' }}<small>/ 100</small></div>
          <div class="ss-text">
            {{ user.user?.realName || '读者' }} · {{ readerTypeText }}<br>
            {{ info.summary || '保持良好借阅习惯，信用分会逐步提升。' }}
          </div>
        </div>
        <span class="stamp">{{ info.level || '暂无等级' }} · {{ Number(info.creditScore || 0) >= 60 ? '正常' : '冻结' }}</span>
      </div>

      <div>
        <div class="credit-stats">
          <div class="cs"><div class="k">当前可借上限</div><div class="v">{{ info.borrowLimit ?? '-' }} <small style="font: 12px var(--sans); color: var(--muted)">册</small></div></div>
          <div class="cs"><div class="k">在借数量</div><div class="v">{{ info.activeBorrows ?? 0 }}</div></div>
          <div class="cs"><div class="k">逾期记录</div><div class="v" :style="{ color: info.overdueCount ? 'var(--red)' : '' }">{{ info.overdueCount ?? 0 }}</div></div>
          <div class="cs"><div class="k">未缴欠款</div><div class="v mono" style="font-size: 22px" :style="{ color: Number(info.unpaidFine) > 0 ? 'var(--red)' : '' }">{{ fmtMoney(info.unpaidFine) }}</div></div>
        </div>
        <div class="credit-rules">
          <ol>
            <li><div><b>扣分</b>　图书逾期每逾期 1 天扣 2 分（同一笔借阅最多扣 20 分）；座位爽约每次扣 10 分。</div></li>
            <li><div><b>加分</b>　按时归还图书 +1 分；按时签到 +1 分；每天正向加分合计最多 2 分。</div></li>
            <li><div><b>权限</b>　信用分低于 60 分暂停借阅与座位预约；60 分及以上按读者类型借阅：本科生 10 册（文学类 3 册）、研究生与教职工 20 册（文学类 5 册）。</div></li>
            <li><div><b>欠款锁定</b>　学生读者超期欠款达 1 元、教职工读者达 5 元时自动锁定借阅权限，缴清欠款后方可借书。</div></li>
            <li><div><b>人工调整</b>　仅管理员可调整，单次范围 −20 至 +20 分，必须填写原因，记入流水并发送站内消息。</div></li>
          </ol>
        </div>
      </div>
    </div>

    <div class="sec-head" style="margin-top: 26px">
      <div><h3>信用变动流水</h3><span class="en">CREDIT LOG</span></div>
      <span class="small muted">共 {{ logs.length }} 条</span>
    </div>
    <div class="tabbar" style="border-bottom: 0">
      <button v-for="tab in logTabs" :key="tab.value" :class="{ on: logFilter === tab.value }" @click="logFilter = tab.value">{{ tab.label }}</button>
    </div>
    <table v-if="filteredLogs.length" class="ledger">
      <thead>
        <tr><th>日期</th><th>事项</th><th>关联业务</th><th style="text-align: right">变动</th><th style="text-align: right">变动后</th><th>原因</th></tr>
      </thead>
      <tbody>
        <tr v-for="log in filteredLogs" :key="log.id">
          <td class="mono">{{ String(log.bizDate || log.createTime || '').slice(0, 10) }}</td>
          <td>{{ bizText(log.bizType) }}</td>
          <td class="mono">{{ log.bizId ? `#${log.bizId}` : '—' }}</td>
          <td class="num" :class="log.delta >= 0 ? 'pos' : 'neg'">{{ log.delta >= 0 ? '+' : '' }}{{ log.delta }}</td>
          <td class="num">{{ log.scoreAfter }}</td>
          <td>{{ log.reason }}</td>
        </tr>
      </tbody>
    </table>
    <EmptyState v-else text="暂无信用变动记录" icon="Medal" />

    <div class="home-foot">
      <span>罚金与信用分是两套机制：缴清罚金不自动恢复已扣信用分</span>
      <span>信用分范围 0–100</span>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { myCredit, myCreditLogs } from '../../api/credit'
import { useAgentStore } from '../../stores/agent'
import { useUserStore } from '../../stores/user'
import { fmtMoney, today } from '../../utils/format'
import EmptyState from '../../components/EmptyState.vue'

const agent = useAgentStore()
const user = useUserStore()
const info = ref({})
const logs = ref([])
const loading = ref(false)
const logFilter = ref('')
const todayStr = today()

const logTabs = [
  { label: '全部', value: '' },
  { label: '扣分', value: 'minus' },
  { label: '加分', value: 'plus' },
  { label: '人工调整', value: 'MANUAL' }
]

const readerTypeText = computed(() => {
  const type = user.user?.readerType
  if (type === 'GRADUATE') return '研究生'
  if (type === 'STAFF') return '教职工'
  return '本科生'
})

const filteredLogs = computed(() => {
  if (!logFilter.value) return logs.value
  if (logFilter.value === 'minus') return logs.value.filter((l) => Number(l.delta) < 0)
  if (logFilter.value === 'plus') return logs.value.filter((l) => Number(l.delta) > 0)
  return logs.value.filter((l) => l.bizType === logFilter.value)
})

function bizText(type) {
  return { BORROW: '借阅业务', RESERVATION: '座位预约', CREDIT: '信用业务', MANUAL: '人工调整', TASK: '系统任务' }[type] || type || '系统'
}

function askAI() {
  agent.drawerOpen = true
  agent.send('我的信用分为何被扣？')
}

onMounted(async () => {
  loading.value = true
  try {
    const [infoData, logData] = await Promise.all([myCredit(), myCreditLogs()])
    info.value = infoData || {}
    logs.value = logData || []
  } finally {
    loading.value = false
  }
})
</script>
