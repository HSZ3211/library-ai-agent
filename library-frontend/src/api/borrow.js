import request from './request'

export const borrowBook = (data) => request.post('/borrows', data)
export const myBorrows = (params) => request.get('/borrows/my', { params })
export const renewBorrow = (id) => request.put(`/borrows/${id}/renew`)
export const returnBorrow = (id) => request.put(`/borrows/${id}/return`)
