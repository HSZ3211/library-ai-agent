import request from './request'

export const listRooms = () => request.get('/rooms')
export const getRoom = (id) => request.get(`/rooms/${id}`)
export const getSeatMap = (id, params) => request.get(`/rooms/${id}/seat-map`, { params })
export const getTimeSlots = () => request.get('/time-slots')
