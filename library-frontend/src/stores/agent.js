import { defineStore } from 'pinia'
import * as agentApi from '../api/agent'
import { parseJson } from '../utils/format'

const CONV_KEY = 'library_agent_conversation'

function nowText() {
  const d = new Date()
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

const WELCOME = '你好，我是小渡，静读图书馆的智能馆员。\n我可以回答借阅规则、查询信用与借阅、查找图书，也可以为你生成座位预约申请单（确认后生效）。\n试试：帮我约明天下午2点到4点，图书馆三层。'

export const useAgentStore = defineStore('agent', {
  state: () => ({
    conversationId: Number(sessionStorage.getItem(CONV_KEY)) || null,
    messages: [],
    conversations: [],
    loading: false,
    drawerOpen: false
  }),
  actions: {
    ensureWelcome() {
      if (!this.messages.length) {
        this.messages.push({ role: 'assistant', content: WELCOME, citations: [], toolTrace: [], proposal: null, time: nowText() })
      }
    },
    openDrawer() {
      this.drawerOpen = true
      this.ensureWelcome()
      this.refreshConversations()
    },
    async refreshConversations() {
      try {
        this.conversations = await agentApi.listConversations()
      } catch (e) {
        this.conversations = []
      }
    },
    async newChat() {
      this.conversationId = null
      sessionStorage.removeItem(CONV_KEY)
      this.messages = []
      this.ensureWelcome()
    },
    async loadConversation(id) {
      const rows = await agentApi.getConversation(id)
      this.conversationId = id
      sessionStorage.setItem(CONV_KEY, String(id))
      this.messages = rows.map((row) => ({
        role: row.role,
        content: row.content,
        citations: parseJson(row.citationsJson, []),
        toolTrace: parseJson(row.toolCallsJson, []),
        proposal: parseJson(row.proposalJson, null),
        traceId: row.traceId,
        time: row.createTime ? String(row.createTime).slice(11, 16) : ''
      }))
      this.ensureWelcome()
    },
    async deleteConversation(id) {
      await agentApi.deleteConversation(id)
      if (this.conversationId === id) await this.newChat()
      await this.refreshConversations()
    },
    async send(text) {
      const content = text.trim()
      if (!content || this.loading) return
      this.messages.push({ role: 'user', content, time: nowText() })
      this.loading = true
      this.messages.push({
        role: 'assistant',
        content: '',
        citations: [],
        toolTrace: [],
        proposal: null,
        traceId: '',
        streaming: true,
        time: nowText()
      })
      const index = this.messages.length - 1
      try {
        const payload = { message: content }
        if (this.conversationId) payload.conversationId = this.conversationId
        const data = await agentApi.chatStream(payload, {
          onDelta: (chunk) => {
            const message = this.messages[index]
            if (message) message.content += chunk
          }
        })
        const message = this.messages[index]
        if (message) {
          message.content = data.reply ?? message.content
          message.citations = data.citations || []
          message.toolTrace = data.toolTrace || []
          message.proposal = data.proposal || null
          message.traceId = data.traceId || ''
          message.streaming = false
        }
        if (data.conversationId) {
          this.conversationId = data.conversationId
          sessionStorage.setItem(CONV_KEY, String(this.conversationId))
        }
        this.refreshConversations()
      } catch (error) {
        const message = this.messages[index]
        if (message && message.role === 'assistant') {
          if (!message.content) {
            message.content = `抱歉，小渡暂时不可用：${error.message || '请稍后再试'}。你仍然可以使用手动预约。`
            message.error = true
          } else {
            message.content += `\n\n（回复中断：${error.message || '连接异常'}）`
          }
          message.streaming = false
        } else {
          this.messages.push({
            role: 'assistant',
            content: `抱歉，小渡暂时不可用：${error.message || '请稍后再试'}。你仍然可以使用手动预约。`,
            citations: [],
            toolTrace: [],
            proposal: null,
            error: true,
            time: nowText()
          })
        }
      } finally {
        this.loading = false
      }
    },
    findProposal(proposalId) {
      for (const message of this.messages) {
        if (message.proposal?.proposalId === proposalId) return message
      }
      return null
    },
    async confirm(proposalId) {
      const reservation = await agentApi.confirmProposal(proposalId)
      const message = this.findProposal(proposalId)
      if (message) {
        message.proposal = {
          ...message.proposal,
          status: 'CONFIRMED',
          reservationId: reservation.id,
          reservationNo: reservation.reservationNo,
          checkinCode: reservation.checkinCode
        }
      }
      window.dispatchEvent(new CustomEvent('reservation-updated'))
      return reservation
    },
    async alternative(proposalId) {
      const proposal = await agentApi.useAlternative(proposalId)
      const message = this.findProposal(proposalId)
      if (message) {
        message.proposal = { ...message.proposal, status: 'CANCELLED' }
        this.messages.push({
          role: 'assistant',
          content: `已为你换到 ${proposal.seatNo}（${proposal.roomName}），请在下方新提案中确认。`,
          citations: [],
          toolTrace: [],
          proposal,
          time: nowText()
        })
      }
      return proposal
    },
    async cancelProposal(proposalId) {
      await agentApi.cancelProposal(proposalId)
      const message = this.findProposal(proposalId)
      if (message) message.proposal = { ...message.proposal, status: 'CANCELLED' }
    }
  }
})
