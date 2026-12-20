import request, { TOKEN_KEY, USER_KEY } from './request'

export const chat = (data) => request.post('/agent/chat', data, { timeout: 60000 })
export const listConversations = () => request.get('/agent/conversations')
export const getConversation = (id) => request.get(`/agent/conversations/${id}`)
export const deleteConversation = (id) => request.delete(`/agent/conversations/${id}`)
export const confirmProposal = (id) => request.post(`/agent/proposals/${id}/confirm`, {}, { timeout: 15000 })
export const useAlternative = (id) => request.post(`/agent/proposals/${id}/alternatives`, {}, { timeout: 15000 })
export const cancelProposal = (id) => request.post(`/agent/proposals/${id}/cancel`)

/**
 * 流式对话（SSE）。返回最终 done 事件的完整数据（与 /agent/chat 的 data 相同）。
 * onDelta(text) 会在每个文本片段到达时回调。
 */
export async function chatStream(data, { onDelta, signal } = {}) {
  const token = localStorage.getItem(TOKEN_KEY)
  const headers = { 'Content-Type': 'application/json', Accept: 'text/event-stream' }
  if (token) headers.Authorization = `Bearer ${token}`

  const response = await fetch('/api/agent/chat/stream', {
    method: 'POST',
    headers,
    body: JSON.stringify(data),
    signal
  })

  if (response.status === 401) {
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
    if (!location.pathname.startsWith('/login')) location.href = '/login'
    throw new Error('登录已过期，请重新登录')
  }
  if (!response.ok) {
    let message = '请求失败'
    let code = response.status
    try {
      const body = await response.json()
      message = body.message || message
      code = body.code || code
    } catch (e) { /* ignore */ }
    const error = new Error(message)
    error.code = code
    throw error
  }
  if (!response.body) throw new Error('当前浏览器不支持流式响应')

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  let donePayload = null
  let errorMessage = ''

  const processBlock = (block) => {
    let event = 'message'
    const dataLines = []
    block.split('\n').forEach((line) => {
      if (line.startsWith('event:')) event = line.slice(6).trim()
      else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim())
    })
    if (!dataLines.length) return
    let payload
    try {
      payload = JSON.parse(dataLines.join('\n'))
    } catch (e) {
      return
    }
    if (event === 'delta') {
      if (typeof payload.text === 'string' && payload.text) onDelta?.(payload.text)
    } else if (event === 'done') {
      donePayload = payload
    } else if (event === 'error') {
      errorMessage = payload.message || '小渡暂时不可用'
    }
  }

  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    buffer = buffer.replace(/\r\n/g, '\n')
    let idx
    while ((idx = buffer.indexOf('\n\n')) >= 0) {
      const block = buffer.slice(0, idx)
      buffer = buffer.slice(idx + 2)
      if (block.trim()) processBlock(block)
    }
  }
  buffer += decoder.decode()
  buffer = buffer.replace(/\r\n/g, '\n')
  if (buffer.trim()) processBlock(buffer)

  if (errorMessage) throw new Error(errorMessage)
  if (!donePayload) throw new Error('回复未完成，请重试')
  return donePayload
}
