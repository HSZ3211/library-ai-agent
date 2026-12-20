<template>
  <div class="chat-shell" :class="{ compact }">
    <aside v-if="!compact" class="chat-side">
      <div class="chat-side-head">
        <button class="btn btn-sm btn-ink" style="width: 100%" @click="newChat">＋ 新建咨询</button>
      </div>
      <div class="chat-convs">
        <div
          v-for="conv in agent.conversations"
          :key="conv.id"
          class="conv-item"
          :class="{ active: conv.id === agent.conversationId }"
          @click="openConversation(conv.id)"
        >
          <div class="row-between">
            <span class="t">{{ conv.title || '未命名对话' }}</span>
            <el-icon class="muted" @click.stop="removeConversation(conv.id)"><Delete /></el-icon>
          </div>
          <div class="m">{{ shortTime(conv.updateTime || conv.createTime) }} · {{ conv.messageCount || 0 }} 条消息</div>
        </div>
        <EmptyState v-if="!agent.conversations.length" text="暂无咨询记录" icon="ChatDotRound" />
      </div>
      <div class="agent-side-title">服务说明 / NOTES</div>
      <p>回答只依据馆规文档并标注来源章节；未收录的问题会提示咨询馆员。小渡不直接取消预约或办理借还。</p>
    </aside>

    <main class="chat-main">
      <div v-if="compact && agent.conversationId" class="row-between" style="padding: 10px 0 8px; border-bottom: 1px solid var(--line-soft); margin-bottom: 4px">
        <span class="mono small muted">会话 #{{ agent.conversationId }}</span>
        <button class="link" @click="newChat">新建咨询</button>
      </div>
      <div ref="bodyRef" class="chat-body">
        <MessageBubble v-for="(message, index) in agent.messages" :key="index" :message="message" />
        <div v-if="agent.loading && !hasStreaming" class="qa">
          <div class="a-body">
            <div class="sa">答</div>
            <div class="a-wrap"><div class="a-text muted" style="font-size: 13px">正在检索馆规知识库与座位信息…</div></div>
          </div>
        </div>
      </div>

      <div v-if="compact" class="quick-row">
        <button v-for="question in QUICK_QUESTIONS" :key="question" class="quick-chip" @click="send(question)">{{ question }}</button>
      </div>

      <div class="agent-input">
        <el-input
          v-model="draft"
          type="textarea"
          :autosize="{ minRows: 1, maxRows: 4 }"
          resize="none"
          placeholder="输入问题，例如：帮我约明天下午2点到4点，图书馆三层"
          @keydown.enter.exact.prevent="send()"
        />
        <button class="btn btn-ink" :disabled="!draft.trim() || agent.loading" @click="send()">递交 →</button>
      </div>
    </main>

    <aside v-if="!compact" class="agent-right">
      <h4>常见问题 / QUICK ASK</h4>
      <ul class="quick-q">
        <li v-for="question in QUICK_QUESTIONS" :key="question" @click="send(question)">{{ question }}</li>
      </ul>
      <h4>馆规速查 / RULES</h4>
      <div class="mini-rules">
        <div><span>本科生</span><b>10 册 · 30 天</b></div>
        <div><span>研究生 / 教职工</span><b>20 册 · 90 天</b></div>
        <div><span>文学类上限</span><b>3 / 5 册</b></div>
        <div><span>续借</span><b>30 天 · 提前 10 天</b></div>
        <div><span>超期占用费</span><b>0.10 元 / 天</b></div>
        <div><span>欠款锁定</span><b>1 元 / 5 元</b></div>
      </div>
    </aside>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useAgentStore } from '../../stores/agent'
import { QUICK_QUESTIONS } from '../../utils/constants'
import MessageBubble from './MessageBubble.vue'
import EmptyState from '../EmptyState.vue'

const props = defineProps({ compact: { type: Boolean, default: false } })
const agent = useAgentStore()
const draft = ref('')
const bodyRef = ref(null)
const hasStreaming = computed(() => agent.messages.some((m) => m.streaming))

function shortTime(value) {
  return value ? String(value).replace('T', ' ').slice(5, 16) : ''
}

async function scrollBottom() {
  await nextTick()
  if (bodyRef.value) bodyRef.value.scrollTop = bodyRef.value.scrollHeight
}

watch(() => agent.messages.length, scrollBottom)
watch(() => agent.messages[agent.messages.length - 1]?.content, scrollBottom)
watch(() => agent.loading, scrollBottom)

onMounted(async () => {
  if (agent.conversationId && !agent.messages.length) {
    try {
      await agent.loadConversation(agent.conversationId)
    } catch (e) {
      await agent.newChat()
    }
  } else {
    agent.ensureWelcome()
  }
  agent.refreshConversations()
  scrollBottom()
})

async function send(text) {
  const value = (text ?? draft.value).trim()
  if (!value) return
  draft.value = ''
  await agent.send(value)
}

async function newChat() {
  await agent.newChat()
}

async function openConversation(id) {
  if (id === agent.conversationId) return
  try {
    await agent.loadConversation(id)
    scrollBottom()
  } catch (e) {
    ElMessage.error('加载会话失败')
  }
}

async function removeConversation(id) {
  try {
    await ElMessageBox.confirm('删除该咨询记录？', '提示', { type: 'warning' })
    await agent.deleteConversation(id)
  } catch (e) {
    // cancelled
  }
}
</script>
