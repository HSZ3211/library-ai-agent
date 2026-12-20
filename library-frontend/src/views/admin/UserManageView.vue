<template>
  <div class="page">
    <div class="pagehead">
      <div>
        <div class="kicker">ADMIN / READERS</div>
        <h1>读者管理</h1>
        <div class="sub">读者类型、账号启停、密码重置与信用分人工调整</div>
      </div>
      <div class="ph-right"><button class="btn btn-sm" @click="load">刷新</button></div>
    </div>

    <div class="search-row">
      <div class="search-box">
        <span class="sb-prefix">检索</span>
        <input v-model="keyword" placeholder="学号 / 姓名" @keyup.enter="search(1)">
      </div>
      <select v-model="role" @change="search(1)">
        <option value="">全部角色</option>
        <option value="STUDENT">学生</option>
        <option value="LIBRARIAN">馆员</option>
        <option value="ADMIN">管理员</option>
      </select>
      <button class="btn btn-ink" style="padding: 0 24px" @click="search(1)">检索</button>
    </div>

    <div class="result-line">
      <span>读者名录 · 共 {{ total }} 个账号</span>
      <span>信用分低于 60 暂停借阅与预约</span>
    </div>

    <div v-loading="loading">
      <div v-if="rows.length" class="reader-grid">
        <div v-for="row in rows" :key="row.id" class="reader-card" :class="{ off: row.status !== 1 }">
          <div class="rc-head">
            <div class="reader-seal">{{ (row.realName || '读').slice(0, 1) }}</div>
            <div class="rc-id">
              <div class="rc-name">{{ row.realName }}</div>
              <div class="rc-sub"><span class="mono">{{ row.userNo }}</span> · {{ readerTypeText(row.readerType) }}</div>
            </div>
            <div class="rc-tags">
              <span class="tag" :class="row.role === 'ADMIN' ? 'red' : row.role === 'LIBRARIAN' ? 'ink' : ''">{{ roleText(row.role) }}</span>
              <span class="tag" :class="row.status === 1 ? 'blue' : 'red'">{{ row.status === 1 ? '正常' : '已停用' }}</span>
            </div>
          </div>
          <div class="rc-stats">
            <div><span>信用分</span><b class="mono" :class="creditClass(row.creditScore)">{{ row.creditScore }}</b></div>
            <div><span>借阅上限</span><b class="mono">{{ row.borrowLimit }} 册</b></div>
            <div><span>手机</span><b class="mono">{{ row.phone || '—' }}</b></div>
          </div>
          <div class="rc-foot">
            <span class="mono muted">最近登录 {{ fmtDateTime(row.lastLoginTime) }}</span>
            <span class="rc-ops">
              <button class="link" @click="openCredit(row)">调整信用</button>
              <button class="link" @click="resetPwd(row)">重置密码</button>
              <button class="link" :class="{ 'link-red': row.status === 1 }" @click="toggle(row)">{{ row.status === 1 ? '停用' : '启用' }}</button>
            </span>
          </div>
        </div>
      </div>
      <EmptyState v-else-if="!loading" text="暂无用户" icon="User" />
    </div>

    <div v-if="total > size" class="pager" style="justify-content: flex-end">
      <el-pagination v-model:current-page="page" :page-size="size" :total="total" layout="total, prev, pager, next" background @current-change="load" />
    </div>

    <el-dialog v-model="creditVisible" title="调整信用分" width="430px">
      <p class="muted" style="font-size: 13px">
        {{ creditRow?.realName }}（{{ creditRow?.userNo }}）当前信用分
        <strong>{{ creditRow?.creditScore }}</strong>
      </p>
      <el-form label-width="80px" style="margin-top: 14px">
        <el-form-item label="调整分值">
          <el-input-number v-model="creditForm.delta" :min="-20" :max="20" controls-position="right" style="width: 100%" />
        </el-form-item>
        <el-form-item label="调整原因">
          <el-input v-model="creditForm.reason" type="textarea" :rows="2" placeholder="如：申诉核实，恢复信用分" />
        </el-form-item>
      </el-form>
      <div class="muted" style="font-size: 11px">单次调整范围 −20 ~ +20，调整会写入信用记录并通知用户。</div>
      <template #footer>
        <el-button @click="creditVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitCredit">确认调整</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { adjustCredit, adminUsers, resetPassword, toggleUser } from '../../api/admin'
import { fmtDateTime, roleText } from '../../utils/format'
import EmptyState from '../../components/EmptyState.vue'

const rows = ref([])
const READER_TYPES = { UNDERGRAD: '本科生', GRADUATE: '研究生', STAFF: '教职工' }
const readerTypeText = (type) => READER_TYPES[type] || '本科生'
const total = ref(0)
const page = ref(1)
const size = ref(10)
const keyword = ref('')
const role = ref('')
const loading = ref(false)
const saving = ref(false)

function creditClass(score) {
  if (Number(score) < 60) return 'low'
  if (Number(score) < 80) return 'warn'
  return ''
}

const creditVisible = ref(false)
const creditRow = ref(null)
const creditForm = reactive({ delta: 0, reason: '' })

async function load() {
  loading.value = true
  try {
    const data = await adminUsers({
      keyword: keyword.value || undefined,
      role: role.value || undefined,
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

async function toggle(row) {
  const next = row.status === 1 ? 0 : 1
  try {
    await ElMessageBox.confirm(
      `确认${next === 1 ? '启用' : '停用'}账号 ${row.realName}（${row.userNo}）？`,
      '变更状态',
      { type: 'warning' }
    )
  } catch (e) { return }
  await toggleUser(row.id, next)
  ElMessage.success('账号状态已更新')
  load()
}

async function resetPwd(row) {
  try {
    await ElMessageBox.confirm(`确认将 ${row.realName} 的密码重置为 123456？`, '重置密码', { type: 'warning' })
  } catch (e) { return }
  await resetPassword(row.id)
  ElMessage.success('密码已重置为 123456')
}

function openCredit(row) {
  creditRow.value = row
  creditForm.delta = 0
  creditForm.reason = ''
  creditVisible.value = true
}

async function submitCredit() {
  if (!creditForm.delta) return ElMessage.warning('调整分值不能为 0')
  if (!creditForm.reason.trim()) return ElMessage.warning('请填写调整原因')
  saving.value = true
  try {
    await adjustCredit(creditRow.value.id, { delta: creditForm.delta, reason: creditForm.reason.trim() })
    ElMessage.success('信用分已调整')
    creditVisible.value = false
    load()
  } catch (e) { /* handled */ } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.reader-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(310px, 1fr)); gap: 16px; }
.reader-card {
  border: 1px solid var(--line); background: var(--paper-3); padding: 14px;
  display: flex; flex-direction: column; gap: 12px; transition: border-color .15s, background .15s;
}
.reader-card:hover { border-color: var(--ink); background: #FCFAF4; }
.reader-card.off { opacity: .72; }
.rc-head { display: flex; align-items: center; gap: 10px; }
.reader-seal {
  width: 38px; height: 38px; background: var(--blue); color: #F1EDE1;
  display: grid; place-items: center; font-family: var(--serif); font-weight: 700; font-size: 18px; flex: 0 0 38px;
}
.rc-id { min-width: 0; flex: 1; }
.rc-name { font-family: var(--serif); font-weight: 700; font-size: 17px; line-height: 1.25; }
.rc-sub { font-size: 11.5px; color: var(--muted); margin-top: 2px; }
.rc-tags { display: flex; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
.rc-stats {
  display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px;
  border-top: 1px solid var(--line-soft); border-bottom: 1px solid var(--line-soft); padding: 9px 0;
}
.rc-stats > div { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.rc-stats span { font: 10px/1 var(--mono); color: var(--muted); letter-spacing: .04em; }
.rc-stats b { font-size: 12.5px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rc-stats b.low { color: var(--red); }
.rc-stats b.warn { color: #a8844a; }
.rc-foot { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 11px; }
.rc-ops { display: inline-flex; gap: 10px; flex-shrink: 0; }
.rc-foot .link { font-size: 12px; }
</style>
