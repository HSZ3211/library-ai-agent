<template>
  <div>
    <div class="seat-legend">
      <span class="legend-item"><span class="legend-box free" />可选</span>
      <span class="legend-item"><span class="legend-box busy" />已占用</span>
      <span class="legend-item"><span class="legend-box selected" />已选择</span>
      <span class="legend-item muted">点击座位选择</span>
    </div>
    <div class="seat-stage">
      <div class="seat-grid" :style="gridStyle">
        <template v-for="row in rows" :key="row.rowNo">
          <div class="seat-aisle" style="width: 22px; font-size: 11px; color: var(--muted); display: grid; place-items: center">
            {{ row.rowNo }}
          </div>
          <button
            v-for="seat in row.seats"
            :key="seat.id"
            class="seat"
            :class="{
              busy: !isFree(seat),
              selected: seat.id === selectedId,
              disabled: !isFree(seat)
            }"
            :disabled="!isFree(seat)"
            :title="seat.seatNo"
            @click="$emit('select', seat)"
          >
            {{ seat.seatNo }}
          </button>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  seats: { type: Array, default: () => [] },
  selectedId: { type: [Number, String], default: null },
  colCount: { type: Number, default: 6 }
})

defineEmits(['select'])

function isFree(seat) {
  return Number(seat.status) === 1 && (!seat.occupiedSlots || seat.occupiedSlots.length === 0)
}

const rows = computed(() => {
  const map = new Map()
  for (const seat of props.seats || []) {
    if (!map.has(seat.rowNo)) map.set(seat.rowNo, [])
    map.get(seat.rowNo).push(seat)
  }
  return [...map.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([rowNo, seats]) => ({ rowNo, seats: seats.sort((a, b) => a.colNo - b.colNo) }))
})

const gridStyle = computed(() => ({
  gridTemplateColumns: `22px repeat(${props.colCount}, 42px)`
}))
</script>
