import request from './request'

export const listNotices = () => request.get('/notices')
export const getNotice = (id) => request.get(`/notices/${id}`)
