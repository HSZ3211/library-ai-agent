import request from './request'

// books & copies
export const adminBooks = (params) => request.get('/admin/books', { params })
export const createBook = (data) => request.post('/admin/books', data)
export const updateBook = (id, data) => request.put(`/admin/books/${id}`, data)
export const toggleBook = (id, status) => request.put(`/admin/books/${id}/status`, { status })
export const listCopies = (id) => request.get(`/admin/books/${id}/copies`)
export const addCopy = (id, data) => request.post(`/admin/books/${id}/copies`, data)
export const toggleCopy = (id, status) => request.put(`/admin/copies/${id}/status`, { status })

// borrows
export const adminBorrows = (params) => request.get('/admin/borrows', { params })
export const proxyBorrow = (data) => request.post('/admin/borrows/proxy', data)
export const adminReturn = (id) => request.put(`/admin/borrows/${id}/return`)
export const adminRenew = (id) => request.put(`/admin/borrows/${id}/renew`)
export const handleFine = (id, action) => request.put(`/admin/borrows/${id}/fine`, { action })

// rooms & seats
export const adminRooms = () => request.get('/admin/rooms')
export const createRoom = (data) => request.post('/admin/rooms', data)
export const updateRoom = (id, data) => request.put(`/admin/rooms/${id}`, data)
export const toggleRoom = (id, status) => request.put(`/admin/rooms/${id}/status`, { status })
export const generateSeats = (id) => request.post(`/admin/rooms/${id}/seats/generate`)
export const toggleSeat = (id, status) => request.put(`/admin/seats/${id}/status`, { status })

// reservations
export const adminReservations = (params) => request.get('/admin/reservations', { params })
export const adminCancelReservation = (id) => request.put(`/admin/reservations/${id}/cancel`)

// users
export const adminUsers = (params) => request.get('/admin/users', { params })
export const toggleUser = (id, status) => request.put(`/admin/users/${id}/status`, { status })
export const resetPassword = (id) => request.put(`/admin/users/${id}/password/reset`)
export const adjustCredit = (id, data) => request.put(`/admin/users/${id}/credit`, data)

// violations
export const adminViolations = (params) => request.get('/admin/violations', { params })
export const handleViolation = (id, data) => request.put(`/admin/violations/${id}/handle`, data)

// stats
export const statsOverview = () => request.get('/admin/stats/overview')
export const borrowTrend = (days = 7) => request.get('/admin/stats/borrow-trend', { params: { days } })
export const occupancy = (days = 7) => request.get('/admin/stats/occupancy', { params: { days } })
export const heatmap = (days = 7) => request.get('/admin/stats/heatmap', { params: { days } })
export const runTask = (name) => request.post(`/admin/tasks/${name}/run`)

// agent
export const agentMetrics = () => request.get('/admin/agent/metrics')
export const agentActionLogs = (params) => request.get('/admin/agent/action-logs', { params })
export const knowledgeDocs = () => request.get('/admin/agent/knowledge/docs')
export const rebuildKnowledge = () => request.post('/admin/agent/knowledge/rebuild')
