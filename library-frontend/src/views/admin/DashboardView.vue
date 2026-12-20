<template>
  <div class="page" v-loading="loading">
    <div class="pagehead">
      <div>
        <div class="kicker">ADMIN / OVERVIEW</div>
        <h1>馆务总览</h1>
        <div class="sub">馆藏、流通与自习空间运营概览 · {{ today() }}</div>
      </div>
      <div class="ph-right">
        <select v-model.number="days" class="native-select" @change="loadCharts">
          <option :value="7">近 7 天</option>
          <option :value="14">近 14 天</option>
          <option :value="30">近 30 天</option>
        </select>
        <button class="btn btn-sm" @click="loadAll">刷新</button>
      </div>
    </div>

    <div class="admin-num-row">
      <div class="admin-num">
        <div class="k">TODAY BORROWED</div>
        <div class="v">{{ overview.todayBorrowed ?? 0 }}<small>册</small></div>
        <div class="f">今日借出</div>
      </div>
      <div class="admin-num">
        <div class="k">ACTIVE LOANS</div>
        <div class="v">{{ overview.activeBorrows ?? 0 }}<small>册</small></div>
        <div class="f">当前在借</div>
      </div>
      <div class="admin-num">
        <div class="k">OVERDUE</div>
        <div class="v" :style="{ color: overview.overdueBorrows ? 'var(--red)' : '' }">{{ overview.overdueBorrows ?? 0 }}<small>册</small></div>
        <div class="f">逾期未还</div>
      </div>
      <div class="admin-num">
        <div class="k">RESERVATIONS</div>
        <div class="v">{{ overview.todayReservations ?? 0 }}<small>个</small></div>
        <div class="f">今日预约</div>
      </div>
      <div class="admin-num">
        <div class="k">OCCUPANCY</div>
        <div class="v">{{ overview.occupancyRate ?? 0 }}<small>%</small></div>
        <div class="f">座位占用率</div>
      </div>
      <div class="admin-num">
        <div class="k">AI TOOL CALLS</div>
        <div class="v">{{ overview.toolCalls ?? 0 }}</div>
        <div class="f">成功率 {{ overview.toolSuccessRate ?? 0 }}%</div>
      </div>
    </div>

    <div class="admin-grid">
      <div>
        <div class="chart-block">
          <div class="chart-title"><h3>借阅趋势</h3><span>近 {{ days }} 天每日借出量 / 册</span></div>
          <div ref="trendRef" class="chart-box" />
        </div>
        <div class="chart-block">
          <div class="chart-title"><h3>座位使用率</h3><span>按日统计已占时段比例 / %</span></div>
          <div ref="occupancyRef" class="chart-box" />
        </div>
        <div class="chart-block" style="margin-bottom: 0">
          <div class="chart-title"><h3>时段热度</h3><span>按星期 × 时段聚合的平均占用率（越深越高）</span></div>
          <div ref="heatmapRef" class="chart-box" style="height: 320px" />
        </div>
      </div>

      <div>
        <div class="sec-head">
          <div><h3>运营任务</h3><span class="en">TASKS</span></div>
          <span class="tag">仅管理员可执行</span>
        </div>
        <div class="task-list" style="border-top: 0">
          <div class="task-row">
            <div><b>逾期扫描</b><span>标记逾期借阅、扣减信用并发送提醒</span></div>
            <button class="btn btn-sm" :disabled="!isAdmin || running === 'overdue'" @click="run('overdue')">{{ running === 'overdue' ? '执行中…' : '执行' }}</button>
          </div>
          <div class="task-row">
            <div><b>爽约判定</b><span>处理超过签到窗口仍未签到的预约</span></div>
            <button class="btn btn-sm" :disabled="!isAdmin || running === 'noshow'" @click="run('noshow')">{{ running === 'noshow' ? '执行中…' : '执行' }}</button>
          </div>
          <div class="task-row">
            <div><b>预约完成</b><span>将已结束的预约标记为已完成</span></div>
            <button class="btn btn-sm" :disabled="!isAdmin || running === 'complete'" @click="run('complete')">{{ running === 'complete' ? '执行中…' : '执行' }}</button>
          </div>
        </div>

        <div class="sec-head" style="margin-top: 26px">
          <div><h3>AI 工具调用</h3><span class="en">AGENT TRACE</span></div>
          <button class="link" @click="$router.push('/admin/knowledge')">调用明细 →</button>
        </div>
        <div class="ai-mini">
          <div><b>{{ overview.toolCalls ?? 0 }}</b>累计调用</div>
          <div><b>{{ overview.toolSuccessRate ?? 0 }}%</b>成功率</div>
        </div>

        <div class="sec-head" style="margin-top: 26px">
          <div><h3>今日概况</h3><span class="en">TODAY</span></div>
        </div>
        <table class="ledger">
          <tbody>
            <tr><td><span class="dot" :class="overview.overdueBorrows ? 'r' : 'g'"></span>逾期未还记录待核实</td><td class="mono num">{{ overview.overdueBorrows ?? 0 }}</td></tr>
            <tr><td><span class="dot g"></span>活跃读者账号</td><td class="mono num">{{ overview.activeUsers ?? 0 }}</td></tr>
            <tr><td><span class="dot"></span>在架馆藏图书（种）</td><td class="mono num">{{ overview.bookCount ?? 0 }}</td></tr>
            <tr><td><span class="dot"></span>开放自习室</td><td class="mono num">{{ overview.roomCount ?? 0 }}</td></tr>
            <tr><td><span class="dot"></span>当前生效预约</td><td class="mono num">{{ overview.activeReservations ?? 0 }}</td></tr>
          </tbody>
        </table>
        <div v-if="!isAdmin" class="small muted" style="margin-top: 10px">仅管理员可手动执行定时任务。</div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import * as echarts from 'echarts/core'
import { BarChart, HeatmapChart, LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, VisualMapComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { ElMessage, ElMessageBox } from 'element-plus'
import { borrowTrend, heatmap, occupancy, runTask, statsOverview } from '../../api/admin'
import { useUserStore } from '../../stores/user'
import { today } from '../../utils/format'

echarts.use([LineChart, BarChart, HeatmapChart, GridComponent, TooltipComponent, VisualMapComponent, CanvasRenderer])

const user = useUserStore()
const isAdmin = computed(() => user.role === 'ADMIN')
const loading = ref(false)
const days = ref(7)
const overview = ref({})
const running = ref('')
const trendRef = ref(null)
const occupancyRef = ref(null)
const heatmapRef = ref(null)
let trendChart = null
let occupancyChart = null
let heatmapChart = null

const INK = '#4B3B2C'
const MUTED = '#8A7D6C'
const TOOLTIP = {
  backgroundColor: '#FBF8F0',
  borderColor: '#D3C8B4',
  borderWidth: 1,
  textStyle: { color: '#2B2620', fontSize: 12 },
  extraCssText: 'border-radius: 0; box-shadow: none;'
}
const AXIS = { axisLine: { lineStyle: { color: '#D3C8B4' } }, axisTick: { show: false }, axisLabel: { color: MUTED, fontSize: 10, fontFamily: 'Bahnschrift, Consolas, monospace' } }
const SPLIT = { splitLine: { lineStyle: { color: '#E4DBCA', type: 'solid' } } }

function renderTrend(rows) {
  trendChart = trendChart || echarts.init(trendRef.value)
  trendChart.setOption({
    tooltip: { ...TOOLTIP, trigger: 'axis' },
    grid: { left: 44, right: 18, top: 30, bottom: 34 },
    xAxis: { type: 'category', boundaryGap: false, data: rows.map((r) => String(r.date).slice(5)), ...AXIS },
    yAxis: { type: 'value', minInterval: 1, ...AXIS, ...SPLIT },
    series: [{
      type: 'line',
      smooth: false,
      symbol: 'circle',
      symbolSize: 7,
      data: rows.map((r) => r.count),
      lineStyle: { width: 2, color: INK },
      itemStyle: { color: '#FBF8F0', borderColor: INK, borderWidth: 2 },
      label: { show: true, position: 'top', color: '#2B2620', fontSize: 10, fontFamily: 'Bahnschrift, Consolas, monospace' }
    }]
  })
}

function renderOccupancy(rows) {
  occupancyChart = occupancyChart || echarts.init(occupancyRef.value)
  occupancyChart.setOption({
    tooltip: { ...TOOLTIP, trigger: 'axis', valueFormatter: (v) => `${v}%` },
    grid: { left: 44, right: 18, top: 30, bottom: 34 },
    xAxis: { type: 'category', data: rows.map((r) => String(r.date).slice(5)), ...AXIS },
    yAxis: { type: 'value', max: 100, ...AXIS, ...SPLIT },
    series: [{
      type: 'bar',
      barMaxWidth: 26,
      data: rows.map((r) => r.rate),
      itemStyle: { color: INK },
      label: { show: true, position: 'top', color: '#2B2620', fontSize: 10, fontFamily: 'Bahnschrift, Consolas, monospace' }
    }]
  })
}

function renderHeatmap(rows) {
  heatmapChart = heatmapChart || echarts.init(heatmapRef.value)
  const weekdays = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
  const data = rows.map((r) => [Number(r.slot) - 1, Number(r.weekday) - 1, r.rate])
  heatmapChart.setOption({
    tooltip: {
      ...TOOLTIP,
      formatter: (p) => `${weekdays[p.value[1]]} 第 ${p.value[0] + 1} 段<br/>占用率 ${p.value[2]}%`
    },
    grid: { left: 56, right: 18, top: 16, bottom: 58 },
    xAxis: { type: 'category', data: Array.from({ length: 14 }, (_, i) => `${i + 1}`), ...AXIS, splitArea: { show: false } },
    yAxis: { type: 'category', data: weekdays, ...AXIS, splitArea: { show: false } },
    visualMap: {
      min: 0, max: 100, calculable: false, orient: 'horizontal', left: 'center', bottom: 6,
      textStyle: { color: MUTED, fontSize: 11 },
      inRange: { color: ['#FAF6EC', '#EFE6D5', '#DFD0B7', '#C4AE8D', '#9B7E5C', '#5E4835'] }
    },
    series: [{
      type: 'heatmap',
      data,
      label: { show: false },
      itemStyle: { borderColor: '#FBF8F0', borderWidth: 2 },
      emphasis: { itemStyle: { opacity: 0.85 } }
    }]
  })
}

async function loadAll() {
  loading.value = true
  try {
    overview.value = await statsOverview()
    await loadCharts()
  } finally {
    loading.value = false
  }
}

async function loadCharts() {
  const [trend, occ, heat] = await Promise.all([borrowTrend(days.value), occupancy(days.value), heatmap(days.value)])
  renderTrend(trend || [])
  renderOccupancy(occ || [])
  renderHeatmap(heat || [])
}

async function run(name) {
  try {
    await ElMessageBox.confirm('确认立即执行该任务？', '执行任务', { type: 'warning' })
  } catch (e) { return }
  running.value = name
  try {
    const data = await runTask(name)
    ElMessage.success(`执行完成，影响 ${data?.affected ?? 0} 条记录`)
    loadAll()
  } catch (e) { /* handled */ } finally {
    running.value = ''
  }
}

function onResize() {
  trendChart?.resize()
  occupancyChart?.resize()
  heatmapChart?.resize()
}

onMounted(() => {
  loadAll()
  window.addEventListener('resize', onResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  trendChart?.dispose()
  occupancyChart?.dispose()
  heatmapChart?.dispose()
})
</script>

<style scoped>
.native-select { border: 1px solid var(--line); background: var(--paper-3); padding: 7px 10px; font-size: 12.5px; color: var(--ink); outline: none; }
</style>
