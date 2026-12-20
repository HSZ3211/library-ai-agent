export const FALLBACK_SLOTS = Array.from({ length: 14 }, (_, i) => {
  const start = 8 + i
  return {
    slotIndex: i + 1,
    startTime: `${String(start).padStart(2, '0')}:00`,
    endTime: `${String(start + 1).padStart(2, '0')}:00`
  }
})

export const QUICK_QUESTIONS = [
  '借书能借多久？',
  '我的信用分为何被扣？',
  '帮我约明天下午2点到4点，图书馆三层',
  '我明天有预约吗？',
  '有没有数据结构相关的书？'
]

export const BOOK_CATEGORIES = ['计算机', '文学', '历史', '经济管理', '自然科学', '艺术', '哲学', '外语']
