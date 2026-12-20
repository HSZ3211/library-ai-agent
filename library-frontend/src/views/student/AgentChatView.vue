<template>
  <div class="page">
    <div class="pagehead">
      <div>
        <div class="kicker">08 / XIAODU · CONSULT DESK</div>
        <h1>小渡</h1>
        <div class="sub">静读图书馆的智能馆员 · 馆内规则问答 · 馆藏与借阅查询 · 座位预约申请单（确认后才正式占座）</div>
      </div>
      <div class="ph-right">
        <span class="tag">馆规知识库检索</span>
        <span class="tag">工具调用可追溯</span>
      </div>
    </div>

    <AgentChatPanel />

    <div class="home-foot">
      <span>小渡只生成“待确认申请单”，最终预约仍需你确认</span>
      <span>业务校验统一由后端完成，避免越权占座</span>
      <span>小渡不直接取消预约或办理借还</span>
    </div>
  </div>
</template>

<script setup>
import AgentChatPanel from '../../components/agent/AgentChatPanel.vue'
</script>
