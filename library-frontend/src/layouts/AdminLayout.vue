<template>
  <div class="app-frame">
    <header class="mast">
      <div class="mast-top">
        <span>静读图书馆 · 馆务工作台</span>
        <span>{{ todayText }} · 馆务台账</span>
      </div>
      <div class="mast-main">
        <div class="brand">
          <div class="seal">馆</div>
          <div>
            <div class="brand-name">静读图书馆 · 馆务台账</div>
            <div class="brand-en">JINGDU LIBRARY · OPERATIONS LEDGER</div>
          </div>
        </div>
        <div class="mast-reader">
          <span>当前角色 <b>{{ roleText(user.role) }}</b></span>
          <span>{{ user.user?.realName || '馆员' }} <b class="no">{{ user.user?.userNo || '' }}</b></span>
          <span class="sep"></span>
          <el-dropdown trigger="click" @command="onCommand">
            <span class="user-chip">
              <span>账户</span>
              <el-icon><ArrowDown /></el-icon>
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="logout">退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </div>
      <nav class="mast-tabs">
        <router-link
          v-for="(item, idx) in menus"
          :key="item.path"
          :to="item.path"
          :class="{ on: route.path === item.path }"
        >
          <i>{{ String(idx + 1).padStart(2, '0') }}</i>
          <span>{{ item.label }}</span>
        </router-link>
      </nav>
    </header>

    <main class="content">
      <router-view v-slot="{ Component }">
        <transition name="fade" mode="out-in">
          <component :is="Component" />
        </transition>
      </router-view>
    </main>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '../stores/user'
import { roleText } from '../utils/format'

const route = useRoute()
const router = useRouter()
const user = useUserStore()

const todayText = computed(() => {
  const d = new Date()
  const week = ['日', '一', '二', '三', '四', '五', '六'][d.getDay()]
  return `${d.getFullYear()} 年 ${d.getMonth() + 1} 月 ${d.getDate()} 日 星期${week}`
})

const allMenus = [
  { path: '/admin/dashboard', label: '馆务总览' },
  { path: '/admin/books', label: '馆藏管理' },
  { path: '/admin/borrows', label: '流通登记' },
  { path: '/admin/rooms', label: '自习空间', roles: ['ADMIN'] },
  { path: '/admin/reservations', label: '预约监控' },
  { path: '/admin/users', label: '读者管理', roles: ['ADMIN'] },
  { path: '/admin/violations', label: '违约处理' },
  { path: '/admin/knowledge', label: '知识库与指标', roles: ['ADMIN'] }
]

const menus = computed(() => allMenus.filter((item) => !item.roles || item.roles.includes(user.role)))

async function onCommand(command) {
  if (command === 'logout') {
    await user.logout()
    router.push('/login')
  }
}
</script>

<style scoped>
.app-frame { min-height: 100vh; display: flex; flex-direction: column; }
</style>
