<template>
  <div class="page">
    <div class="pagehead">
      <div>
        <div class="kicker">07 / MESSAGES</div>
        <h1>消息中心</h1>
        <div class="sub">借阅通知、预约提醒、罚金与信用变动、系统公告</div>
      </div>
      <div class="ph-right">
        <span class="tag red">未读 {{ unread }} 条</span>
        <button class="btn btn-sm" :disabled="!unread" @click="readAll">全部标为已读</button>
      </div>
    </div>

    <div class="msg-layout">
      <div>
        <div class="tabbar">
          <button v-for="tab in readTabs" :key="tab.value" :class="{ on: readMode === tab.value }" @click="switchRead(tab.value)">{{ tab.label }}</button>
        </div>
        <div class="filter-line" style="margin-top: 12px">
          <select v-model="type" @change="load(1)">
            <option value="">全部类型</option>
            <option value="BORROW">借阅</option>
            <option value="SEAT">座位</option>
            <option value="CREDIT">信用</option>
            <option value="SYSTEM">系统</option>
          </select>
          <span class="spacer"></span>
          <span class="small muted">共 {{ total }} 条 · 点击未读消息标为已读</span>
        </div>

        <div v-loading="loading">
          <div v-for="row in rows" :key="row.id" class="msg-row" @click="markRead(row)">
            <div class="msg-date">{{ dayOf(row.createTime) }}<br>{{ monthOf(row.createTime) }} 月</div>
            <div class="msg-body">
              <h4>
                <span v-if="!row.readFlag" class="unread-dot"></span>
                <span class="msg-kind">{{ typeText(row.type) }}</span>
                {{ row.title }}
              </h4>
              <p>{{ row.content }}</p>
            </div>
            <div class="msg-date" :style="!row.readFlag ? 'color: var(--red)' : ''">{{ row.readFlag ? '已读' : '未读' }}</div>
          </div>
          <EmptyState v-if="!loading && !rows.length" text="暂无消息" icon="Message" />
        </div>

        <div v-if="total > size" class="pager" style="justify-content: flex-end; margin-top: 16px">
          <el-pagination v-model:current-page="page" :page-size="size" :total="total" layout="prev, pager, next" background @current-change="load" />
        </div>
      </div>

      <aside class="notice-side">
        <h4>馆内公告 / NOTICES</h4>
        <div v-for="notice in notices.slice(0, 4)" :key="notice.id" class="ns-item">
          <b>{{ notice.title }}</b>
          <span>{{ String(notice.publishTime || notice.createTime || '').slice(0, 10) }} · 系统</span>
          <p>{{ notice.content }}</p>
        </div>
        <EmptyState v-if="!notices.length" text="暂无公告" icon="Notification" />
      </aside>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { listMessages, readAllMessages, readMessage } from '../../api/message'
import { listNotices } from '../../api/notice'
import { useMessageStore } from '../../stores/message'
import EmptyState from '../../components/EmptyState.vue'

const messageStore = useMessageStore()
const rows = ref([])
const notices = ref([])
const unread = ref(0)
const total = ref(0)
const page = ref(1)
const size = ref(20)
const readMode = ref('all')
const type = ref('')
const loading = ref(false)

const readTabs = [
  { label: '全部', value: 'all' },
  { label: '未读', value: 'unread' },
  { label: '已读', value: 'read' }
]

function typeText(value) {
  return { BORROW: '借阅', SEAT: '座位', CREDIT: '信用', SYSTEM: '系统' }[value] || value
}
function dayOf(value) { return String(value || '').slice(8, 10) || '--' }
function monthOf(value) { return String(value || '').slice(5, 7) || '-' }

function switchRead(value) {
  readMode.value = value
  load(1)
}

async function load(nextPage) {
  if (typeof nextPage === 'number') page.value = nextPage
  loading.value = true
  try {
    const data = await listMessages({
      type: type.value || undefined,
      readFlag: readMode.value === 'all' ? undefined : readMode.value === 'read' ? 1 : 0,
      page: page.value,
      size: size.value
    })
    rows.value = data?.list || []
    total.value = data?.total || 0
    await messageStore.loadUnread()
    unread.value = messageStore.unread
  } finally {
    loading.value = false
  }
}

async function markRead(row) {
  if (row.readFlag) return
  try {
    await readMessage(row.id)
    row.readFlag = 1
    await messageStore.loadUnread()
    unread.value = messageStore.unread
  } catch (e) { /* handled */ }
}

async function readAll() {
  await readAllMessages()
  ElMessage.success('已全部标记为已读')
  await messageStore.loadUnread()
  load(1)
}

onMounted(async () => {
  load(1)
  try {
    notices.value = await listNotices() || []
  } catch (e) {
    notices.value = []
  }
})
</script>
