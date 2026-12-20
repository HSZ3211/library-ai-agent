<template>
  <div class="page">
    <div class="pagehead">
      <div>
        <div class="kicker">02 / CATALOGUE</div>
        <h1>馆藏目录</h1>
        <div class="sub">按书名、作者或 ISBN 检索 · 共 {{ total }} 种图书</div>
      </div>
      <div class="ph-right">
        <span class="tag">在架 {{ total }} 种</span>
        <button class="btn btn-sm" @click="askAI">问小渡</button>
      </div>
    </div>

    <div class="search-row">
      <div class="search-box">
        <span class="sb-prefix">检索</span>
        <input v-model="query.keyword" placeholder="输入书名、作者或 ISBN，如：数据结构 / 余华 / 9787302562109" @keyup.enter="search(1)">
      </div>
      <select v-model="query.category" @change="search(1)">
        <option value="">全部分类</option>
        <option v-for="category in categories" :key="category" :value="category">{{ category }}</option>
      </select>
      <button class="btn" :class="{ 'btn-ink': query.availableOnly }" style="padding: 0 18px" @click="toggleAvailable">
        {{ query.availableOnly ? '仅看可借 ✓' : '仅看可借' }}
      </button>
      <button class="btn btn-ink" style="padding: 0 24px" @click="search(1)">检索</button>
    </div>

    <div class="result-line">
      <span>检索结果 · 共 {{ total }} 种</span>
      <span>排序：默认（书目）</span>
    </div>

    <div v-loading="loading">
      <div v-if="books.length" class="book-grid-v2">
        <div v-for="book in books" :key="book.id" class="book-card-v2" @click="$router.push(`/books/${book.id}`)">
          <div class="bc-cover" :style="{ background: coverColor(book) }">
            <div class="bc-en">LIBRARY<br>COLLECTION</div>
            <div class="bc-title">{{ book.title }}</div>
            <div class="bc-cat">{{ book.category }}</div>
          </div>
          <div class="bc-body">
            <div class="bc-title-main">{{ book.title }}</div>
            <div class="bc-author">{{ book.author }}</div>
            <div class="bc-tags">
              <span class="bc-tag">{{ book.category }}</span>
              <span class="bc-tag" :class="book.availableCopies > 0 ? 'ok' : 'out'">{{ book.availableCopies > 0 ? '可借' : '已借完' }}</span>
            </div>
            <div class="bc-foot">
              <span class="bc-avail" :class="{ out: !(book.availableCopies > 0) }">可借 {{ book.availableCopies ?? 0 }} / {{ book.totalCopies ?? 0 }}</span>
              <span class="bc-year">{{ book.publishYear || '—' }}</span>
            </div>
          </div>
        </div>
      </div>
      <EmptyState v-else-if="!loading" text="没有找到匹配的图书，试试其他关键词" icon="Search" />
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
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { getCategories, searchBooks } from '../../api/book'
import { useAgentStore } from '../../stores/agent'
import EmptyState from '../../components/EmptyState.vue'

const agent = useAgentStore()
const categories = ref([])
const books = ref([])
const total = ref(0)
const loading = ref(false)
const query = reactive({ keyword: '', category: '', availableOnly: false, page: 1, size: 12 })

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

const rangeStart = computed(() => total.value ? (query.page - 1) * query.size + 1 : 0)
const rangeEnd = computed(() => Math.min(query.page * query.size, total.value))

async function load() {
  loading.value = true
  try {
    const data = await searchBooks({
      keyword: query.keyword || undefined,
      category: query.category || undefined,
      availableOnly: query.availableOnly,
      page: query.page,
      size: query.size
    })
    books.value = data?.list || []
    total.value = data?.total || 0
  } finally {
    loading.value = false
  }
}

function search(page = 1) {
  query.page = page
  load()
}

function toggleAvailable() {
  query.availableOnly = !query.availableOnly
  search(1)
}

function askAI() {
  agent.drawerOpen = true
  agent.send('有没有推荐的计算机相关图书？')
}

onMounted(async () => {
  load()
  try {
    categories.value = await getCategories()
  } catch (e) {
    categories.value = []
  }
})
</script>

<style scoped>
.result-line {
  display: flex; justify-content: space-between; align-items: center;
  padding: 8px 0 10px; border-bottom: 1px solid var(--ink);
  font: 11px/1.4 var(--mono); letter-spacing: .06em; color: var(--muted);
  margin-bottom: 18px;
}
.book-grid-v2 {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(310px, 1fr));
  gap: 16px;
}
.book-card-v2 {
  display: flex; gap: 14px; padding: 14px;
  background: var(--paper-3);
  border: 1px solid var(--line);
  cursor: pointer; min-height: 142px;
  transition: border-color .15s, background .15s;
}
.book-card-v2:hover { border-color: var(--ink); background: #FCFAF4; }
.bc-cover {
  width: 82px; flex: 0 0 82px; min-height: 114px;
  color: #F5F1E6; padding: 9px 8px 8px;
  display: flex; flex-direction: column; justify-content: space-between;
  position: relative; overflow: hidden;
}
.bc-en { font: 600 6px/1.5 var(--mono); letter-spacing: .14em; opacity: .72; }
.bc-title {
  font-family: var(--serif); font-size: 14px; font-weight: 700; line-height: 1.35;
  display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden;
  word-break: break-all;
}
.bc-cat { font: 9px/1 var(--mono); opacity: .85; letter-spacing: .04em; }
.bc-body { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.bc-title-main {
  font-family: var(--serif); font-size: 17px; font-weight: 700; line-height: 1.35;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}
.bc-author {
  font-size: 12px; color: var(--muted); margin-top: 4px;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.bc-tags { display: flex; gap: 6px; margin-top: 9px; flex-wrap: wrap; }
.bc-tag {
  font-size: 11px; line-height: 1; padding: 4px 8px;
  background: var(--paper); border: 1px solid var(--line); color: var(--ink-2);
  border-radius: 999px;
}
.bc-tag.ok { background: #E7ECDF; border-color: #C4D0B8; color: #4E6248; }
.bc-tag.out { background: var(--red-wash); border-color: #DDB6A9; color: var(--red); }
.bc-foot { margin-top: auto; padding-top: 10px; display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
.bc-avail { font-family: var(--mono); font-size: 13px; font-weight: 600; color: #4E6248; letter-spacing: .02em; }
.bc-avail.out { color: var(--red); }
.bc-year { font: 11px/1 var(--mono); color: var(--muted); }
.grid-pager {
  display: flex; justify-content: space-between; align-items: center;
  margin-top: 22px; padding-top: 14px; border-top: 1px solid var(--line);
  font: 12px/1 var(--mono); color: var(--muted);
}
@media (max-width: 720px) {
  .book-grid-v2 { grid-template-columns: 1fr; }
}
</style>
