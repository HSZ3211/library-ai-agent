<template>
  <div class="app-frame">
    <header class="mast">
      <div class="mast-top">
        <span>静读图书馆 · 借阅与自习空间预约系统</span>
        <span>{{ todayText }} · 开架阅览 07:00—22:00</span>
      </div>
      <div class="mast-main">
        <div class="brand">
          <div class="seal">静</div>
          <div>
            <div class="brand-name">静读图书馆</div>
            <div class="brand-en">JINGDU LIBRARY · CATALOGUE &amp; READING ROOM</div>
          </div>
        </div>
        <div class="mast-reader">
          <span>读者证 <b class="no">№ {{ user.user?.userNo || '-' }}</b></span>
          <span>{{ user.user?.realName || '读者' }} · <b>{{ readerTypeText }}</b></span>
          <span class="sep"></span>
          <span>信用分 <b>{{ user.user?.creditScore ?? '-' }}</b></span>
          <span>消息 <b :style="{ color: messageStore.unread ? 'var(--red)' : 'inherit' }">{{ messageStore.unread || 0 }}</b></span>
          <el-dropdown trigger="click" @command="onCommand">
            <span class="user-chip">
              <span>账户</span>
              <el-icon><ArrowDown /></el-icon>
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="credit">信用账簿</el-dropdown-item>
                <el-dropdown-item command="password">修改密码</el-dropdown-item>
                <el-dropdown-item divided command="logout">退出登录</el-dropdown-item>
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
          :class="{ on: isActive(item.path) }"
        >
          <i>{{ String(idx + 1).padStart(2, '0') }}</i>
          <span>{{ item.label }}</span>
          <span v-if="item.path === '/messages' && messageStore.unread" class="tab-badge">{{ messageStore.unread > 99 ? '99+' : messageStore.unread }}</span>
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

    <button v-if="route.path !== '/agent'" class="agent-fab" title="打开小渡" @click="agent.drawerOpen = true">
      <el-icon><MagicStick /></el-icon>
    </button>
    <AgentDrawer />

    <el-dialog v-model="passwordVisible" title="修改密码" width="420px">
      <el-form :model="passwordForm" label-width="90px">
        <el-form-item label="原密码">
          <el-input v-model="passwordForm.oldPassword" type="password" show-password />
        </el-form-item>
        <el-form-item label="新密码">
          <el-input v-model="passwordForm.newPassword" type="password" show-password />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="passwordVisible = false">取消</el-button>
        <el-button type="primary" @click="savePassword">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useUserStore } from '../stores/user'
import { useMessageStore } from '../stores/message'
import { useAgentStore } from '../stores/agent'
import { changePassword } from '../api/auth'
import AgentDrawer from '../components/agent/AgentDrawer.vue'

const route = useRoute()
const router = useRouter()
const user = useUserStore()
const messageStore = useMessageStore()
const agent = useAgentStore()

const menus = [
  { path: '/home', label: '工作台' },
  { path: '/books', label: '馆藏目录' },
  { path: '/my-borrows', label: '我的借阅' },
  { path: '/rooms', label: '自习空间' },
  { path: '/my-reservations', label: '我的预约' },
  { path: '/credit', label: '信用账簿' },
  { path: '/messages', label: '消息' },
  { path: '/agent', label: '小渡' }
]

const readerTypeText = computed(() => {
  const type = user.user?.readerType
  if (type === 'GRADUATE') return '研究生'
  if (type === 'STAFF') return '教职工'
  if (type === 'UNDERGRAD') return '本科生'
  return user.user?.role === 'STUDENT' ? '本科生' : '教职工'
})

const todayText = computed(() => {
  const d = new Date()
  const week = ['日', '一', '二', '三', '四', '五', '六'][d.getDay()]
  return `${d.getFullYear()} 年 ${d.getMonth() + 1} 月 ${d.getDate()} 日 星期${week}`
})

function isActive(path) {
  if (path === '/books' && route.path.startsWith('/books/')) return true
  if (path === '/rooms' && route.path.startsWith('/rooms/')) return true
  return route.path === path
}

const passwordVisible = ref(false)
const passwordForm = reactive({ oldPassword: '', newPassword: '' })

async function savePassword() {
  if (!passwordForm.oldPassword || !passwordForm.newPassword) return ElMessage.warning('请填写完整')
  await changePassword({ ...passwordForm })
  ElMessage.success('密码已修改')
  passwordVisible.value = false
  passwordForm.oldPassword = ''
  passwordForm.newPassword = ''
}

async function onCommand(command) {
  if (command === 'credit') router.push('/credit')
  if (command === 'password') passwordVisible.value = true
  if (command === 'logout') {
    await user.logout()
    router.push('/login')
  }
}

onMounted(() => {
  messageStore.loadUnread()
  if (user.token) user.refresh().catch(() => {})
})
</script>

<style scoped>
.app-frame { min-height: 100vh; display: flex; flex-direction: column; }
</style>
