import axios from 'axios'
import { ElMessage } from 'element-plus'

export const TOKEN_KEY = 'library_token'
export const USER_KEY = 'library_user'

const service = axios.create({ baseURL: '/api', timeout: 15000 })

service.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

function normalizeError(error) {
  const payload = error.response?.data || {}
  return {
    code: payload.code || error.response?.status || 50000,
    message: payload.message || error.message || '请求失败',
    data: payload.data || null,
    status: error.response?.status
  }
}

service.interceptors.response.use(
  (response) => {
    const body = response.data
    if (body && typeof body.code !== 'undefined') {
      if (body.code === 0) return body.data
      ElMessage.error(body.message || '操作失败')
      return Promise.reject({ code: body.code, message: body.message, data: body.data })
    }
    return body
  },
  (error) => {
    const normalized = normalizeError(error)
    if (normalized.status === 401) {
      localStorage.removeItem(TOKEN_KEY)
      localStorage.removeItem(USER_KEY)
      if (!location.pathname.startsWith('/login')) {
        location.href = '/login'
      }
    } else if (normalized.status !== 409) {
      ElMessage.error(normalized.message)
    }
    return Promise.reject(normalized)
  }
)

export default service
