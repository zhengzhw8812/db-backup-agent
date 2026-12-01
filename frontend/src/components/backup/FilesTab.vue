<script setup lang="ts">
// 备份文件 Tab:立即备份、进行中任务、备份文件表
import { computed, h, inject, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  NButton,
  NCard,
  NDataTable,
  NInput,
  NPopconfirm,
  NSelect,
  NSpace,
  NTag,
  useMessage,
  type DataTableColumns,
} from 'naive-ui'
import type { Connection } from '../../api/connections'
import * as jobsApi from '../../api/jobs'
import type { Job } from '../../api/jobs'
import * as bkApi from '../../api/backups'
import type { BackupFile } from '../../api/backups'
import { useStatusTag } from '../../composables/useStatusTag'
import { fullTime, relativeTime } from '../../composables/useRelativeTime'
import { fmtBytes, fmtDuration } from '../../utils/format'
import EmptyState from '../EmptyState.vue'
import DbTypeTag from '../DbTypeTag.vue'
import AppIcon from '../AppIcon.vue'
import { useBreakpoint } from '../../composables/useBreakpoint'

const { isMobile } = useBreakpoint()
const msg = useMessage()
const router = useRouter()

const props = defineProps<{ files: BackupFile[]; jobs: Job[]; conns: Connection[] }>()
const emit = defineEmits<{ (e: 'refresh'): void; (e: 'restore', id: number): void }>()

const backupRun = inject<{
  runBackupFor: (connId: number | null) => Promise<void>
  show: { value: boolean }
  events: { value: Array<{ id: number; stage: string; detail?: string }> }
  status: { value: string }
  subscribe: (id: number, eventsUrl?: (id: number) => string, opts?: { terminal: string[] }) => void
}>('backupRun')!

const selectedConn = ref<number | null>(null)
const filter = ref('')
const statusFilter = ref('')

const statusFilterOptions = [
  { label: '全部状态', value: '' },
  { label: '成功', value: 'success' },
  { label: '失败', value: 'failed' },
  { label: '已取消', value: 'cancelled' },
]

const connOptions = computed(() =>
  props.conns.map((c) => ({ label: `${c.name} (${c.type})`, value: c.id })),
)

const connMap = computed(() => {
  const m = new Map<number, Connection>()
  for (const c of props.conns) m.set(c.id, c)
  return m
})

function connLabel(id: number) {
  return connMap.value.get(id)?.name ?? `#${id}`
}

async function runNow() {
  if (selectedConn.value == null) {
    if (props.conns.length === 1) {
      selectedConn.value = props.conns[0].id
    } else if (props.conns.length === 0) {
      router.push('/connections')
      return
    } else {
      msg.warning('请先选择要备份的数据库连接')
      return
    }
  }
  await backupRun.runBackupFor(selectedConn.value)
}

async function cancel(id: number) {
  try {
    await jobsApi.cancelJob(id)
    msg.success('已请求取消')
    emit('refresh')
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '取消失败')
  }
}

async function remove(id: number) {
  try {
    await bkApi.deleteBackup(id)
    msg.success('已删除')
    emit('refresh')
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '删除失败')
  }
}

function download(id: number) {
  window.open(bkApi.downloadUrl(id), '_blank')
}

const statusTag = useStatusTag()

const verifyTag = (s: string | null, err?: string | null) => {
  if (!s) {
    return h(NTag, { type: 'default', size: 'small', bordered: false }, { default: () => '未验证' })
  }
  if (s === 'running') {
    return h(
      NTag,
      { type: 'info', size: 'small', bordered: false, round: true },
      { default: () => h('span', { class: 'status-pill' }, [h('span', { class: 'pulse-dot is-active' }), '校验中']) },
    )
  }
  const map: Record<string, { type: 'success' | 'error'; label: string }> = {
    passed: { type: 'success', label: '通过' },
    failed: { type: 'error', label: '损坏' },
  }
  const meta = map[s] ?? { type: 'error' as const, label: s }
  const tag = h(NTag, { type: meta.type, size: 'small', bordered: false }, { default: () => meta.label })
  return err ? h('span', { title: err, style: 'cursor:help' }, [tag]) : tag
}

async function verify(id: number) {
  try {
    await bkApi.verifyBackup(id)
    msg.success('校验任务已排队')
    backupRun.show.value = true
    backupRun.subscribe(id, undefined, { terminal: ['passed', 'failed'] })
    watchOnceStatus()
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '校验任务排队失败')
  }
}

function watchOnceStatus() {
  const stop = watch(
    () => backupRun.status.value,
    (s: string) => {
      if (s === 'passed' || s === 'failed') {
        emit('refresh')
        stop()
      }
    },
  )
}

const filtered = computed(() => {
  const kw = filter.value.trim().toLowerCase()
  return props.files.filter((r) => {
    if (statusFilter.value && r.status !== statusFilter.value) return false
    if (!kw) return true
    return (
      connLabel(r.connection_id).toLowerCase().includes(kw) ||
      (r.db_name || '').toLowerCase().includes(kw)
    )
  })
})

const jobColumns: DataTableColumns<Job> = [
  { title: '任务 ID', key: 'id', width: 90, render: (r) => h('span', { class: 'mono' }, `#${r.id}`) },
  {
    title: '连接',
    key: 'connection_id',
    render: (r) => connLabel(r.connection_id),
  },
  { title: '触发', key: 'trigger', render: (r) => (r.trigger === 'scheduled' ? '计划' : '手动') },
  { title: '库', key: 'db_name', render: (r) => r.db_name || '全部' },
  { title: '状态', key: 'status', render: (r) => statusTag(r.status) },
  {
    title: '操作',
    key: 'actions',
    width: 100,
    render: (r) => h(NButton, { size: 'small', onClick: () => cancel(r.id) }, { default: () => '取消' }),
  },
]

const fileColumns: DataTableColumns<BackupFile> = [
  {
    title: '时间',
    key: 'started_at',
    width: 130,
    render: (r) => h('span', { title: fullTime(r.started_at), style: 'color:var(--text-muted)' }, relativeTime(r.started_at)),
  },
  {
    title: '连接',
    key: 'connection_id',
    render: (r) => {
      const c = connMap.value.get(r.connection_id)
      return h('div', { style: 'display:inline-flex;align-items:center;gap:8px' }, [
        c ? h(DbTypeTag, { type: c.type, showLabel: false }) : null,
        h('span', { style: 'font-weight:500' }, c?.name ?? `#${r.connection_id}`),
      ])
    },
  },
  { title: '库范围', key: 'db_name', ellipsis: { tooltip: true }, render: (r) => r.db_name || (r.db_names ? '多库集合' : '全部') },
  { title: '触发', key: 'trigger', width: 70, render: (r) => (r.trigger === 'scheduled' ? '计划' : '手动') },
  { title: '状态', key: 'status', width: 100, render: (r) => statusTag(r.status) },
  { title: '校验', key: 'verify_status', width: 90, render: (r) => verifyTag(r.verify_status, r.verify_error) },
  { title: '大小', key: 'size', width: 95, render: (r) => h('span', { class: 'mono' }, fmtBytes(r.size, '—')) },
  { title: '耗时', key: 'duration_ms', width: 90, render: (r) => h('span', { class: 'mono' }, fmtDuration(r.duration_ms)) },
  {
    title: '操作',
    key: 'actions',
    width: 240,
    render: (r) =>
      h(NSpace, { size: 'small' }, {
        default: () => [
          r.status === 'success'
            ? h(NButton, { size: 'small', onClick: () => download(r.id) }, { default: () => '下载' })
            : null,
          r.status === 'success' && r.file_path && r.verify_status !== 'running'
            ? h(NButton, { size: 'small', onClick: () => verify(r.id) }, { default: () => '验证' })
            : null,
          r.status === 'success'
            ? h(NButton, { size: 'small', type: 'primary', ghost: true, onClick: () => emit('restore', r.id) }, { default: () => '恢复' })
            : null,
          h(
            NPopconfirm,
            { onPositiveClick: () => remove(r.id) },
            {
              trigger: () => h(NButton, { size: 'small', type: 'error', ghost: true }, { default: () => '删除' }),
              default: () => '确认删除该备份记录及本地/云端文件?',
            },
          ),
        ],
      }),
  },
]
</script>

<template>
  <n-space vertical :size="16">
    <!-- Quick trigger -->
    <n-card>
      <div class="ops-toolbar" style="margin-bottom: 0">
        <div class="ops-toolbar-group" style="flex: 1">
          <n-select
            v-model:value="selectedConn"
            :options="connOptions"
            placeholder="选择要立即备份的数据库连接"
            style="width: min(320px, 100%)"
            filterable
          />
          <n-button type="primary" @click="runNow">
            <template #icon><AppIcon name="play" :size="15" /></template>
            立即备份
          </n-button>
        </div>
        <n-button quaternary size="small" @click="emit('refresh')">
          <template #icon><AppIcon name="refresh" :size="15" /></template>
          刷新列表
        </n-button>
      </div>
    </n-card>

    <!-- Running Jobs -->
    <n-card v-if="jobs.length" title="进行中的任务">
      <template v-if="!isMobile">
        <n-data-table :columns="jobColumns" :data="jobs" :bordered="false" size="small" striped :scroll-x="560" />
      </template>
      <template v-else>
        <div class="mcard-list">
          <div v-for="j in jobs" :key="j.id" class="mcard">
            <div class="mcard-head">
              <span class="mono">#{{ j.id }} · {{ connLabel(j.connection_id) }}</span>
              <component :is="statusTag(j.status)" />
            </div>
            <div class="mrow"><span class="mlabel">库范围</span><span class="mval">{{ j.db_name || '全部' }}</span></div>
            <div class="mactions">
              <n-button size="small" @click="cancel(j.id)">取消任务</n-button>
            </div>
          </div>
        </div>
      </template>
    </n-card>

    <!-- Archive Files -->
    <n-card title="备份归档">
      <template #header-extra>
        <div class="ops-toolbar-group">
          <n-select v-model:value="statusFilter" :options="statusFilterOptions" size="small" style="width: 112px" />
          <n-input
            v-model:value="filter"
            placeholder="筛选连接名/库名…"
            size="small"
            clearable
            style="width: min(200px, 44vw)"
          >
            <template #prefix><AppIcon name="search" :size="14" /></template>
          </n-input>
        </div>
      </template>

      <template v-if="!isMobile">
        <n-data-table
          v-if="filtered.length"
          :columns="fileColumns"
          :data="filtered"
          :bordered="false"
          size="small"
          striped
          :pagination="{ pageSize: 15 }"
          :scroll-x="920"
        />
        <EmptyState
          v-else-if="!filter && !statusFilter"
          icon="hard-drive"
          text="还没有备份文件"
          :description="conns.length ? '在上方选择连接并点击「立即备份」即可生成归档。' : '请先创建一个数据库连接。'"
          :action-text="conns.length ? '立即备份' : '去新建连接'"
          @action="runNow"
        />
        <EmptyState v-else icon="search" text="没有匹配的备份记录" />
      </template>

      <template v-else>
        <div v-if="filtered.length" class="mcard-list">
          <div v-for="r in filtered" :key="r.id" class="mcard">
            <div class="mcard-head">
              <span>{{ connLabel(r.connection_id) }} · {{ r.db_name || (r.db_names ? '多库集合' : '全部') }}</span>
              <component :is="statusTag(r.status)" />
            </div>
            <div class="mrow"><span class="mlabel">时间</span><span class="mval" :title="fullTime(r.started_at)">{{ relativeTime(r.started_at) }}</span></div>
            <div class="mrow"><span class="mlabel">触发</span><span class="mval">{{ r.trigger === 'scheduled' ? '计划' : '手动' }}</span></div>
            <div class="mrow"><span class="mlabel">校验</span><span class="mval"><component :is="verifyTag(r.verify_status, r.verify_error)" /></span></div>
            <div class="mrow"><span class="mlabel">大小 / 耗时</span><span class="mval mono">{{ fmtBytes(r.size, '—') }} · {{ fmtDuration(r.duration_ms) }}</span></div>
            <div class="mactions">
              <n-button v-if="r.status === 'success'" size="small" @click="download(r.id)">下载</n-button>
              <n-button v-if="r.status === 'success' && r.file_path && r.verify_status !== 'running'" size="small" @click="verify(r.id)">验证</n-button>
              <n-button v-if="r.status === 'success'" size="small" type="primary" ghost @click="emit('restore', r.id)">恢复</n-button>
              <n-popconfirm @positive-click="remove(r.id)">
                <template #trigger><n-button size="small" type="error" ghost>删除</n-button></template>
                确认删除?
              </n-popconfirm>
            </div>
          </div>
        </div>
        <EmptyState
          v-else-if="!filter && !statusFilter"
          icon="hard-drive"
          text="还没有备份文件"
          :action-text="conns.length ? '立即备份' : '去新建连接'"
          @action="runNow"
        />
        <EmptyState v-else icon="search" text="没有匹配的备份记录" />
      </template>
    </n-card>
  </n-space>
</template>
