<template>
  <div class="page">
    <div class="ledger-strip">
      <div class="ls-item">
        <div class="k">READER TYPE / 读者类型</div>
        <div class="v">{{ readerTypeText }}</div>
      </div>
      <div class="ls-item">
        <div class="k">ON LOAN / 在借</div>
        <div class="v">{{ credit.activeBorrows ?? 0 }} <small>/ {{ credit.borrowLimit ?? '-' }} 册</small></div>
      </div>
      <div class="ls-item">
        <div class="k">NEXT VISIT / 待用预约</div>
        <div class="v">{{ upcoming.length }} <small>个</small></div>
      </div>
      <div class="ls-item">
        <div class="k">CREDIT / 信用分</div>
        <div class="v mono">{{ credit.creditScore ?? '-' }} <small>{{ credit.level || '' }}</small></div>
      </div>
      <div class="ls-item">
        <div class="k">UNPAID / 未缴欠款</div>
        <div class="v mono">{{ fmtMoney(credit.unpaidFine) }}</div>
      </div>
      <div class="ls-item">
        <div class="k">NOTICES / 未读消息</div>
        <div class="v">{{ unread }} <small>条</small></div>
      </div>
    </div>

    <div class="home-grid">
      <div>
        <div class="sec-head">
          <div><h3>在借图书</h3><span class="en">ON LOAN</span></div>
          <button class="link" @click="$router.push('/my-borrows')">全部借阅 →</button>
        </div>
        <EmptyState v-if="!borrows.length" text="当前没有在借图书" icon="Reading">
          <button class="btn btn-sm" @click="$router.push('/books')">去馆藏目录看看</button>
        </EmptyState>
        <div v-for="item in borrows.slice(0, 4)" :key="item.id" class="loan-row">
          <div class="loan-call">副本条码<b>{{ item.barcode || '-' }}</b></div>
          <div>
            <div class="loan-title">{{ item.bookTitle }}</div>
            <div class="loan-meta">{{ item.author }} · {{ item.status === 'OVERDUE' ? '已逾期' : '借阅中' }} · 借出于 {{ item.borrowDate }}</div>
          </div>
          <div class="loan-due">
            <b>应还 {{ item.dueDate }}</b>
            <span class="hint" :style="dueHint(item).urgent ? 'color: var(--red)' : ''">{{ dueHint(item).text }}</span>
          </div>
        </div>

        <div class="reference-strip">
          <div class="rs-label">小渡<small>XIAODU · CONSULT DESK</small></div>
          <div class="rs-text">不知道借期怎么算？想找一本书？或者直接说 <b>“帮我约明天下午2点到4点，图书馆三层”</b>，小渡会先出一张预约申请单，确认后才占座。</div>
          <button class="btn" @click="$router.push('/agent')">问小渡 →</button>
        </div>

        <div class="home-foot">
          <span>当日已开始的时段不可预约</span>
          <span>单次最多连续 4 段</span>
          <span>每天最多 2 次 / 6 个时段</span>
          <span>开始后 30 分钟内签到，爽约扣 10 分</span>
        </div>
      </div>

      <div>
        <div class="sec-head">
          <div><h3>即将到来的预约</h3><span class="en">NEXT VISIT</span></div>
          <button class="link" @click="$router.push('/my-reservations')">全部预约 →</button>
        </div>
        <div v-if="upcoming[0]" class="resv-ticket" style="margin-top: 14px">
          <div class="rt-top">
            <div class="rt-date">{{ md(upcoming[0].reserveDate) }}<small>{{ weekdayText(upcoming[0].reserveDate) }} · 第 {{ upcoming[0].startSlot }}–{{ upcoming[0].endSlot }} 段</small></div>
            <span class="stamp" :class="{ blue: upcoming[0].status === 'CHECKED_IN' }">{{ upcoming[0].status === 'CHECKED_IN' ? '使用中' : '待签到' }}</span>
          </div>
          <div class="rt-body">
            <div class="room">{{ upcoming[0].roomName }} <span class="tag ink">{{ upcoming[0].seatNo }} 座</span></div>
            <div class="rt-row" style="margin-top: 8px"><span>时段</span><b>{{ timeOf(upcoming[0].startTime) }} — {{ timeOf(upcoming[0].endTime) }}</b></div>
            <div class="rt-row"><span>预约号</span><b>{{ upcoming[0].reservationNo }}</b></div>
            <div class="rt-row"><span>签到窗口</span><b>{{ timeOf(upcoming[0].startTime) }} — {{ addMinutes(upcoming[0].startTime, 30) }}</b></div>
          </div>
          <div class="rt-code"><span>签到码</span><b>{{ upcoming[0].checkinCode }}</b></div>
          <div class="rt-link">
            <span class="muted small">开始前可自行取消</span>
            <button class="link" @click="$router.push('/my-reservations')">查看预约 →</button>
          </div>
        </div>
        <EmptyState v-else text="最近没有待使用的预约" icon="Calendar">
          <button class="btn btn-sm" @click="$router.push('/rooms')">去预约自习空间</button>
        </EmptyState>

        <div class="sec-head" style="margin-top: 28px">
          <div><h3>馆内公告</h3><span class="en">NOTICES</span></div>
          <button class="link" @click="$router.push('/messages')">消息中心 →</button>
        </div>
        <div class="notice-list">
          <div v-for="notice in notices.slice(0, 4)" :key="notice.id" class="notice-item">
            <div class="notice-date"><b>{{ noticeDay(notice.publishTime || notice.createTime) }}</b>{{ noticeMonth(notice.publishTime || notice.createTime) }} 月</div>
            <div>
              <h4>{{ notice.title }}</h4>
              <p>{{ notice.content }}</p>
            </div>
          </div>
          <EmptyState v-if="!notices.length" text="暂无公告" icon="Notification" />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useUserStore } from '../../stores/user'
import { useMessageStore } from '../../stores/message'
import { myCredit } from '../../api/credit'
import { myBorrows } from '../../api/borrow'
import { myReservations } from '../../api/reservation'
import { listNotices } from '../../api/notice'
import { addDays, fmtMoney, today as todayDate } from '../../utils/format'
import EmptyState from '../../components/EmptyState.vue'

const user = useUserStore()
const messageStore = useMessageStore()
const credit = ref({})
const borrows = ref([])
const reservations = ref([])
const notices = ref([])
const unread = computed(() => messageStore.unread)

const readerTypeText = computed(() => {
  const type = user.user?.readerType
  if (type === 'GRADUATE') return '研究生'
  if (type === 'STAFF') return '教职工'
  return '本科生'
})

const upcoming = computed(() =>
  reservations.value
    .filter((r) => ['PENDING', 'CHECKED_IN'].includes(r.status))
    .sort((a, b) => `${a.reserveDate}${String(a.startTime)}`.localeCompare(`${b.reserveDate}${String(b.startTime)}`))
)

function dateOnly(value) {
  const text = String(value || '').slice(0, 10)
  return text || todayDate()
}

function md(value) {
  const text = dateOnly(value)
  return `${text.slice(5, 7)}.${text.slice(8, 10)}`
}

function weekdayText(value) {
  const d = new Date(`${dateOnly(value)}T00:00:00`)
  const today = todayDate()
  if (dateOnly(value) === today) return '今天'
  if (dateOnly(value) === addDays(today, 1)) return '明天'
  return ['周日', '周一', '周二', '周三', '周四', '周五', '周六'][d.getDay()]
}

function timeOf(value) {
  return value ? String(value).slice(11, 16) : '--:--'
}

function addMinutes(value, minutes) {
  if (!value) return '--:--'
  const base = new Date(String(value).replace(' ', 'T'))
  if (Number.isNaN(base.getTime())) return '--:--'
  base.setMinutes(base.getMinutes() + minutes)
  return `${String(base.getHours()).padStart(2, '0')}:${String(base.getMinutes()).padStart(2, '0')}`
}

function noticeDay(value) {
  return String(value || '').slice(8, 10) || '--'
}

function noticeMonth(value) {
  return String(value || '').slice(5, 7) || '-'
}

function dueHint(row) {
  const due = new Date(`${dateOnly(row.dueDate)}T00:00:00`).getTime()
  const now = new Date(`${todayDate()}T00:00:00`).getTime()
  const days = Math.round((due - now) / 86400000)
  if (row.status === 'OVERDUE' || days < 0) {
    return { text: `已逾期 ${Math.abs(days)} 天` + (Number(row.fineAmount) > 0 ? ` · 占用费 ${fmtMoney(row.fineAmount)}` : ''), urgent: true }
  }
  if (days === 0) return { text: '今天到期', urgent: true }
  return { text: `剩余 ${days} 天` + (days <= 10 ? ' · 可办理续借' : ''), urgent: days <= 10 }
}

async function load() {
  const [c, b, r, n] = await Promise.allSettled([
    myCredit(),
    myBorrows({ status: 'BORROWED' }),
    myReservations(),
    listNotices()
  ])
  if (c.status === 'fulfilled') credit.value = c.value || {}
  if (b.status === 'fulfilled') borrows.value = b.value?.list || []
  if (r.status === 'fulfilled') reservations.value = r.value?.list || []
  if (n.status === 'fulfilled') notices.value = n.value || []
  messageStore.loadUnread()
}

onMounted(load)
</script>
