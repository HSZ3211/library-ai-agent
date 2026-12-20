<template>
  <div class="page">
    <div class="pagehead">
      <div>
        <div class="kicker">ADMIN / CIRCULATION</div>
        <h1>流通登记</h1>
        <div class="sub">柜台代借、归还、续借与超期占用费处理 · 续借 30 天须到期前 10 天内办理，文学类不可续借</div>
      </div>
      <div class="ph-right"><button class="btn btn-ink" @click="proxyVisible = true">＋ 柜台代借</button></div>
    </div>

    <div class="borrow-summary">
      <span>共 <b>{{ total }}</b> 条借阅记录</span>
      <span>当前状态 <b>{{ statusLabel }}</b></span>
      <span class="muted">柜台借出登记到副本条码 · 归还时自动结算超期占用费（0.10 元/天，封顶书价）</span>
    </div>

    <div class="tabbar">
      <button v-for="tab in tabs" :key="tab.value" :class="{ on: status === tab.value }" @click="switchTab(tab.value)">
        {{ tab.label }}
      </button>
    </div>

    <div class="search-row" style="margin-top: 16px">
      <div class="search-box">
        <span class="sb-prefix">检索</span>
        <input v-model="keyword" placeholder="借阅号 / 学号 / 书名 / 条码" @keyup.enter="search(1)">
      </div>
      <button class="btn btn-ink" style="padding: 0 24px" @click="search(1)">检索</button>
    </div>

    <div v-loading="loading">
      <table v-if="rows.length" class="ledger">
        <thead>
          <tr>
            <th>借阅号</th>
            <th>读者</th>
            <th style="width: 24%">图书 / 副本</th>
            <th>借出 / 应还</th>
            <th>状态</th>
            <th>罚金</th>
            <th>渠道</th>
            <th style="width: 190px">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="row.id">
            <td class="mono">{{ row.recordNo }}</td>
            <td class="book-cell">
              <b>{{ row.userName || '-' }}</b>
              <span>{{ row.userNo }}</span>
            </td>
            <td class="book-cell">
              <b>{{ row.bookTitle }}</b>
              <span>{{ row.barcode }} · {{ row.author }}</span>
            </td>
            <td>
              <div class="mono">{{ row.borrowDate }}</div>
              <div class="mono" :style="{ color: row.status === 'OVERDUE' ? 'var(--red)' : 'var(--muted)' }">应还 {{ row.dueDate }}</div>
            </td>
            <td>
              <StatusTag :value="row.status" kind="borrow" />
              <div v-if="row.overdueDays > 0" class="small" style="color: var(--red); margin-top: 4px">逾期 {{ row.overdueDays }} 天</div>
            </td>
            <td>
              <template v-if="Number(row.fineAmount) > 0">
                <span class="mono" style="color: var(--red)">{{ fmtMoney(row.fineAmount) }}</span>
                <StatusTag :value="row.fineStatus" kind="fine" style="margin-left: 6px" />
              </template>
              <span v-else class="muted">—</span>
            </td>
            <td class="mono">{{ row.channel === 'ADMIN' ? '柜台' : '自助' }}</td>
            <td>
              <div class="actions">
                <button v-if="['BORROWED', 'OVERDUE'].includes(row.status)" class="btn btn-sm btn-ink" @click="doReturn(row)">归还</button>
                <button
                  v-if="['BORROWED', 'OVERDUE'].includes(row.status)"
                  class="btn btn-sm"
                  :disabled="row.status === 'OVERDUE'"
                  :title="row.status === 'OVERDUE' ? '逾期不可续借' : '续借 30 天（文学类不可续借）'"
                  @click="doRenew(row)"
                >续借</button>
                <button
                  v-if="Number(row.fineAmount) > 0 && row.fineStatus === 'UNPAID'"
                  class="link"
                  @click="openFine(row)"
                >处理罚金</button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
      <EmptyState v-else-if="!loading" text="暂无借阅记录" icon="Reading" />
    </div>

    <div v-if="total > size" class="pager" style="justify-content: flex-end">
      <el-pagination v-model:current-page="page" :page-size="size" :total="total" layout="total, prev, pager, next" background @current-change="load" />
    </div>

    <el-dialog v-model="proxyVisible" title="柜台代借" width="440px">
      <el-alert title="校验读者信用、欠款锁定与借阅上限（按读者类型和文学类限额）后自动生成借阅记录" type="info" :closable="false" show-icon style="margin-bottom: 16px" />
      <el-form label-width="80px">
        <el-form-item label="读者学号"><el-input v-model="proxyForm.userNo" placeholder="如 2023001" /></el-form-item>
        <el-form-item label="副本条码"><el-input v-model="proxyForm.barcode" placeholder="扫描图书副本条码" @keyup.enter="submitProxy" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="proxyVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitProxy">确认借出</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="fineVisible" title="罚金处理" width="420px">
      <p class="muted" style="font-size: 13px">
        借阅号 {{ fineRow?.recordNo }} · 罚金 <strong style="color: #a5342a">{{ fmtMoney(fineRow?.fineAmount) }}</strong>
      </p>
      <el-radio-group v-model="fineAction" style="margin-top: 16px">
        <el-radio value="PAID">确认已缴清</el-radio>
        <el-radio value="WAIVED">免除罚金</el-radio>
      </el-radio-group>
      <template #footer>
        <el-button @click="fineVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitFine">提交</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { adminBorrows, adminRenew, adminReturn, handleFine, proxyBorrow } from '../../api/admin'
import { fmtMoney } from '../../utils/format'
import StatusTag from '../../components/StatusTag.vue'
import EmptyState from '../../components/EmptyState.vue'

const tabs = [
  { label: '全部', value: '' },
  { label: '借阅中', value: 'BORROWED' },
  { label: '已逾期', value: 'OVERDUE' },
  { label: '已归还', value: 'RETURNED' }
]
const rows = ref([])
const total = ref(0)
const page = ref(1)
const size = ref(10)
const status = ref('')
const keyword = ref('')
const loading = ref(false)
const submitting = ref(false)

const statusLabel = computed(() => (tabs.find((tab) => tab.value === status.value) || tabs[0]).label)

const proxyVisible = ref(false)
const proxyForm = reactive({ userNo: '', barcode: '' })

const fineVisible = ref(false)
const fineRow = ref(null)
const fineAction = ref('PAID')

async function load() {
  loading.value = true
  try {
    const data = await adminBorrows({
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

async function submitProxy() {
  if (!proxyForm.userNo.trim() || !proxyForm.barcode.trim()) return ElMessage.warning('请填写读者学号与副本条码')
  submitting.value = true
  try {
    const record = await proxyBorrow({ ...proxyForm })
    ElMessage.success(`代借成功：${record.bookTitle}，应还 ${record.dueDate}`)
    proxyVisible.value = false
    proxyForm.barcode = ''
    load()
  } catch (e) { /* handled */ } finally {
    submitting.value = false
  }
}

async function doReturn(row) {
  try {
    await ElMessageBox.confirm(`确认归还《${row.bookTitle}》？逾期将自动结算罚金。`, '归还确认', { type: 'warning' })
  } catch (e) { return }
  try {
    const updated = await adminReturn(row.id)
    ElMessage.success(`归还成功${Number(updated.fineAmount) > 0 ? `，罚金 ${fmtMoney(updated.fineAmount)}` : ''}`)
    load()
  } catch (e) { /* handled */ }
}

async function doRenew(row) {
  try {
    await ElMessageBox.confirm(`确认为该记录续借 30 天？（须在到期前 10 天内办理，文学类图书不得续借）`, '续借确认', { type: 'info' })
  } catch (e) { return }
  try {
    const updated = await adminRenew(row.id)
    ElMessage.success(`续借成功，新的应还日期 ${updated.dueDate}`)
    load()
  } catch (e) { /* handled */ }
}

function openFine(row) {
  fineRow.value = row
  fineAction.value = 'PAID'
  fineVisible.value = true
}

async function submitFine() {
  submitting.value = true
  try {
    await handleFine(fineRow.value.id, fineAction.value)
    ElMessage.success(fineAction.value === 'PAID' ? '已标记缴清' : '已免除罚金')
    fineVisible.value = false
    load()
  } catch (e) { /* handled */ } finally {
    submitting.value = false
  }
}

onMounted(load)
</script>
