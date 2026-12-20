<template>
  <div class="soft-empty">
    <div class="icon"><el-icon><component :is="icon" /></el-icon></div>
    <div>{{ text }}</div>
    <div v-if="$slots.default" style="margin-top: 14px"><slot /></div>
  </div>
</template>

<script setup>
defineProps({
  text: { type: String, default: '暂无数据' },
  icon: { type: String, default: 'Files' }
})
</script>
