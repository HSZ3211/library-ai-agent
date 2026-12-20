<template>
  <el-drawer v-model="visible" :with-header="false" size="560px" class="agent-drawer" destroy-on-close>
    <div style="height: 100%; display: flex; flex-direction: column; background: var(--paper)">
      <div class="drawer-header">
        <div class="dh-title">
          <span class="sq" style="width: 22px; height: 22px; font-size: 12px">问</span>
          <div>
            <div>小渡</div>
            <div class="dh-sub">静读图书馆智能馆员 · 馆规问答 · 预约申请单 · 信用查询</div>
          </div>
        </div>
        <button class="btn btn-sm" @click="visible = false">关闭</button>
      </div>
      <div style="flex: 1; min-height: 0">
        <AgentChatPanel compact />
      </div>
    </div>
  </el-drawer>
</template>

<script setup>
import { computed } from 'vue'
import { useAgentStore } from '../../stores/agent'
import AgentChatPanel from './AgentChatPanel.vue'

const agent = useAgentStore()
const visible = computed({
  get: () => agent.drawerOpen,
  set: (value) => { agent.drawerOpen = value }
})
</script>

<style>
.agent-drawer .el-drawer__body { padding: 0; overflow: hidden; }
</style>
