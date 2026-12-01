<script setup lang="ts">
import { computed, h, onMounted, ref } from 'vue'
import {
  NButton,
  NCard,
  NDataTable,
  NInput,
  NModal,
  NSelect,
  NSpace,
  NTag,
  NText,
  useMessage,
  type DataTableColumns,
} from 'naive-ui'
import PageHeader from '../components/PageHeader.vue'
import EmptyState from '../components/EmptyState.vue'
import AppIcon from '../components/AppIcon.vue'
import { useBreakpoint } from '../composables/useBreakpoint'
import { useStatusTag } from '../composables/useStatusTag'
import { fullTime, parseTs, relativeTime } from '../composables/useRelativeTime'
import * as logsApi from '../api/logs'
import type { SystemLog } from '../api/logs'

const { isMobile } = useBreakpoint()
const msg = useMessage()
const statusTag = useStatusTag()

const data = ref<SystemLog[]>([])
const loading = ref(false)
const level = ref<string>('')
const keyword = ref('')
const detailLog = ref<SystemLog | null>(null)

const levelOpts = [
  { label: '全部级别', value: '' },
  { label: '信息 (info)', value: 'info' },
  { label: '警告 (warning)', value: 'warning' },
  { label: '错误 (error)', value: 'error' },
]

async function load() {
  loading.value = true
  try {
    const { data: d } = await logsApi.listLogs(level.value || undefined)
    data.value = d
  } catch {
    msg.error('加载系统日志失败')
  } finally {
    loading.value = false
  }
}

const filtered = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  if (!kw) return data.value
  return data.value.filter(
    (r) =>
      r.message.toLowerCase().includes(kw) ||
      r.source.toLowerCase().includes(kw) ||
      (r.context || '').toLowerCase().includes(kw),
  )
})

function formatContext(ctx: string | null) {
  if (!ctx) return ''
  try {
    return JSON.stringify(JSON.parse(ctx), null, 2)
  } catch {
    return ctx
  }
}

const columns: DataTableColumns<SystemLog> = [
  {
    title: '时间',
    key: 'created_at',
    width: 155,
    render: (r) =>
      h('span', { title: fullTime(r.created_at), class: 'mono', style: 'font-size:12.5px;color:var(--text-muted)' }, parseTs(r.created_at).toLocaleString('zh-CN')),
  },
  { title: '级别', key: 'level', width: 95, render: (r) => statusTag(r.level) },
  {
    title: '来源',
    key: 'source',
    width: 110,
    render: (r) => h(NTag, { size: 'small', bordered: false, class: 'mono' }, { default: () => r.source }),
  },
  { title: '消息', key: 'message', ellipsis: { tooltip: true } },
  {
    title: '上下文',
    key: 'context',
    width: 90,
    render: (r) =>
      r.context
        ? h(NButton, { size: 'tiny', quaternary: true, type: 'primary', onClick: () => (detailLog.value = r) }, { default: () => '详情' })
        : h('span', { style: 'color:var(--text-muted)' }, '—'),
  },
]

onMounted(load)
</script>

<template>
  <PageHeader title="系统日志" description="备份、恢复、云同步、调度看门狗与系统运行审计记录">
    <n-button quaternary :loading="loading" @click="load">
      <template #icon><AppIcon name="refresh" :size="16" /></template>
      刷新
    </n-button>
  </PageHeader>

  <n-card>
    <div class="ops-toolbar">
      <div class="ops-toolbar-group">
        <n-select v-model:value="level" :options="levelOpts" style="width: 145px" @update:value="load" />
        <n-input
          v-model:value="keyword"
          placeholder="搜索消息、来源或详情…"
          clearable
          style="width: min(260px, 100%)"
        >
          <template #prefix><AppIcon name="search" :size="15" /></template>
        </n-input>
      </div>
      <n-text depth="3" class="tabular" style="font-size: 12.5px">
        显示 {{ filtered.length }} 条记录
      </n-text>
    </div>

    <template v-if="!isMobile">
      <n-data-table
        v-if="filtered.length"
        :columns="columns"
        :data="filtered"
        :loading="loading"
        :bordered="false"
        size="small"
        striped
        :pagination="{ pageSize: 20 }"
        :scroll-x="720"
      />
      <EmptyState v-else-if="!loading" icon="logs" text="暂无系统日志" description="当前筛选条件下没有匹配的运行日志。" />
    </template>

    <template v-else>
      <div v-if="filtered.length" class="mcard-list">
        <div v-for="r in filtered" :key="r.id" class="mcard">
          <div class="mcard-head">
            <n-tag size="small" :bordered="false" class="mono">{{ r.source }}</n-tag>
            <component :is="statusTag(r.level)" />
          </div>
          <div style="font-size: 13.5px; line-height: 1.5; margin-bottom: 6px">{{ r.message }}</div>
          <div class="mrow">
            <span class="mlabel">时间</span>
            <span class="mval mono" :title="fullTime(r.created_at)">{{ relativeTime(r.created_at) }}</span>
          </div>
          <div v-if="r.context" class="mactions">
            <n-button size="small" @click="detailLog = r">查看上下文详情</n-button>
          </div>
        </div>
      </div>
      <EmptyState v-else-if="!loading" icon="logs" text="暂无系统日志" />
    </template>
  </n-card>

  <n-modal
    :show="!!detailLog"
    preset="card"
    class="ops-modal-wide"
    title="日志上下文详情"
    @update:show="(v: boolean) => { if (!v) detailLog = null }"
  >
    <template v-if="detailLog">
      <n-space vertical :size="10">
        <n-space align="center" :size="8">
          <component :is="statusTag(detailLog.level)" />
          <n-tag size="small" :bordered="false" class="mono">{{ detailLog.source }}</n-tag>
          <n-text depth="3" class="mono" style="font-size: 12px">{{ fullTime(detailLog.created_at) }}</n-text>
        </n-space>
        <div style="font-weight: 600; font-size: 14px">{{ detailLog.message }}</div>
        <pre class="ops-log-box" style="margin: 0; white-space: pre-wrap; word-break: break-word">{{ formatContext(detailLog.context) }}</pre>
      </n-space>
    </template>
  </n-modal>
</template>
