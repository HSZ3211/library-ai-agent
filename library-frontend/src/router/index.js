import { createRouter, createWebHistory } from 'vue-router'
import { TOKEN_KEY, USER_KEY } from '../api/request'

const routes = [
  { path: '/login', name: 'login', component: () => import('../views/LoginView.vue') },
  {
    path: '/',
    component: () => import('../layouts/StudentLayout.vue'),
    meta: { roles: ['STUDENT'] },
    children: [
      { path: '', redirect: '/home' },
      { path: 'home', name: 'home', component: () => import('../views/student/HomeView.vue'), meta: { title: '工作台' } },
      { path: 'books', name: 'books', component: () => import('../views/student/BookSearchView.vue'), meta: { title: '图书检索' } },
      { path: 'books/:id', name: 'book-detail', component: () => import('../views/student/BookDetailView.vue'), meta: { title: '图书详情' } },
      { path: 'my-borrows', name: 'my-borrows', component: () => import('../views/student/MyBorrowView.vue'), meta: { title: '我的借阅' } },
      { path: 'rooms', name: 'rooms', component: () => import('../views/student/RoomListView.vue'), meta: { title: '自习室' } },
      { path: 'rooms/:id/seats', name: 'seat-select', component: () => import('../views/student/SeatSelectView.vue'), meta: { title: '选座预约' } },
      { path: 'my-reservations', name: 'my-reservations', component: () => import('../views/student/MyReservationView.vue'), meta: { title: '我的预约' } },
      { path: 'credit', name: 'credit', component: () => import('../views/student/CreditView.vue'), meta: { title: '信用中心' } },
      { path: 'messages', name: 'messages', component: () => import('../views/student/MessageView.vue'), meta: { title: '消息中心' } },
      { path: 'agent', name: 'agent', component: () => import('../views/student/AgentChatView.vue'), meta: { title: '小渡' } }
    ]
  },
  {
    path: '/admin',
    component: () => import('../layouts/AdminLayout.vue'),
    meta: { roles: ['LIBRARIAN', 'ADMIN'] },
    children: [
      { path: '', redirect: '/admin/dashboard' },
      { path: 'dashboard', name: 'admin-dashboard', component: () => import('../views/admin/DashboardView.vue'), meta: { title: '数据看板' } },
      { path: 'books', name: 'admin-books', component: () => import('../views/admin/BookManageView.vue'), meta: { title: '图书管理' } },
      { path: 'borrows', name: 'admin-borrows', component: () => import('../views/admin/BorrowManageView.vue'), meta: { title: '借阅管理' } },
      { path: 'rooms', name: 'admin-rooms', component: () => import('../views/admin/RoomManageView.vue'), meta: { title: '自习室管理', roles: ['ADMIN'] } },
      { path: 'reservations', name: 'admin-reservations', component: () => import('../views/admin/ReservationManageView.vue'), meta: { title: '预约监控' } },
      { path: 'users', name: 'admin-users', component: () => import('../views/admin/UserManageView.vue'), meta: { title: '用户管理', roles: ['ADMIN'] } },
      { path: 'violations', name: 'admin-violations', component: () => import('../views/admin/ViolationView.vue'), meta: { title: '违约处理' } },
      { path: 'knowledge', name: 'admin-knowledge', component: () => import('../views/admin/KnowledgeManageView.vue'), meta: { title: '知识库与指标', roles: ['ADMIN'] } }
    ]
  },
  { path: '/:pathMatch(.*)*', redirect: '/' }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach((to) => {
  const token = localStorage.getItem(TOKEN_KEY)
  const user = JSON.parse(localStorage.getItem(USER_KEY) || 'null')
  if (to.path === '/login') {
    if (token && user) return user.role === 'STUDENT' ? '/home' : '/admin/dashboard'
    return true
  }
  if (!token || !user) return `/login?redirect=${encodeURIComponent(to.fullPath)}`
  const required = to.meta.roles
  if (required && !required.includes(user.role)) {
    return user.role === 'STUDENT' ? '/home' : '/admin/dashboard'
  }
  return true
})

export default router
