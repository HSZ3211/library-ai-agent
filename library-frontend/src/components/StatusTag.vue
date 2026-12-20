<template>
  <el-tag :type="meta.type || 'info'" size="small" effect="light" round>
    {{ meta.text || value || '-' }}
  </el-tag>
</template>

<script setup>
import { computed } from 'vue'
import { RESERVATION_STATUS, BORROW_STATUS, PROPOSAL_STATUS, FINE_STATUS, MESSAGE_TYPES, VIOLATION_STATUS, VIOLATION_TYPES } from '../utils/format'

const props = defineProps({
  value: { type: [String, Number], default: '' },
  kind: { type: String, default: 'reservation' }
})

const maps = {
  reservation: RESERVATION_STATUS,
  borrow: BORROW_STATUS,
  proposal: PROPOSAL_STATUS,
  fine: FINE_STATUS,
  message: MESSAGE_TYPES,
  violation: VIOLATION_STATUS,
  violationType: VIOLATION_TYPES
}

const meta = computed(() => {
  const map = maps[props.kind] || {}
  if (props.kind === 'violationType') return { text: map[props.value] || props.value, type: 'warning' }
  return map[props.value] || { text: props.value, type: 'info' }
})
</script>
