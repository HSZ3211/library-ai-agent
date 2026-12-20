// 主链路冒烟：登录 → AI 生成预约提案 → 卡片确认 → 我的预约（签到入口可见）→ 取消预约。
//
// 运行前提：
//   1. Java 8080、FastAPI 8000、前端 5173 均已启动（演示数据为默认 H2）
//   2. npm i -D @playwright/test && npx playwright install chromium
//   3. npm run test:e2e
//
// 说明：真正的“签到成功”要求当前时间处于预约开始后 30 分钟内，无法在任意时刻稳定复现；
// 这里断言签到码和签到按钮可见、签到弹窗可打开，签到接口本身的成功/失败分支由后端集成测试覆盖。
import { test, expect } from '@playwright/test'

test('login → AI proposal → confirm → my reservations → cancel', async ({ page }) => {
  // 1. 登录
  await page.goto('/login')
  await page.getByPlaceholder('请输入学号或工号').fill('2023001')
  await page.getByPlaceholder('请输入密码').fill('123456')
  await page.getByRole('button', { name: /入\s*馆\s*登\s*记/ }).click()
  await expect(page).toHaveURL(/\/home/)

  // 2. AI 助手：说明预约意图，生成待确认提案（不预先占座）
  await page.goto('/agent')
  const input = page.locator('.chat-input-area textarea')
  await input.fill('帮我约明天下午2点到4点，图书馆三层')
  await page.getByRole('button', { name: '发送' }).click()

  const card = page.locator('.proposal-card').last()
  await expect(card).toBeVisible()
  await expect(card).toContainText('待确认')

  // 3. 确认提案：点击卡片按钮后才真正写入预约
  await card.getByRole('button', { name: '确认预约' }).click()
  await expect(card).toHaveClass(/confirmed/, { timeout: 20_000 })
  await expect(card).toContainText('签到码')

  // 4. 我的预约：能看到刚生成的预约、签到码与签到入口
  await card.getByRole('button', { name: '查看我的预约' }).click()
  await expect(page).toHaveURL(/\/my-reservations/)
  const reservation = page.locator('.resv-card.pending').first()
  await expect(reservation).toBeVisible()
  await expect(reservation).toContainText('签到码')
  await reservation.getByRole('button', { name: '签到' }).click()
  await expect(page.getByRole('dialog')).toContainText('签到')
  await page.getByRole('dialog').getByRole('button', { name: '取消' }).click()

  // 5. 清理：取消预约，保证脚本可重复运行
  await reservation.getByRole('button', { name: '取消预约' }).click()
  await page.getByRole('button', { name: /确定|确认/ }).last().click()
  await expect(page.locator('.resv-card.pending')).toHaveCount(0, { timeout: 15_000 })
})
