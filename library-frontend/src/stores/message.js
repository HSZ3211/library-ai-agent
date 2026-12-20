import { defineStore } from 'pinia'
import * as messageApi from '../api/message'

export const useMessageStore = defineStore('message', {
  state: () => ({ unread: 0 }),
  actions: {
    async loadUnread() {
      try {
        const data = await messageApi.unreadCount()
        this.unread = data?.count || 0
      } catch (e) {
        this.unread = 0
      }
    }
  }
})
