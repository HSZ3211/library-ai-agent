<template>
  <div v-if="citations && citations.length" class="citation-list">
    <div v-for="citation in citations" :key="citation.index" class="citation">
      <div>
        <span class="src">[{{ citation.index }}]</span>
        <span>{{ docName(citation.source) }} · {{ citation.section }}</span>
      </div>
      <div class="snippet">{{ citation.snippet }}</div>
    </div>
  </div>
</template>

<script setup>
defineProps({ citations: { type: Array, default: () => [] } })

const DOC_NAMES = {
  'borrow_rules.md': '图书借阅规则',
  'reservation_rules.md': '自习空间预约规则',
  'credit_rules.md': '信用分规则',
  'faq.md': '常见问题',
  'opening_hours.md': '图书馆开放时间',
  'reader_card.md': '读者证与校园卡管理',
  'reading_area_rules.md': '读者须知与阅览区管理规定'
}

function docName(source) {
  return DOC_NAMES[source] || String(source || '').replace('.md', '')
}
</script>
