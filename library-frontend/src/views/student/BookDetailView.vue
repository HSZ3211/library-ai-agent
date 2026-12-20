<template>
  <div class="page" v-loading="loading">
    <div class="pagehead">
      <div class="flex" style="align-items: flex-start">
        <button class="btn btn-sm" style="margin-top: 4px" @click="$router.back()">← 返回</button>
        <div>
          <div class="kicker">CATALOGUE / 馆藏详情</div>
          <h1>{{ book.title || '图书详情' }}</h1>
          <div class="sub">{{ book.author }} 著 · {{ book.category }} · {{ book.location || '馆藏' }}</div>
        </div>
      </div>
      <div class="ph-right">
        <button class="btn btn-ink" :disabled="!available || borrowing" @click="borrow">
          {{ borrowing ? '办理中…' : available ? '借阅此书（自动分配在馆副本） →' : '暂无可借副本' }}
        </button>
      </div>
    </div>

    <div class="detail-grid">
      <section>
        <div class="detail-hero">
          <div class="book-cover big">{{ (book.title || '书').slice(0, 1) }}</div>
          <div class="grow">
            <h3 class="detail-title">{{ book.title }}</h3>
            <div class="flex wrap" style="margin-top: 10px">
              <span class="tag ink">{{ book.category }}</span>
              <span class="tag" :class="available ? 'blue' : 'red'">{{ available ? `可借 ${book.availableCopies} 册` : '暂无可借' }}</span>
              <span v-if="book.price != null" class="tag">定价 ¥{{ Number(book.price).toFixed(2) }}</span>
            </div>
            <div class="bd-info" style="margin-top: 16px">
              <div class="bd-row"><span>ISBN</span><b class="mono">{{ book.isbn || '-' }}</b></div>
              <div class="bd-row"><span>出版社</span><b>{{ book.publisher || '-' }}</b></div>
              <div class="bd-row"><span>出版年份</span><b>{{ book.publishYear || '-' }}</b></div>
              <div class="bd-row"><span>馆藏位置</span><b>{{ book.location || '-' }}</b></div>
              <div class="bd-row"><span>总副本 / 可借</span><b class="mono">{{ book.totalCopies ?? '-' }} / {{ book.availableCopies ?? '-' }}</b></div>
            </div>
          </div>
        </div>
        <div class="summary">
          <div class="sec-head" style="margin-bottom: 10px"><div><h3>内容简介</h3><span class="en">SUMMARY</span></div></div>
          <p class="detail-summary">{{ book.summary || '暂无简介。' }}</p>
        </div>
      </section>

      <aside>
        <div class="sec-head">
          <div><h3>副本列表</h3><span class="en">COPIES</span></div>
          <span class="small muted">共 {{ copies.length }} 册</span>
        </div>
        <div class="copy-title-row"><span>条码 / 位置</span><span>状态</span></div>
        <div v-for="copy in copies" :key="copy.id" class="copy-row">
          <span>{{ copy.barcode }} · {{ copy.location || '-' }}</span>
          <span :style="{ color: copyMeta(copy.status).text === '在馆' ? 'var(--blue)' : copyMeta(copy.status).text === '借出' ? 'var(--red)' : 'var(--muted)' }">
            {{ copyMeta(copy.status).text }}
          </span>
        </div>
        <div v-if="!copies.length" class="muted small" style="padding: 14px 0">暂无副本</div>

        <div class="rule-notes" style="grid-template-columns: 1fr; margin-top: 22px">
          <div><span>借期</span><div>本科生 30 天；研究生与教职工 90 天，文学类图书统一 30 天。</div></div>
          <div><span>续借</span><div>续借期限 30 天，须在到期前 10 天内办理，文学类图书不得续借。</div></div>
          <div><span>超期</span><div>超期占用费 0.10 元/天/本，累计不超过书价。</div></div>
        </div>
      </aside>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { getBookDetail } from '../../api/book'
import { borrowBook } from '../../api/borrow'

const route = useRoute()
const book = ref({})
const copies = ref([])
const loading = ref(false)
const borrowing = ref(false)

const available = computed(() => Number(book.value.availableCopies || 0) > 0)

function copyMeta(status) {
  if (Number(status) === 0) return { text: '在馆', type: 'success' }
  if (Number(status) === 1) return { text: '借出', type: 'warning' }
  return { text: '不可借', type: 'info' }
}

async function load() {
  loading.value = true
  try {
    const data = await getBookDetail(route.params.id)
    book.value = data?.book || {}
    copies.value = data?.copies || []
  } finally {
    loading.value = false
  }
}

async function borrow() {
  borrowing.value = true
  try {
    const record = await borrowBook({ bookId: book.value.id })
    ElMessage.success(`借阅成功，应还日期 ${record.dueDate}`)
    await load()
  } catch (e) {
    // interceptor shows reason
  } finally {
    borrowing.value = false
  }
}

onMounted(load)
watch(() => route.params.id, load)
</script>

<style scoped>
.detail-grid { display: grid; grid-template-columns: 1.35fr .9fr; gap: 34px; }
.detail-hero { display: flex; gap: 22px; align-items: flex-start; border-top: 1px solid var(--ink); padding-top: 18px; }
.detail-title { font-family: var(--serif); font-size: 25px; font-weight: 700; line-height: 1.3; }
.summary { margin-top: 22px; }
.detail-summary { font-size: 13.5px; line-height: 1.95; color: var(--ink-2); }
.copy-title-row { display: flex; justify-content: space-between; padding: 10px 0; font: 600 10px/1 var(--mono); letter-spacing: .12em; color: var(--muted); border-bottom: 1px solid var(--line); }
.copy-row { padding: 9px 0; }
@media (max-width: 900px) { .detail-grid { grid-template-columns: 1fr; } }
</style>
