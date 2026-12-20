<template>
  <div class="page">
    <div class="pagehead">
      <div>
        <div class="kicker">ADMIN / ACQUISITION</div>
        <h1>馆藏管理</h1>
        <div class="sub">维护书目信息、书价、上下架状态与馆藏副本</div>
      </div>
      <div class="ph-right"><button class="btn btn-ink" @click="openCreate">＋ 新增图书</button></div>
    </div>

    <div class="search-row">
      <div class="search-box">
        <span class="sb-prefix">检索</span>
        <input v-model="query.keyword" placeholder="书名 / 作者 / ISBN，如：数据结构 / 余华" @keyup.enter="search(1)">
      </div>
      <select v-model="query.category" @change="search(1)">
        <option value="">全部分类</option>
        <option v-for="c in categories" :key="c" :value="c">{{ c }}</option>
      </select>
      <select v-model="query.status" @change="search(1)">
        <option value="">全部状态</option>
        <option value="on">在架</option>
        <option value="off">已下架</option>
      </select>
      <button class="btn btn-ink" style="padding: 0 24px" @click="search(1)">检索</button>
    </div>

    <div class="result-line">
      <span>馆藏书目 · 共 {{ total }} 种</span>
      <span>排序：默认（书目）</span>
    </div>

    <div v-loading="loading">
      <div v-if="rows.length" class="book-grid-v2 admin-book-grid">
        <div
          v-for="book in rows"
          :key="book.id"
          class="book-card-v2 admin-book-card"
          :class="{ off: book.status !== 1 }"
        >
          <div class="bc-cover" :style="{ background: coverColor(book) }">
            <div class="bc-en">LIBRARY<br>COLLECTION</div>
            <div class="bc-title">{{ book.title }}</div>
            <div class="bc-cat">{{ book.category }}</div>
          </div>
          <div class="bc-body">
            <div class="bc-title-main">{{ book.title }}</div>
            <div class="bc-author">{{ book.author }}<template v-if="book.isbn"> · {{ book.isbn }}</template></div>
            <div class="bc-tags">
              <span class="bc-tag">{{ book.category }}</span>
              <span class="bc-tag" :class="book.status === 1 ? 'ok' : 'out'">{{ book.status === 1 ? '在架' : '已下架' }}</span>
              <span class="bc-tag">¥{{ book.price != null ? Number(book.price).toFixed(2) : '—' }}</span>
            </div>
            <div class="bc-meta">
              <span>{{ book.location || '位置未设置' }}</span>
              <span>{{ book.publishYear || '—' }}</span>
            </div>
            <div class="bc-foot">
              <span class="bc-avail" :class="{ out: !(book.availableCopies > 0) }">可借 {{ book.availableCopies ?? 0 }} / {{ book.totalCopies ?? 0 }}</span>
              <span class="bc-ops">
                <button class="link" @click="openCopies(book)">副本</button>
                <button class="link" @click="openEdit(book)">编辑</button>
                <button class="link" :class="{ 'link-red': book.status === 1 }" @click="toggleStatus(book)">
                  {{ book.status === 1 ? '下架' : '上架' }}
                </button>
              </span>
            </div>
          </div>
        </div>
      </div>
      <EmptyState v-else-if="!loading" text="暂无图书" icon="Collection" />
    </div>

    <div v-if="total > 0" class="grid-pager">
      <span>显示 {{ rangeStart }}–{{ rangeEnd }} 条，共 {{ total }} 条</span>
      <el-pagination
        v-if="total > query.size"
        v-model:current-page="query.page"
        :page-size="query.size"
        :total="total"
        layout="prev, pager, next"
        background
        @current-change="load"
      />
    </div>

    <el-dialog v-model="dialogVisible" :title="form.id ? '编辑图书' : '新增图书'" width="600px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="86px">
        <div class="form-grid">
          <el-form-item label="书名" prop="title"><el-input v-model="form.title" /></el-form-item>
          <el-form-item label="作者" prop="author"><el-input v-model="form.author" /></el-form-item>
          <el-form-item label="ISBN"><el-input v-model="form.isbn" /></el-form-item>
          <el-form-item label="分类" prop="category">
            <el-select v-model="form.category" filterable allow-create style="width: 100%">
              <el-option v-for="c in categoryOptions" :key="c" :label="c" :value="c" />
            </el-select>
          </el-form-item>
          <el-form-item label="出版社"><el-input v-model="form.publisher" /></el-form-item>
          <el-form-item label="出版年"><el-input-number v-model="form.publishYear" :min="1900" :max="2100" controls-position="right" style="width: 100%" /></el-form-item>
          <el-form-item label="书价（元）"><el-input-number v-model="form.price" :min="0" :precision="2" :step="1" controls-position="right" style="width: 100%" /></el-form-item>
          <el-form-item label="馆藏位置"><el-input v-model="form.location" placeholder="如 A区-3排-2层" /></el-form-item>
          <el-form-item label="状态">
            <el-radio-group v-model="form.status">
              <el-radio :value="1">在架</el-radio>
              <el-radio :value="0">下架</el-radio>
            </el-radio-group>
          </el-form-item>
        </div>
        <el-form-item label="简介"><el-input v-model="form.summary" type="textarea" :rows="4" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="copyVisible" :title="`副本管理 · ${currentBook?.title || ''}`" size="560px">
      <div class="copy-add">
        <el-input v-model="copyForm.barcode" placeholder="副本条码，如 B0001-01" style="width: 210px" />
        <el-input v-model="copyForm.location" placeholder="位置（可选）" style="width: 170px" />
        <el-button type="primary" :loading="addingCopy" @click="addCopy">添加副本</el-button>
      </div>
      <el-table :data="copies" size="small" style="margin-top: 14px">
        <el-table-column prop="barcode" label="条码" min-width="130" />
        <el-table-column prop="location" label="位置" min-width="120" />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="copyType(row.status).type">{{ copyType(row.status).text }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="90">
          <template #default="{ row }">
            <el-button
              v-if="row.status !== 1"
              size="small"
              text
              :type="row.status === 0 ? 'danger' : 'success'"
              @click="toggleCopy(row)"
            >{{ row.status === 0 ? '停用' : '启用' }}</el-button>
            <span v-else class="muted" style="font-size: 11px">借出中</span>
          </template>
        </el-table-column>
      </el-table>
      <EmptyState v-if="!copies.length" text="暂无副本，请先添加" icon="Files" />
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  addCopy as addCopyApi, adminBooks, createBook, listCopies, toggleBook, toggleCopy as toggleCopyApi, updateBook
} from '../../api/admin'
import { getCategories } from '../../api/book'
import { BOOK_CATEGORIES } from '../../utils/constants'
import EmptyState from '../../components/EmptyState.vue'

const rows = ref([])
const total = ref(0)
const loading = ref(false)
const categories = ref([])
const query = reactive({ keyword: '', category: '', status: '', page: 1, size: 10 })
const rangeStart = computed(() => total.value ? (query.page - 1) * query.size + 1 : 0)
const rangeEnd = computed(() => Math.min(query.page * query.size, total.value))

// 与馆藏目录（学生端）一致的封面色板，保证两端卡片视觉一致。
const COVER_BY_CATEGORY = {
  计算机: '#4B3B2C',
  文学: '#A64B35',
  历史: '#A07A42',
  经济管理: '#5E7358',
  自然科学: '#3E4A52',
  艺术: '#6B4A55',
  哲学: '#6E5843',
  外语: '#7A5C4A'
}
const COVER_FALLBACK = ['#4B3B2C', '#A64B35', '#5E7358', '#A07A42', '#6B4A55', '#6E5843', '#3E4A52']

function coverColor(book) {
  return COVER_BY_CATEGORY[book.category] || COVER_FALLBACK[(Number(book.id) || 0) % COVER_FALLBACK.length]
}

const dialogVisible = ref(false)
const saving = ref(false)
const formRef = ref(null)
const emptyForm = () => ({
  id: null, isbn: '', title: '', author: '', publisher: '', category: '', publishYear: null,
  price: 0, location: '', summary: '', status: 1
})
const form = reactive(emptyForm())
const rules = {
  title: [{ required: true, message: '请输入书名', trigger: 'blur' }],
  author: [{ required: true, message: '请输入作者', trigger: 'blur' }],
  category: [{ required: true, message: '请选择分类', trigger: 'change' }]
}

const copyVisible = ref(false)
const currentBook = ref(null)
const copies = ref([])
const copyForm = reactive({ barcode: '', location: '' })
const addingCopy = ref(false)

const categoryOptions = ref([...BOOK_CATEGORIES])

async function load() {
  loading.value = true
  try {
    const data = await adminBooks({
      keyword: query.keyword || undefined,
      category: query.category || undefined,
      status: query.status === 'on' ? 1 : query.status === 'off' ? 0 : undefined,
      page: query.page,
      size: query.size
    })
    rows.value = data?.list || []
    total.value = data?.total || 0
  } finally {
    loading.value = false
  }
}

function search(page = 1) {
  query.page = page
  load()
}

function openCreate() {
  Object.assign(form, emptyForm())
  dialogVisible.value = true
}

function openEdit(row) {
  Object.assign(form, {
    id: row.id, isbn: row.isbn || '', title: row.title, author: row.author, publisher: row.publisher || '',
    category: row.category, publishYear: row.publishYear || null, price: row.price != null ? Number(row.price) : 0,
    location: row.location || '', summary: row.summary || '', status: row.status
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
      await updateBook(form.id, payload)
      ElMessage.success('图书已更新')
    } else {
      await createBook(payload)
      ElMessage.success('图书已新增，记得添加副本')
    }
    dialogVisible.value = false
    load()
  } catch (e) { /* handled */ } finally {
    saving.value = false
  }
}

async function toggleStatus(row) {
  const next = row.status === 1 ? 0 : 1
  try {
    await ElMessageBox.confirm(`确认${next === 1 ? '上架' : '下架'}《${row.title}》？`, '变更状态', { type: 'warning' })
  } catch (e) { return }
  await toggleBook(row.id, next)
  ElMessage.success('状态已更新')
  load()
}

function copyType(status) {
  if (Number(status) === 0) return { text: '在馆', type: 'success' }
  if (Number(status) === 1) return { text: '借出', type: 'warning' }
  return { text: '停用', type: 'info' }
}

async function openCopies(row) {
  currentBook.value = row
  copyForm.barcode = ''
  copyForm.location = row.location || ''
  copyVisible.value = true
  await loadCopies(row.id)
}

async function loadCopies(bookId) {
  copies.value = await listCopies(bookId)
}

async function addCopy() {
  if (!copyForm.barcode.trim()) return ElMessage.warning('请输入副本条码')
  addingCopy.value = true
  try {
    await addCopyApi(currentBook.value.id, { ...copyForm })
    ElMessage.success('副本已添加')
    copyForm.barcode = ''
    await loadCopies(currentBook.value.id)
    load()
  } catch (e) { /* handled */ } finally {
    addingCopy.value = false
  }
}

async function toggleCopy(row) {
  const next = row.status === 0 ? 2 : 0
  try {
    await toggleCopyApi(row.id, next)
    ElMessage.success('副本状态已更新')
    await loadCopies(currentBook.value.id)
    load()
  } catch (e) { /* handled */ }
}

onMounted(async () => {
  load()
  try {
    categories.value = await getCategories()
    categoryOptions.value = [...new Set([...BOOK_CATEGORIES, ...categories.value])]
  } catch (e) { /* ignore */ }
})
</script>

<style scoped>
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 14px; }
.copy-add { display: flex; gap: 10px; flex-wrap: wrap; }
.admin-book-grid { grid-template-columns: repeat(auto-fill, minmax(350px, 1fr)); }
.admin-book-card { cursor: default; }
.admin-book-card.off .bc-cover { filter: grayscale(.55); opacity: .72; }
.bc-meta {
  display: flex; justify-content: space-between; gap: 8px;
  margin-top: 8px; font: 11px/1.4 var(--mono); color: var(--muted);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.bc-ops { display: inline-flex; gap: 10px; flex-shrink: 0; }
.bc-ops .link { font-size: 12px; }
.admin-book-card .bc-foot { padding-top: 8px; margin-top: 6px; border-top: 1px dashed var(--line); }
</style>
