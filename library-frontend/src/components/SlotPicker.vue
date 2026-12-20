<template>
  <div class="flex wrap">
    <el-select
      :model-value="startSlot"
      placeholder="开始时段"
      style="width: 150px"
      @update:model-value="onStart"
    >
      <el-option
        v-for="slot in startOptions"
        :key="slot.slotIndex"
        :label="`${slot.slotIndex}. ${fmtTime(slot.startTime)}`"
        :value="slot.slotIndex"
      />
    </el-select>
    <span class="muted">至</span>
    <el-select
      :model-value="endSlot"
      placeholder="结束时段"
      style="width: 170px"
      @update:model-value="(value) => $emit('update:endSlot', value)"
    >
      <el-option
        v-for="slot in endOptions"
        :key="slot.slotIndex"
        :label="`${slot.slotIndex}. ${fmtTime(slot.endTime)}`"
        :value="slot.slotIndex"
      />
    </el-select>
    <span class="muted" style="font-size: 12px">最多连续 4 个时段</span>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { fmtTime } from '../utils/format'

const props = defineProps({
  startSlot: { type: Number, default: null },
  endSlot: { type: Number, default: null },
  slots: { type: Array, default: () => [] },
  minSlot: { type: Number, default: 1 },
  maxSlot: { type: Number, default: 14 }
})

const emit = defineEmits(['update:startSlot', 'update:endSlot'])

const startOptions = computed(() => props.slots.filter((s) => s.slotIndex >= props.minSlot && s.slotIndex <= props.maxSlot))
const endOptions = computed(() => {
  const start = props.startSlot || props.minSlot
  return props.slots.filter((s) => s.slotIndex >= start && s.slotIndex <= Math.min(props.maxSlot, start + 3))
})

function onStart(value) {
  emit('update:startSlot', value)
  const maxEnd = Math.min(props.maxSlot, value + 3)
  if (!props.endSlot || props.endSlot < value) emit('update:endSlot', value)
  else if (props.endSlot > maxEnd) emit('update:endSlot', maxEnd)
}
</script>
