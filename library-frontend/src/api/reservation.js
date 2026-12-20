import request from './request'

export const createReservation = (data) => request.post('/reservations', data)
export const myReservations = (params) => request.get('/reservations/my', { params })
export const cancelReservation = (id) => request.put(`/reservations/${id}/cancel`)
export const checkin = (id, data) => request.post(`/reservations/${id}/checkin`, data)
