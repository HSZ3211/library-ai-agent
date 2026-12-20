export const RESERVATION_STATUS = {
  PENDING: { text: '待签到', type: 'warning' },
  CHECKED_IN: { text: '使用中', type: 'success' },
  COMPLETED: { text: '已完成', type: 'info' },
  CANCELLED: { text: '已取消', type: 'info' },
  NO_SHOW: { text: '爽约', type: 'danger' }
}

export const BORROW_STATUS = {
  BORROWED: { text: '借阅中', type: 'primary' },
  OVERDUE: { text: '已逾期', type: 'danger' },
  RETURNED: { text: '已归还', type: 'success' },
  LOST: { text: '已丢失', type: 'warning' }
}

export const PROPOSAL_STATUS = {
  PENDING: { text: '待确认', type: 'warning' },
  CONFIRMED: { text: '已确认', type: 'success' },
  CONFLICT: { text: '座位冲突', type: 'danger' },
  EXPIRED: { text: '已过期', type: 'info' },
  CANCELLED: { text: '已取消', type: 'info' }
}

export const FINE_STATUS = {
  NONE: { text: '无罚金', type: 'info' },
  UNPAID: { text: '未缴', type: 'danger' },
  PAID: { text: '已缴清', type: 'success' },
  WAIVED: { text: '已免除', type: 'info' }
}

export const MESSAGE_TYPES = {
  BORROW: { text: '借阅', type: 'primary' },
  SEAT: { text: '座位', type: 'success' },
  CREDIT: { text: '信用', type: 'warning' },
  SYSTEM: { text: '系统', type: 'info' }
}

export const VIOLATION_STATUS = {
  PENDING: { text: '待处理', type: 'warning' },
  APPEALING: { text: '申诉中', type: 'primary' },
  RESOLVED: { text: '已处理', type: 'success' }
}

export const VIOLATION_TYPES = {
  OVERDUE: '逾期',
  NO_SHOW: '爽约'
}

export function fmtDate(value) {
  if (!value) return '-'
  return String(value).slice(0, 10)
}

export function fmtDateTime(value) {
  if (!value) return '-'
  return String(value).replace('T', ' ').slice(0, 19)
}

export function fmtTime(value) {
  if (!value) return '-'
  return String(value).slice(0, 5)
}

export function fmtMoney(value) {
  const number = Number(value || 0)
  return `¥${number.toFixed(2)}`
}

export function today() {
  const now = new Date()
  const offset = now.getTimezoneOffset()
  return new Date(now.getTime() - offset * 60000).toISOString().slice(0, 10)
}

export function addDays(dateString, days) {
  const d = new Date(`${dateString}T00:00:00`)
  d.setDate(d.getDate() + days)
  const offset = d.getTimezoneOffset()
  return new Date(d.getTime() - offset * 60000).toISOString().slice(0, 10)
}

export function slotTime(slots, index, end = false) {
  const slot = (slots || []).find((s) => Number(s.slotIndex) === Number(index))
  if (!slot) return ''
  return end ? fmtTime(slot.endTime) : fmtTime(slot.startTime)
}

export function roleText(role) {
  return { STUDENT: '学生', LIBRARIAN: '馆员', ADMIN: '管理员' }[role] || role
}

export function parseJson(value, fallback) {
  if (!value) return fallback
  try {
    return JSON.parse(value)
  } catch (e) {
    return fallback
  }
}
