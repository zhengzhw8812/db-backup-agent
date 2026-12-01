<script setup lang="ts">
import { computed, h, onUnmounted, ref, watch } from 'vue'
import {
  NAlert,
  NButton,
  NCard,
  NDataTable,
  NDrawer,
  NDrawerContent,
  NInput,
  NModal,
  NSelect,
  NSpace,
  NStep,
  NSteps,
  NText,
  useMessage,
  type DataTableColumns,
} from 'naive-ui'
import EmptyState from '../EmptyState.vue'
import AppIcon from '../AppIcon.vue'
import { useBreakpoint } from '../../composables/useBreakpoint'
import { useStatusTag } from '../../composables/useStatusTag'
import { fullTime, relativeTime } from '../../composables/useRelativeTime'
import { fmtBytes, fmtDuration } from '../../utils/format'
import type { BackupFile } from '../../api/backups'
import type { Connection } from '../../api/connections'
import * as rsApi from '../../api/restore'
import type { Restore } from '../../api/restore'
import { useJobStream } from '../../composables/useJobStream'

const { isMobile } = useBreakpoint()
const msg = useMessage()
const props = defineProps<{
  files: BackupFile[]
  conns: Connection[]
  restores: Restore[]
  preset: { id: number; n: number } | null
}>()
const emit = defineEmits<{ (e: 'refresh'): void }>()

const selectedBackup = ref<number | null>(null)
const selectedConn = ref<number | null>(null)
const showConfirm = ref(false)
const confirmText = ref('')
const showProgress = ref(false)
const currentRestoreId = ref<number | null>(null)
const submitting = ref(false)
const { events, status, subscribe } = useJobStream()
let pollTimer: number | undefined

const TERMINAL_RESTORE = ['success', 'partial', 'failed', 'cancelled']

const successBackups = computed(() => props.files.filter((b) => b.status === 'success'))

function connById(id: number) {
  return props.conns.find((c) => c.id === id)
}

function connLabel(id: number) {
  return connById(id)?.name ?? `#${id}`
}

const selectedBackupObj = computed(() =>
  props.files.find((x) => x.id === selectedBackup.value) ?? null,
)

const selectedSourceType = computed(() =>
  selectedBackupObj.value ? connById(selectedBackupObj.value.connection_id)?.type : undefined,
)

const selectedSetCount = computed(() => {
  const b = selectedBackupObj.value
  if (!b?.db_names) return 0
  try {
    return (JSON.parse(b.db_names) as string[]).length
  } catch {
    return 0
  }
})

// 仅列出与所选备份同类型（且支持恢复）的目标连接
const compatibleConns = computed(() => {
  const list = props.conns.filter((c) => c.type !== 'redis')
  if (!selectedSourceType.value) return list
  return list.filter((c) => c.type === selectedSourceType.value)
})

watch(
  () => props.preset,
  (v) => {
    if (v) selectedBackup.value = v.id
  },
  { immediate: true, deep: true },
)

watch(selectedSourceType, (srcType) => {
  if (!srcType || selectedConn.value == null) return
  const cur = connById(selectedConn.value)
  if (cur && cur.type !== srcType) {
    selectedConn.value = null
  }
})

const backupOptions = computed(() =>
  successBackups.value.map((b) => {
    const dbPart = b.db_name || (b.db_names ? '多库集合' : '全部')
    return {
      label: `#${b.id} · ${connLabel(b.connection_id)} (${dbPart}) · ${relativeTime(b.started_at)} · ${fmtBytes(b.size, '—')}`,
      value: b.id,
    }
  }),
)

const connOptions = computed(() =>
  compatibleConns.value.map((c) => ({ label: `${c.name} (${c.type})`, value: c.id })),
)

const targetConn = computed(() => connById(selectedConn.value ?? -1))
const canSubmit = computed(() => selectedBackup.value != null && selectedConn.value != null)
const confirmMatches = computed(() => targetConn.value != null && confirmText.value === targetConn.value.name)

function openConfirm() {
  if (selectedBackup.value == null) {
    msg.warning('请先选择备份')
    return
  }
  if (selectedConn.value == null) {
    msg.warning('请先选择目标连接')
    return
  }
  confirmText.value = ''
  showConfirm.value = true
}

async function doRestore() {
  if (selectedBackup.value == null || selectedConn.value == null || !confirmMatches.value) return
  showConfirm.value = false
  submitting.value = true
  try {
    const r = await rsApi.runRestore(selectedBackup.value, selectedConn.value)
    currentRestoreId.value = r.data.record_id
    showProgress.value = true
    subscribe(r.data.record_id, rsApi.eventsUrl, { terminal: TERMINAL_RESTORE })
    poll()
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '启动恢复失败')
  } finally {
    submitting.value = false
  }
}

function poll() {
  if (pollTimer) window.clearInterval(pollTimer)
  pollTimer = window.setInterval(async () => {
    emit('refresh')
    if (TERMINAL_RESTORE.includes(status.value)) {
      window.clearInterval(pollTimer)
      pollTimer = undefined
    }
  }, 2000)
}

async function cancelCurrent() {
  if (currentRestoreId.value == null) return
  try {
    await rsApi.cancelRestore(currentRestoreId.value)
    msg.success('已请求取消')
    emit('refresh')
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '取消失败')
  }
}

const STAGES = ['verify', 'decompress', 'restore', 'success']

const stepStatus = computed<'error' | 'finish' | 'process'>(() => {
  if (status.value === 'failed' || status.value === 'cancelled') return 'error'
  if (status.value === 'success' || status.value === 'partial') return 'finish'
  return 'process'
})

function currentStep() {
  if (status.value === 'success' || status.value === 'partial') return STAGES.length
  if (status.value === 'failed' || status.value === 'cancelled') {
    const prev = events.value.filter((e) => !['failed', 'cancelled'].includes(e.stage)).slice(-1)[0]?.stage ?? ''
    return Math.max(STAGES.indexOf(prev) + 1, 1)
  }
  const last = events.value.filter((e) => STAGES.includes(e.stage)).slice(-1)[0]?.stage
  return last ? STAGES.indexOf(last) + 1 : 0
}

const statusTag = useStatusTag()

const restoreColumns: DataTableColumns<Restore> = [
  { title: '记录', key: 'id', width: 75, render: (r) => h('span', { class: 'mono' }, `#${r.id}`) },
  { title: '源备份', key: 'backup_record_id', width: 85, render: (r) => h('span', { class: 'mono' }, `#${r.backup_record_id}`) },
  { title: '目标连接', key: 'target_connection_id', render: (r) => connLabel(r.target_connection_id) },
  { title: '状态', key: 'status', width: 105, render: (r) => statusTag(r.status) },
  { title: '耗时', key: 'duration_ms', width: 95, render: (r) => h('span', { class: 'mono' }, fmtDuration(r.duration_ms)) },
  {
    title: '时间',
    key: 'started_at',
    width: 120,
    render: (r) => h('span', { title: fullTime(r.started_at), style: 'color:var(--text-muted)' }, relativeTime(r.started_at)),
  },
  { title: '详情 / 错误', key: 'error', ellipsis: { tooltip: true }, render: (r) => r.error || '—' },
]

onUnmounted(() => {
  if (pollTimer) window.clearInterval(pollTimer)
})
</script>

<template>
  <n-space vertical :size="16">
    <n-card title="一键恢复">
      <div class="restore-form">
        <div class="restore-row">
          <div class="restore-field">
            <label class="field-lbl">选择备份归档</label>
            <n-select
              v-model:value="selectedBackup"
              :options="backupOptions"
              placeholder="选择一份成功的备份归档"
              filterable
            />
          </div>
          <div class="restore-field">
            <label class="field-lbl">选择同类型目标连接</label>
            <n-select
              v-model:value="selectedConn"
              :options="connOptions"
              placeholder="选择要写入的目标连接"
              filterable
            />
          </div>
          <div class="restore-cta">
            <n-button type="error" :loading="submitting" :disabled="!canSubmit" @click="openConfirm">
              <template #icon><AppIcon name="refresh" :size="15" /></template>
              执行恢复
            </n-button>
          </div>
        </div>

        <n-alert v-if="selectedSetCount > 1" type="info" :bordered="false">
          当前所选为多库备份集（包含 {{ selectedSetCount }} 个数据库），恢复时将按顺序逐库还原；部分库失败将标记为「部分成功」并保留明细。
        </n-alert>

        <n-text depth="3" style="font-size: 12.5px">
          恢复会把备份写入目标连接并覆盖同名数据，操作不可撤销；服务端将在解压前强制校验 SHA-256 完整性。
        </n-text>
      </div>
    </n-card>

    <n-card title="恢复历史">
      <template v-if="!isMobile">
        <n-data-table
          v-if="restores.length"
          :columns="restoreColumns"
          :data="restores"
          :bordered="false"
          size="small"
          striped
          :scroll-x="720"
        />
        <EmptyState v-else icon="refresh" text="还没有恢复记录" description="在上方选择备份和目标连接即可发起数据恢复。" />
      </template>

      <template v-else>
        <div v-if="restores.length" class="mcard-list">
          <div v-for="r in restores" :key="r.id" class="mcard">
            <div class="mcard-head">
              <span class="mono">#{{ r.id }} → {{ connLabel(r.target_connection_id) }}</span>
              <component :is="statusTag(r.status)" />
            </div>
            <div class="mrow"><span class="mlabel">源备份</span><span class="mval mono">#{{ r.backup_record_id }}</span></div>
            <div class="mrow"><span class="mlabel">时间</span><span class="mval" :title="fullTime(r.started_at)">{{ relativeTime(r.started_at) }}</span></div>
            <div class="mrow"><span class="mlabel">耗时</span><span class="mval mono">{{ fmtDuration(r.duration_ms) }}</span></div>
            <div v-if="r.error" class="mrow"><span class="mlabel">错误</span><span class="mval">{{ r.error }}</span></div>
          </div>
        </div>
        <EmptyState v-else icon="refresh" text="还没有恢复记录" />
      </template>
    </n-card>
  </n-space>

  <n-modal v-model:show="showConfirm" preset="card" class="ops-modal" title="高危操作二次确认">
    <n-space vertical :size="12">
      <n-alert type="error" :bordered="false">
        即将把备份 #{{ selectedBackup }} 还原到目标连接 <b>{{ targetConn?.name }}</b>，并覆盖同名数据。
      </n-alert>
      <n-text depth="3">请输入目标连接名称 <b class="mono">{{ targetConn?.name }}</b> 以确认：</n-text>
      <n-input v-model:value="confirmText" placeholder="输入目标连接名" />
      <n-button type="error" block :disabled="!confirmMatches" @click="doRestore">确认执行恢复</n-button>
    </n-space>
  </n-modal>

  <n-drawer v-model:show="showProgress" :width="isMobile ? '100%' : 440" placement="right">
    <n-drawer-content title="恢复执行进度" closable>
      <n-steps vertical :current="currentStep()" :status="stepStatus">
        <n-step title="完整性校验 (verify)" description="校验路径安全与 SHA-256 摘要" />
        <n-step title="解压归档 (decompress)" description="解包备份集或解压 SQL" />
        <n-step title="写入还原 (restore)" description="向目标连接回放数据" />
        <n-step title="完成 (success)" description="还原结束" />
      </n-steps>
      <div style="margin-top: 20px">
        <n-space align="center" justify="space-between">
          <n-text depth="3" style="font-size: 12.5px">实时事件流</n-text>
          <n-button
            size="small"
            type="warning"
            ghost
            :disabled="TERMINAL_RESTORE.includes(status)"
            @click="cancelCurrent"
          >
            取消任务
          </n-button>
        </n-space>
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

<style scoped>
.restore-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.restore-row {
  display: grid;
  grid-template-columns: 1fr 1fr auto;
  gap: 12px;
  align-items: end;
}

.restore-field {
  min-width: 0;
}

.field-lbl {
  display: block;
  font-size: 12.5px;
  font-weight: 500;
  color: var(--text-secondary);
  margin-bottom: 6px;
}

@media (max-width: 900px) {
  .restore-row {
    grid-template-columns: 1fr;
  }
}
</style>
