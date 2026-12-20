<template>
  <div class="page">
    <div class="pagehead">
      <div>
        <div class="kicker">ADMIN / VIOLATIONS</div>
        <h1>违约处理</h1>
        <div class="sub">逾期与爽约记录核实、备注与结案</div>
      </div>
      <div class="ph-right"><button class="btn btn-sm" @click="load">刷新</button></div>
    </div>

    <div class="borrow-summary">
      <span>共 <b>{{ total }}</b> 条违约记录</span>
      <span>当前状态 <b>{{ statusLabel }}</b></span>
      <span class="muted">处理备注会通知读者 · 爽约每次扣 10 分，逾期每天扣 2 分（单次最多 20 分）</span>
    </div>

    <div class="tabbar">
      <button v-for="tab in tabs" :key="tab.value" :class="{ on: status === tab.value }" @click="switchTab(tab.value)">
        {{ tab.label }}
      </button>
    </div>

    <div class="search-row" style="margin-top: 16px">
      <div class="search-box">
        <span class="sb-prefix">检索</span>
        <input v-model="keyword" placeholder="学号 / 姓名 / 目标" @keyup.enter="search(1)">
      </div>
      <button class="btn btn-ink" style="padding: 0 24px" @click="search(1)">检索</button>
    </div>

    <div v-loading="loading">
      <table v-if="rows.length" class="ledger">
        <thead>
          <tr>
            <th>读者</th>
            <th>类型</th>
            <th>关联对象</th>
            <th>扣分</th>
            <th>发生时间</th>
            <th>状态</th>
            <th style="width: 22%">处理信息</th>
            <th style="width: 110px">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="row.id">
            <td class="book-cell">
              <b>{{ row.userName || '-' }}</b>
              <span>{{ row.userNo }}</span>
            </td>
            <td><StatusTag :value="row.type" kind="violationType" /></td>
            <td>{{ row.target }}</td>
            <td class="mono" style="color: var(--red); font-weight: 600">−{{ row.deduct ?? 0 }}</td>
            <td class="mono">{{ fmtDateTime(row.createTime) }}</td>
            <td><StatusTag :value="row.status" kind="violation" /></td>
            <td>
              <template v-if="row.status === 'RESOLVED'">
                <div class="mono small muted">{{ fmtDateTime(row.handleTime) }}</div>
                <div class="small">{{ row.handleRemark || '无备注' }}</div>
              </template>
              <span v-else class="muted">—</span>
            </td>
            <td>
              <div class="actions">
                <button v-if="row.status !== 'RESOLVED'" class="btn btn-sm btn-ink" @click="openHandle(row)">处理</button>
                <button v-else class="link" @click="openHandle(row)">查看备注</button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
      <EmptyState v-else-if="!loading" text="暂无违约记录" icon="Warning" />
    </div>

    <div v-if="total > size" class="pager" style="justify-content: flex-end">
      <el-pagination v-model:current-page="page" :page-size="size" :total="total" layout="total, prev, pager, next" background @current-change="load" />
    </div>

    <el-dialog v-model="handleVisible" title="处理违约记录" width="460px">
      <div class="detail-box">
        <div><span>读者</span><strong>{{ current?.userName }}（{{ current?.userNo }}）</strong></div>
        <div><span>类型</span><strong>{{ VIOLATION_TYPES[current?.type] || current?.type }}</strong></div>
        <div><span>对象</span><strong>{{ current?.target }}</strong></div>
        <div><span>扣分</span><strong style="color: #a5342a">−{{ current?.deduct }}</strong></div>
      </div>
      <el-input
        v-model="remark"
        type="textarea"
        :rows="3"
        placeholder="处理备注（会通知读者），如：已电话沟通，读者已归还"
        style="margin-top: 14px"
        :disabled="current?.status === 'RESOLVED'"
      />
      <template #footer>
        <el-button @click="handleVisible = false">关闭</el-button>
        <el-button v-if="current?.status !== 'RESOLVED'" type="primary" :loading="saving" @click="submit">确认处理</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { adminViolations, handleViolation } from '../../api/admin'
import { fmtDateTime, VIOLATION_TYPES } from '../../utils/format'
import StatusTag from '../../components/StatusTag.vue'
import EmptyState from '../../components/EmptyState.vue'

const tabs = [
  { label: '全部', value: '' },
  { label: '待处理', value: 'PENDING' },
  { label: '已处理', value: 'RESOLVED' }
]
const rows = ref([])
const total = ref(0)
const page = ref(1)
const size = ref(10)
const status = ref('')
const keyword = ref('')
const loading = ref(false)
const saving = ref(false)
const handleVisible = ref(false)
const current = ref(null)
const remark = ref('')

const statusLabel = computed(() => (tabs.find((tab) => tab.value === status.value) || tabs[0]).label)

async function load() {
  loading.value = true
  try {
    const data = await adminViolations({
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

function switchTab(value) {
  status.value = value
  search(1)
}

function openHandle(row) {
  current.value = row
  remark.value = row.handleRemark || ''
  handleVisible.value = true
}

async function submit() {
  saving.value = true
  try {
    await handleViolation(current.value.id, { remark: remark.value || undefined })
    ElMessage.success('违约记录已处理，已通知读者')
    handleVisible.value = false
    load()
  } catch (e) { /* handled */ } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.detail-box > div { justify-content: space-between; }
</style>
