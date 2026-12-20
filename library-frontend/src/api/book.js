import request from './request'

export const searchBooks = (params) => request.get('/books', { params })
export const getCategories = () => request.get('/books/categories')
export const getBookDetail = (id) => request.get(`/books/${id}`)
