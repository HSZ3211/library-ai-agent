<template>
  <div class="page">
    <div class="pagehead">
      <div>
        <div class="kicker">04 / READING ROOM</div>
        <h1>自习空间</h1>
        <div class="sub">可预约今天起 7 天，单次最多连续 4 个时段（08:00–22:00）· 当前空位按当前时段统计</div>
      </div>
      <div class="ph-right">
        <span class="tag">每日最多 2 次 / 6 段</span>
        <span class="tag red">爽约扣 10 分</span>
      </div>
    </div>

    <div v-loading="loading">
      <table v-if="rooms.length" class="ledger">
        <thead>
          <tr><th>房间 / 位置</th><th>开放时间</th><th>座位布局</th><th>当前空位</th><th>状态</th><th style="width: 140px">操作</th></tr>
        </thead>
        <tbody>
          <tr v-for="room in rooms" :key="room.id">
            <td class="book-cell">
              <b>{{ room.name }}</b>
              <span>{{ room.shortName }} · {{ room.building }} {{ room.floor }} 层</span>
            </td>
            <td class="mono">{{ fmtTime(room.openStart) }}–{{ fmtTime(room.openEnd) }}</td>
            <td class="mono">{{ room.rowCount }} × {{ room.colCount }}（{{ room.totalSeats ?? room.rowCount * room.colCount }} 座）</td>
            <td>
              <span class="mono" style="font-size: 15px">{{ room.availableSeats ?? 0 }}</span>
              <span class="muted"> / {{ room.totalSeats ?? room.rowCount * room.colCount }}</span>
            </td>
            <td>
              <span class="tag" :class="room.status === 1 ? 'blue' : ''">{{ room.status === 1 ? '开放中' : '暂停开放' }}</span>
            </td>
            <td>
              <button class="btn btn-sm btn-ink" :disabled="room.status !== 1" @click="$router.push(`/rooms/${room.id}/seats`)">选座预约 →</button>
            </td>
          </tr>
        </tbody>
      </table>
      <EmptyState v-else-if="!loading" text="暂无可预约的自习室" icon="School" />
    </div>

    <div class="rule-notes">
      <div><span>签到</span><div>预约开始后 30 分钟内凭 6 位签到码签到，未签到判定爽约并扣 10 分信用。</div></div>
      <div><span>取消</span><div>预约开始前可自行取消；开始后需联系馆员处理，取消后释放座位。</div></div>
      <div><span>时段</span><div>单次最多连续 4 段；每人每天最多 2 次预约、累计 6 个时段。</div></div>
      <div><span>限制</span><div>当天已开始的时段不可预约；信用分低于 60 分暂停预约。</div></div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { listRooms } from '../../api/room'
import { fmtTime } from '../../utils/format'
import EmptyState from '../../components/EmptyState.vue'

const rooms = ref([])
const loading = ref(false)

onMounted(async () => {
  loading.value = true
  try {
    rooms.value = await listRooms()
  } finally {
    loading.value = false
  }
})
</script>
