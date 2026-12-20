<template>
  <div v-if="message.role === 'user'" class="qa">
    <div class="q-line">
      <div class="sq">问</div>
      <div class="q-text" v-html="rendered" />
      <div class="q-time">{{ message.time }}</div>
    </div>
  </div>
  <div v-else class="qa">
    <div class="a-body">
      <div class="sa">答</div>
      <div class="a-wrap">
        <div class="a-text" v-html="rendered" />
        <CitationList v-if="message.citations && message.citations.length" :citations="message.citations" />
        <ProposalCard v-if="message.proposal" :proposal="message.proposal" />
        <DebugTrace v-if="message.toolTrace && message.toolTrace.length" :trace="message.toolTrace" />
        <div class="chat-meta-time">{{ message.time }}</div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import CitationList from './CitationList.vue'
import ProposalCard from './ProposalCard.vue'
import DebugTrace from './DebugTrace.vue'

const props = defineProps({ message: { type: Object, required: true } })

function escapeHtml(text) {
  return String(text || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
}

const rendered = computed(() => {
  const raw = String(props.message.content || '')
  if (!raw && props.message.streaming) {
    return '<span class="muted">正在思考…</span><span class="stream-caret"></span>'
  }
  let text = escapeHtml(raw)
  text = text.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
  text = text.replace(/\[(\d+)\]/g, '<sup>[$1]</sup>')
  if (props.message.streaming) text += '<span class="stream-caret"></span>'
  return text
})
</script>
