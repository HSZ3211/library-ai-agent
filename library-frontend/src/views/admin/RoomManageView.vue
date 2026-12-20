<template>
  <div class="page">
    <div class="pagehead">
      <div>
        <div class="kicker">ADMIN / ROOMS</div>
        <h1>自习室管理</h1>
        <div class="sub">房间开放时间、座位布局与启停控制</div>
      </div>
      <div class="ph-right"><button class="btn btn-ink" @click="openCreate">＋ 新增自习室</button></div>
    </div>

    <div class="borrow-summary">
      <span>共 <b>{{ rooms.length }}</b> 个自习室</span>
      <span class="muted">座位由行列数自动生成，调整布局后会自动补齐新座位</span>
    </div>

    <div v-loading="loading">
      <div v-if="rooms.length" class="room-admin-grid">
        <div v-for="room in rooms" :key="room.id" class="room-admin-card" :class="{ off: room.status !== 1 }">
          <div class="rac-head">
            <div class="rac-id">
              <div class="rac-name">{{ room.name }}</div>
              <div class="rac-sub">{{ room.shortName }} · {{ room.building }} {{ room.floor }} 层</div>
            </div>
            <span class="tag" :class="room.status === 1 ? 'blue' : 'red'">{{ room.status === 1 ? '开放' : '关闭' }}</span>
          </div>
          <div class="rac-stats">
            <div><span>开放时间</span><b class="mono">{{ fmtTime(room.openStart) }}–{{ fmtTime(room.openEnd) }}</b></div>
            <div><span>座位布局</span><b class="mono">{{ room.rowCount }} 行 × {{ room.colCount }} 列</b></div>
            <div><span>座位数</span><b class="mono">{{ room.totalSeats ?? room.rowCount * room.colCount }} 座</b></div>
          </div>
          <div class="rac-foot">
            <span class="muted small">时段须对齐整点（08:00–22:00 共 14 段）</span>
            <span class="rc-ops">
              <button class="link" @click="openEdit(room)">编辑</button>
              <button class="link" @click="generate(room)">生成座位</button>
              <button class="link" :class="{ 'link-red': room.status === 1 }" @click="toggleStatus(room)">{{ room.status === 1 ? '关闭' : '开放' }}</button>
            </span>
          </div>
        </div>
      </div>
      <EmptyState v-else-if="!loading" text="暂无自习室" icon="School" />
    </div>

    <el-dialog v-model="dialogVisible" :title="form.id ? '编辑自习室' : '新增自习室'" width="600px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="100px">
        <div class="form-grid">
          <el-form-item label="房间名称" prop="name"><el-input v-model="form.name" /></el-form-item>
          <el-form-item label="简称"><el-input v-model="form.shortName" placeholder="如 A01" /></el-form-item>
          <el-form-item label="楼栋" prop="building"><el-input v-model="form.building" /></el-form-item>
          <el-form-item label="楼层" prop="floor">
            <el-input-number v-model="form.floor" :min="-2" :max="30" controls-position="right" style="width: 100%" />
          </el-form-item>
          <el-form-item label="开放开始" prop="openStart">
            <el-time-picker v-model="form.openStart" value-format="HH:mm:ss" format="HH:mm" style="width: 100%" />
          </el-form-item>
          <el-form-item label="开放结束" prop="openEnd">
            <el-time-picker v-model="form.openEnd" value-format="HH:mm:ss" format="HH:mm" style="width: 100%" />
          </el-form-item>
          <el-form-item label="行数" prop="rowCount">
            <el-input-number v-model="form.rowCount" :min="1" :max="20" controls-position="right" style="width: 100%" />
          </el-form-item>
          <el-form-item label="列数" prop="colCount">
            <el-input-number v-model="form.colCount" :min="1" :max="20" controls-position="right" style="width: 100%" />
          </el-form-item>
        </div>
        <el-form-item label="状态">
          <el-radio-group v-model="form.status">
            <el-radio :value="1">开放</el-radio>
            <el-radio :value="0">关闭</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-alert
          title="开放时间需与整点时段对齐（08:00–22:00 共 14 个时段），否则可选时段会少于预期。"
          type="info"
          :closable="false"
          show-icon
        />
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { adminRooms, createRoom, generateSeats, toggleRoom, updateRoom } from '../../api/admin'
import { fmtTime } from '../../utils/format'
import EmptyState from '../../components/EmptyState.vue'

const rooms = ref([])
const loading = ref(false)
const saving = ref(false)
const dialogVisible = ref(false)
const formRef = ref(null)

const emptyForm = () => ({
  id: null, name: '', shortName: '', building: '', floor: 1,
  openStart: '08:00:00', openEnd: '22:00:00', rowCount: 4, colCount: 6, status: 1
})
const form = reactive(emptyForm())
const rules = {
  name: [{ required: true, message: '请输入房间名称', trigger: 'blur' }],
  building: [{ required: true, message: '请输入楼栋', trigger: 'blur' }],
  floor: [{ required: true, message: '请输入楼层', trigger: 'change' }],
  openStart: [{ required: true, message: '请选择开放开始时间', trigger: 'change' }],
  openEnd: [{ required: true, message: '请选择开放结束时间', trigger: 'change' }],
  rowCount: [{ required: true, message: '请输入行数', trigger: 'change' }],
  colCount: [{ required: true, message: '请输入列数', trigger: 'change' }]
}

async function load() {
  loading.value = true
  try {
    rooms.value = await adminRooms()
  } finally {
    loading.value = false
  }
}

function openCreate() {
  Object.assign(form, emptyForm())
  dialogVisible.value = true
}

function openEdit(row) {
  Object.assign(form, {
    id: row.id, name: row.name, shortName: row.shortName || '', building: row.building, floor: row.floor,
    openStart: row.openStart, openEnd: row.openEnd, rowCount: row.rowCount, colCount: row.colCount, status: row.status
  })
  dialogVisible.value = true
}

async function save() {
  await formRef.value.validate()
  saving.value = true
  try {
    const payload = { ...form }
    delete payload.id
    if (form.id) {
      await updateRoom(form.id, payload)
      ElMessage.success('自习室已更新')
    } else {
      await createRoom(payload)
      ElMessage.success('自习室已创建，座位已自动生成')
    }
    dialogVisible.value = false
    load()
  } catch (e) { /* handled */ } finally {
    saving.value = false
  }
}

async function generate(row) {
  try {
    const data = await generateSeats(row.id)
    ElMessage.success(`已生成 ${data?.created ?? 0} 个新座位`)
    load()
  } catch (e) { /* handled */ }
}

async function toggleStatus(row) {
  const next = row.status === 1 ? 0 : 1
  try {
    await ElMessageBox.confirm(`确认${next === 1 ? '开放' : '关闭'}「${row.name}」？关闭后学生将无法预约。`, '变更状态', { type: 'warning' })
  } catch (e) { return }
  await toggleRoom(row.id, next)
  ElMessage.success('状态已更新')
  load()
}

onMounted(load)
</script>

<style scoped>
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 14px; }
.room-admin-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 16px; }
.room-admin-card {
  border: 1px solid var(--line); background: var(--paper-3); padding: 16px;
  display: flex; flex-direction: column; gap: 12px; transition: border-color .15s, background .15s;
}
.room-admin-card:hover { border-color: var(--ink); background: #FCFAF4; }
.room-admin-card.off { opacity: .72; }
.rac-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
.rac-id { min-width: 0; }
.rac-name { font-family: var(--serif); font-weight: 700; font-size: 19px; line-height: 1.3; }
.rac-sub { font-size: 11.5px; color: var(--muted); margin-top: 3px; }
.rac-stats {
  display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px;
  border-top: 1px solid var(--line-soft); border-bottom: 1px solid var(--line-soft); padding: 10px 0;
}
.rac-stats > div { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.rac-stats span { font: 10px/1 var(--mono); color: var(--muted); letter-spacing: .04em; }
.rac-stats b { font-size: 12.5px; font-weight: 600; white-space: nowrap; }
.rac-foot { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
.rc-ops { display: inline-flex; gap: 10px; flex-shrink: 0; }
.rac-foot .link { font-size: 12px; }
</style>
