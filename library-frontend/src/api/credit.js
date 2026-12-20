import request from './request'

export const myCredit = () => request.get('/credit/my')
export const myCreditLogs = () => request.get('/credit/logs/my')
