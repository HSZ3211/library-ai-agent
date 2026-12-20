<template>
  <div class="page">
    <div class="pagehead">
      <div>
        <div class="kicker">ADMIN / KNOWLEDGE &amp; AGENT</div>
        <h1>知识库与指标</h1>
        <div class="sub">RAG 知识分块、工具调用成功率与调用明细</div>
      </div>
      <div class="ph-right">
        <span class="tag">馆规知识库</span>
        <button class="btn" :disabled="rebuilding" @click="rebuild">{{ rebuilding ? '重建中…' : '重建知识库索引' }}</button>
      </div>
    </div>

    <div class="metric-board">
      <div class="metric-cell"><div class="k">TOOL CALLS</div><div class="v">{{ metrics.toolCalls ?? 0 }}</div><div class="f">工具累计调用 · 后端 /internal/agent</div></div>
      <div class="metric-cell"><div class="k">SUCCESS RATE</div><div class="v">{{ metrics.toolSuccessRate ?? 0 }}<small style="font: 12px var(--mono); color: var(--muted)">%</small></div><div class="f">调用成功率</div></div>
      <div class="metric-cell"><div class="k">CHUNKS</div><div class="v">{{ docs.total ?? 0 }}</div><div class="f">知识分块 · 来自 knowledge/*.md</div></div>
      <div class="metric-cell"><div class="k">DOCUMENTS</div><div class="v">{{ sources.length }}</div><div class="f">知识文件</div></div>
    </div>

    <div class="kb-grid">
      <div>
        <div class="sec-head">
          <div><h3>知识库分块</h3><span class="en">KNOWLEDGE CHUNKS</span></div>
          <input v-model="docKeyword" placeholder="搜索章节 / 文件" class="plain-input" style="width: 170px">
        </div>
        <div v-loading="loadingDocs" style="max-height: 560px; overflow-y: auto">
          <div v-for="chunk in filteredChunks" :key="chunk.id" class="chunk-row">
            <div class="chunk-src">{{ chunk.source }}</div>
            <div>
              <b>{{ chunk.section }}</b>
              <span>{{ String(chunk.preview || chunk.content || '').replace(/\s+/g, ' ').slice(0, 96) }}</span>
            </div>
            <div class="len">{{ chunk.length ?? chunk.chars ?? 0 }} 字</div>
          </div>
          <EmptyState v-if="!loadingDocs && !filteredChunks.length" text="知识库为空或 AI 服务未启动" icon="Document" />
        </div>
      </div>

      <div>
        <div class="sec-head">
          <div><h3>工具调用明细</h3><span class="en">ACTION LOG</span></div>
          <select v-model="toolName" class="plain-input" @change="loadLogs(1)">
            <option value="">全部工具</option>
            <option v-for="name in toolOptions" :key="name" :value="name">{{ name }}</option>
          </select>
        </div>
        <div v-loading="loadingLogs">
          <table v-if="logs.length" class="ledger">
            <thead><tr><th>工具</th><th>结果</th><th style="text-align: right">耗时</th><th>时间</th><th></th></tr></thead>
            <tbody>
              <tr v-for="row in logs" :key="row.id">
                <td class="mono">{{ row.toolName }}</td>
                <td><span :style="{ color: row.success === 1 ? 'var(--blue)' : 'var(--red)' }">{{ row.success === 1 ? '成功' : '失败' }}</span></td>
                <td class="num">{{ row.latencyMs ?? '-' }} ms</td>
                <td class="mono">{{ String(row.createTime || '').slice(5, 16) }}</td>
                <td><button class="link" @click="showLog(row)">查看</button></td>
              </tr>
            </tbody>
          </table>
          <EmptyState v-else-if="!loadingLogs" text="暂无工具调用记录" icon="Cpu" />
        </div>
        <div class="pager" style="justify-content: flex-end">
          <el-pagination v-model:current-page="logPage" :page-size="logSize" :total="logTotal" layout="prev, pager, next" background @current-change="loadLogs" />
        </div>
      </div>
    </div>

    <el-dialog v-model="logVisible" title="工具调用详情" width="680px">
      <div class="log-meta">
        <span>工具：<strong>{{ currentLog?.toolName }}</strong></span>
        <span>Trace：{{ currentLog?.traceId || '-' }}</span>
        <span>读者 ID：{{ currentLog?.userId || '-' }}</span>
      </div>
      <div class="json-block">
        <div class="json-title">请求</div>
        <pre>{{ pretty(currentLog?.requestJson) }}</pre>
      </div>
      <div class="json-block">
        <div class="json-title">响应</div>
        <pre>{{ pretty(currentLog?.responseJson) }}</pre>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { agentActionLogs, agentMetrics, knowledgeDocs, rebuildKnowledge } from '../../api/admin'
import EmptyState from '../../components/EmptyState.vue'

const metrics = ref({})
const docs = ref({ total: 0, chunks: [] })
const loadingDocs = ref(false)
const rebuilding = ref(false)
const docKeyword = ref('')

const logs = ref([])
const logTotal = ref(0)
const logPage = ref(1)
const logSize = ref(10)
const toolName = ref('')
const loadingLogs = ref(false)
const logVisible = ref(false)
const currentLog = ref(null)

const toolOptions = [
  'get_my_status', 'get_my_borrows', 'search_books', 'list_rooms', 'get_time_slots',
  'get_seat_map', 'get_my_reservations', 'propose_reservation', 'get_proposal', 'cancel_reservation'
]

const sources = computed(() => [...new Set((docs.value.chunks || []).map((c) => c.source))])
const filteredChunks = computed(() => {
  const list = docs.value.chunks || []
  if (!docKeyword.value.trim()) return list
  const kw = docKeyword.value.trim().toLowerCase()
  return list.filter((c) => `${c.source} ${c.section}`.toLowerCase().includes(kw))
})

async function loadDocs() {
  loadingDocs.value = true
  try {
    docs.value = await knowledgeDocs()
  } catch (e) {
    docs.value = { total: 0, chunks: [] }
  } finally {
    loadingDocs.value = false
  }
}

async function loadLogs(nextPage) {
  if (typeof nextPage === 'number') logPage.value = nextPage
  loadingLogs.value = true
  try {
    const data = await agentActionLogs({
      toolName: toolName.value || undefined,
      page: logPage.value,
      size: logSize.value
    })
    logs.value = data?.list || []
    logTotal.value = data?.total || 0
  } finally {
    loadingLogs.value = false
  }
}

async function rebuild() {
  try {
    await ElMessageBox.confirm('确认重建知识库索引？AI 服务将重新加载 knowledge/*.md。', '重建索引', { type: 'warning' })
  } catch (e) { return }
  rebuilding.value = true
  try {
    const data = await rebuildKnowledge()
    ElMessage.success(`重建完成，当前 ${data?.chunks ?? 0} 个分块`)
    await loadDocs()
  } catch (e) { /* handled */ } finally {
    rebuilding.value = false
  }
}

function showLog(row) {
  currentLog.value = row
  logVisible.value = true
}

function pretty(value) {
  if (!value) return '（空）'
  try {
    return JSON.stringify(JSON.parse(value), null, 2)
  } catch (e) {
    return String(value)
  }
}

onMounted(async () => {
  try {
    metrics.value = await agentMetrics()
  } catch (e) {
    metrics.value = {}
  }
  loadDocs()
  loadLogs(1)
})
</script>

<style scoped>
.plain-input { border: 0; border-bottom: 1px solid var(--line); background: transparent; padding: 4px 2px; font-size: 12px; outline: none; color: var(--ink); }
select.plain-input { border: 1px solid var(--line); background: var(--paper-3); padding: 4px 8px; }
</style>
