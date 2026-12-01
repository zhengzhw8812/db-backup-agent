<script setup lang="ts">
// 四页合一壳:备份文件 / 备份计划 / 恢复
import { computed, h, onMounted, onUnmounted, provide, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  NDrawer,
  NDrawerContent,
  NIcon,
  NStep,
  NSteps,
  NTabPane,
  NTabs,
  NText,
  useMessage,
} from 'naive-ui'
import PageHeader from '../components/PageHeader.vue'
import AppIcon, { type IconName } from '../components/AppIcon.vue'
import * as connApi from '../api/connections'
import type { Connection } from '../api/connections'
import * as bkApi from '../api/backups'
import type { BackupFile } from '../api/backups'
import * as jobsApi from '../api/jobs'
import type { Job } from '../api/jobs'
import * as schedApi from '../api/schedules'
import type { Schedule } from '../api/schedules'
import * as rsApi from '../api/restore'
import type { Restore } from '../api/restore'
import { useJobStream } from '../composables/useJobStream'
import { useBreakpoint } from '../composables/useBreakpoint'
import FilesTab from '../components/backup/FilesTab.vue'
import SchedulesTab from '../components/backup/SchedulesTab.vue'
import RestoreTab from '../components/backup/RestoreTab.vue'

const msg = useMessage()
const route = useRoute()
const router = useRouter()
const { isMobile } = useBreakpoint()

// ---------- 共享数据 ----------
const conns = ref<Connection[]>([])
const files = ref<BackupFile[]>([])
const jobs = ref<Job[]>([])
const schedules = ref<Schedule[]>([])
const restores = ref<Restore[]>([])

async function load() {
  try {
    const [c, f, j, s, r] = await Promise.all([
      connApi.listConnections(),
      bkApi.listBackups({ limit: 200 }),
      jobsApi.listJobs(),
      schedApi.listSchedules(),
      rsApi.listRestores(),
    ])
    conns.value = c.data
    files.value = f.data
    jobs.value = j.data
    schedules.value = s.data
    restores.value = r.data
  } catch {
    msg.error('加载数据失败')
  }
}

// ---------- Tab 状态与 URL query 同步 ----------
const TABS = ['files', 'schedules', 'restore']
function normalizeTab(t: unknown): string {
  return TABS.includes(t as string) ? (t as string) : 'files'
}
const activeTab = ref(normalizeTab(route.query.tab))
watch(
  () => route.query.tab,
  (t) => {
    activeTab.value = normalizeTab(t)
  },
)
function onTabUpdate(tab: string) {
  activeTab.value = tab
  router.replace({ query: { ...route.query, tab } })
}

// ---------- 备份 & 验证进度流 ----------
const showProgress = ref(false)
const drawerMode = ref<'backup' | 'verify'>('backup')
const { events, status, subscribe: rawSubscribe } = useJobStream()
let pollTimer: number | undefined
let trackedIds: number[] = []

function subscribe(id: number, eventsUrl?: (id: number) => string, opts?: { terminal: string[] }) {
  drawerMode.value = opts?.terminal?.includes('passed') ? 'verify' : 'backup'
  rawSubscribe(id, eventsUrl, opts)
}

function poll() {
  if (pollTimer) window.clearInterval(pollTimer)
  pollTimer = window.setInterval(async () => {
    await load()
    const stillRunning =
      trackedIds.length > 0
        ? jobs.value.some((j) => trackedIds.includes(j.id))
        : jobs.value.length > 0
    if (!stillRunning) {
      trackedIds = []
      window.clearInterval(pollTimer)
      pollTimer = undefined
    }
  }, 2000)
}

async function runBackupFor(connId: number | null) {
  if (connId == null) {
    msg.warning('请先选择连接')
    return
  }
  try {
    const r = await jobsApi.runBackup(connId)
    const ids = r.data.record_ids || []
    trackedIds = ids
    drawerMode.value = 'backup'
    showProgress.value = true
    if (ids.length) subscribe(ids[0])
    msg.success(`已创建 ${ids.length} 条备份任务`)
    poll()
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '启动失败')
  }
}

provide('backupRun', { runBackupFor, show: showProgress, events, status, subscribe })

const BACKUP_STAGES = ['dump', 'compress', 'success']
const VERIFY_STAGES = ['verify', 'passed']

const activeStages = computed(() => (drawerMode.value === 'verify' ? VERIFY_STAGES : BACKUP_STAGES))

const stepStatus = computed<'error' | 'finish' | 'process'>(() => {
  if (status.value === 'failed' || status.value === 'cancelled') return 'error'
  if (['success', 'passed', 'partial'].includes(status.value)) return 'finish'
  return 'process'
})

function currentStep() {
  const stages = activeStages.value
  if (['success', 'passed', 'partial'].includes(status.value)) return stages.length
  if (status.value === 'failed' || status.value === 'cancelled') {
    const prev = events.value.filter((e) => !['failed', 'cancelled'].includes(e.stage)).slice(-1)[0]?.stage ?? ''
    return Math.max(stages.indexOf(prev) + 1, 1)
  }
  const last = events.value.filter((e) => stages.includes(e.stage)).slice(-1)[0]?.stage
  return last ? stages.indexOf(last) + 1 : 0
}

// ---------- 文件表「恢复」按钮:切到恢复 Tab 并预选 ----------
const restorePreset = ref<{ id: number; n: number } | null>(null)
let presetSeq = 0
function onRestorePreset(id: number) {
  restorePreset.value = { id, n: ++presetSeq }
  onTabUpdate('restore')
}

function onScheduleRunNow(connectionId: number) {
  onTabUpdate('files')
  runBackupFor(connectionId)
}

function tabLabel(icon: IconName, text: string) {
  return () =>
    h('span', { style: 'display:inline-flex;align-items:center;gap:6px' }, [
      h(NIcon, { size: 15 }, { default: () => h(AppIcon, { name: icon, size: 15 }) }),
      text,
    ])
}

onMounted(async () => {
  await load()
  if (jobs.value.length > 0) {
    trackedIds = jobs.value.map((j) => j.id)
    poll()
  }
})

onUnmounted(() => {
  if (pollTimer) window.clearInterval(pollTimer)
})
</script>

<template>
  <PageHeader title="备份与恢复" description="管理备份文件、自动调度计划与数据恢复任务" />

  <n-tabs :value="activeTab" type="line" animated @update:value="onTabUpdate">
    <n-tab-pane name="files" :tab="tabLabel('hard-drive', '备份文件')">
      <FilesTab :files="files" :jobs="jobs" :conns="conns" @refresh="load" @restore="onRestorePreset" />
    </n-tab-pane>
    <n-tab-pane name="schedules" :tab="tabLabel('clock', '备份计划')" display-directive="show:lazy">
      <SchedulesTab :schedules="schedules" :conns="conns" @refresh="load" @run-now="onScheduleRunNow" />
    </n-tab-pane>
    <n-tab-pane name="restore" :tab="tabLabel('refresh', '数据恢复')" display-directive="show:lazy">
      <RestoreTab :files="files" :conns="conns" :restores="restores" :preset="restorePreset" @refresh="load" />
    </n-tab-pane>
  </n-tabs>

  <n-drawer v-model:show="showProgress" :width="isMobile ? '100%' : 440" placement="right">
    <n-drawer-content :title="drawerMode === 'verify' ? '备份校验进度' : '备份执行进度'" closable>
      <n-steps vertical :current="currentStep()" :status="stepStatus">
        <template v-if="drawerMode === 'verify'">
          <n-step title="完整性校验 (verify)" description="校验 gzip CRC 与 SHA-256 摘要" />
          <n-step title="校验完成 (passed)" description="归档文件完整可用" />
        </template>
        <template v-else>
          <n-step title="数据导出 (dump)" description="从数据库实例流式导出数据" />
          <n-step title="压缩与哈希 (compress)" description="生成 gzip 归档并计算 SHA-256" />
          <n-step title="备份完成 (success)" description="归档已落盘并触发云端同步" />
        </template>
      </n-steps>

      <div style="margin-top: 20px">
        <n-text depth="3" style="font-size: 12.5px">实时事件流</n-text>
        <div class="ops-log-box">
          <div v-if="!events.length" style="opacity: 0.6">等待 Worker 推送进度…</div>
          <div v-for="e in events" :key="e.id">
            <span style="color: var(--accent)">•</span> {{ e.stage }}
            <span v-if="e.detail" style="opacity: 0.7"> — {{ e.detail }}</span>
          </div>
        </div>
      </div>
    </n-drawer-content>
  </n-drawer>
</template>
