<template>
  <div class="login-stage">
    <div class="login-poster">
      <div class="lp-top"><span>静读图书馆 · JINGDU LIBRARY</span><span>READER ENTRANCE / 2026</span></div>
      <div>
        <div class="lp-title">图书馆<br>借阅与<em>自习空间</em><br>预约系统</div>
        <div class="lp-grid">
          <div><span>开架阅览区</span><b>07:00—22:00</b></div>
          <div><span>周五 · 周六</span><b>07:00—17:00</b></div>
          <div><span>本科生</span><b>10 册 / 30 天</b></div>
          <div><span>研究生 · 教职工</span><b>20 册 / 90 天</b></div>
        </div>
      </div>
      <div class="lp-foot"><span>请凭本人校园卡 / 读者证入馆</span><span>NO. 2026-0001</span></div>
    </div>

    <div class="login-side">
      <div class="lc-head"><b>读者登记</b><span>READER CHECK-IN</span></div>
      <el-form ref="formRef" :model="form" :rules="rules" class="login-form" @submit.prevent="submit">
        <div class="field">
          <label>证件号 / 学号 / 工号</label>
          <el-form-item prop="userNo">
            <el-input v-model="form.userNo" size="large" placeholder="请输入学号或工号" @keyup.enter="submit" />
          </el-form-item>
        </div>
        <div class="field">
          <label>读者密码</label>
          <el-form-item prop="password">
            <el-input v-model="form.password" size="large" type="password" show-password placeholder="请输入密码" @keyup.enter="submit" />
          </el-form-item>
        </div>
        <button type="button" class="btn btn-ink btn-lg" :disabled="loading" @click="submit">
          {{ loading ? '登记中…' : '进入图书馆 →' }}
        </button>
      </el-form>

      <div class="demo-block">
        <div class="db-title">演示读者证 · 点击自动填写</div>
        <div v-for="account in accounts" :key="account.userNo" class="demo-row" @click="fill(account)">
          <span><b class="mono">{{ account.userNo }}</b> · {{ account.label }} · {{ account.note }}</span>
          <span class="mono">{{ account.password }}</span>
        </div>
      </div>
      <div class="login-stamp"><span class="stamp">静读图书馆</span></div>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useUserStore } from '../stores/user'

const router = useRouter()
const route = useRoute()
const user = useUserStore()
const formRef = ref(null)
const loading = ref(false)
const form = reactive({ userNo: '2023001', password: '123456' })
const rules = {
  userNo: [{ required: true, message: '请输入账号', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }]
}
const accounts = [
  { userNo: '2023001', password: '123456', label: '张小明', note: '本科生 · 信用 100' },
  { userNo: '2023002', password: '123456', label: '李小雨', note: '本科生 · 信用 55' },
  { userNo: '2023003', password: '123456', label: '王浩然', note: '研究生 · 有逾期' },
  { userNo: '2023004', password: '123456', label: '赵思研', note: '研究生 · 信用 100' },
  { userNo: 'lib01', password: '123456', label: '陈馆员', note: '教职工 · 馆员' },
  { userNo: 'admin', password: '123456', label: '系统管理员', note: '管理员' }
]

function fill(account) {
  form.userNo = account.userNo
  form.password = account.password
}

async function submit() {
  if (loading.value) return
  loading.value = true
  try {
    const valid = await formRef.value.validate().catch(() => false)
    if (!valid) return
    const data = await user.login({ userNo: form.userNo, password: form.password })
    ElMessage.success(`欢迎回来，${data.user.realName}`)
    const redirect = route.query.redirect
    if (redirect && typeof redirect === 'string' && redirect.startsWith('/')) {
      router.push(redirect)
    } else {
      router.push(data.user.role === 'STUDENT' ? '/home' : '/admin/dashboard')
    }
  } catch (e) {
    // interceptor already showed the message
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-stage {
  min-height: 100vh;
  display: grid;
  grid-template-columns: 1.25fr .75fr;
  background: var(--blue);
}
.login-poster {
  color: #ECE7DA;
  padding: 54px 58px 44px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  position: relative;
  overflow: hidden;
  background-image:
    linear-gradient(rgba(255, 255, 255, .055) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, .055) 1px, transparent 1px);
  background-size: 100% 60px, 60px 100%;
}
.lp-top { font: 11px/1.6 var(--mono); letter-spacing: .2em; display: flex; justify-content: space-between; color: #D8C9B3; }
.lp-title {
  font-family: var(--serif);
  font-size: 64px;
  font-weight: 700;
  line-height: 1.18;
  letter-spacing: .04em;
  margin: 40px 0;
  color: #F5F1E6;
}
.lp-title em { font-style: normal; color: #E7B54A; }
.lp-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  border-top: 1px solid rgba(236, 231, 218, .35);
  border-left: 1px solid rgba(236, 231, 218, .35);
  max-width: 620px;
}
.lp-grid div { border-right: 1px solid rgba(236, 231, 218, .35); border-bottom: 1px solid rgba(236, 231, 218, .35); padding: 12px 14px; }
.lp-grid span { display: block; font: 10px/1.4 var(--mono); letter-spacing: .14em; color: #D8C9B3; margin-bottom: 5px; }
.lp-grid b { font-family: var(--mono); font-size: 17px; font-weight: 500; letter-spacing: .03em; color: #F5F1E6; }
.lp-foot { font: 11px/1.6 var(--mono); letter-spacing: .16em; color: #D8C9B3; display: flex; justify-content: space-between; }

.login-side {
  background: var(--paper-3);
  padding: 54px 48px 44px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  position: relative;
}
.lc-head { display: flex; justify-content: space-between; align-items: baseline; border-bottom: 1px solid var(--ink); padding-bottom: 10px; margin-bottom: 26px; }
.lc-head b { font-family: var(--serif); font-size: 24px; letter-spacing: .08em; }
.lc-head span { font: 10px/1 var(--mono); letter-spacing: .18em; color: var(--muted); }
.field { margin-bottom: 14px; }
.field label { display: block; font: 11px/1 var(--mono); letter-spacing: .1em; color: var(--muted); margin-bottom: 4px; }
.login-form :deep(.el-form-item) { margin-bottom: 4px; }
.login-form :deep(.el-input__wrapper) {
  box-shadow: none !important;
  border-bottom: 1px solid var(--ink);
  background: transparent !important;
  padding: 4px 0;
  border-radius: 0;
}
.login-form :deep(.el-input__wrapper.is-focus) { border-bottom: 2px solid var(--blue); }
.login-form :deep(.el-input__inner) { font-family: var(--mono); font-size: 17px; letter-spacing: .04em; height: 38px; }
.login-form .btn-lg { margin-top: 10px; }

.demo-block { margin-top: 26px; border-top: 1px solid var(--line); padding-top: 14px; }
.demo-block .db-title { font: 10px/1 var(--mono); letter-spacing: .14em; color: var(--muted); margin-bottom: 8px; }
.demo-row { display: flex; justify-content: space-between; gap: 10px; font-size: 12px; padding: 4px 0; color: var(--ink-2); cursor: pointer; }
.demo-row:hover { color: var(--blue); }
.demo-row .mono { font-size: 11px; color: var(--muted); }
.demo-row b { font-weight: 600; color: var(--ink); }
.login-stamp { position: absolute; right: 44px; bottom: 38px; }
.login-stamp .stamp { font-size: 15px; padding: 6px 10px; transform: rotate(-6deg); opacity: .85; }

@media (max-width: 1000px) {
  .login-stage { grid-template-columns: 1fr; }
  .login-poster { padding: 36px 28px; }
  .lp-title { font-size: 42px; margin: 24px 0; }
  .login-side { padding: 34px 28px 48px; }
  .login-stamp { right: 24px; bottom: 14px; }
}
</style>
