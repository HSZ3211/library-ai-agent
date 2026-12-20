<template>
  <el-collapse v-if="trace && trace.length" class="trace">
    <el-collapse-item :title="`检索过程 · ${trace.length} 次工具调用`" name="trace">
      <div v-for="(item, index) in trace" :key="index" class="trace-line">
        <span class="trace-dot" :class="{ fail: item.ok === false }" />
        <strong style="color: var(--ink)">{{ item.name }}</strong>
        <span>{{ item.arguments ? JSON.stringify(item.arguments) : '' }}</span>
        <span style="margin-left: auto">{{ item.latencyMs || 0 }} ms</span>
        <span :style="{ color: item.ok === false ? 'var(--red)' : 'var(--blue)' }">{{ item.ok === false ? '失败' : '成功' }}</span>
      </div>
      <div v-if="trace[0]?.message" class="muted" style="font-size: 11px">{{ trace[0].message }}</div>
    </el-collapse-item>
  </el-collapse>
</template>

<script setup>
defineProps({ trace: { type: Array, default: () => [] } })
</script>
