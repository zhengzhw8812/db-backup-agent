<script setup lang="ts">
import { computed, h, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { NButton, NCard, NDataTable, NGrid, NGridItem, NSpace, NSpin, useMessage, type DataTableColumns } from 'naive-ui'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { BarChart, PieChart } from 'echarts/charts'
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import PageHeader from '../components/PageHeader.vue'
import EmptyState from '../components/EmptyState.vue'
import DbTypeTag from '../components/DbTypeTag.vue'
import AppIcon from '../components/AppIcon.vue'
import * as api from '../api/dashboard'
import type { DashboardStats, DashboardTrends } from '../api/dashboard'
import * as bkApi from '../api/backups'
import type { BackupFile } from '../api/backups'
import * as connApi from '../api/connections'
import type { Connection } from '../api/connections'
import { useTheme } from '../composables/useTheme'
import { useStatusTag } from '../composables/useStatusTag'
import { fullTime, relativeTime } from '../composables/useRelativeTime'
import { fmtBytes, fmtDuration } from '../utils/format'
import { dbMeta } from '../utils/dbicons'

use([CanvasRenderer, BarChart, PieChart, TooltipComponent, LegendComponent, GridComponent])

const router = useRouter()
const msg = useMessage()
const { dark } = useTheme()
const statusTag = useStatusTag()

const stats = ref<DashboardStats | null>(null)
const trends = ref<DashboardTrends | null>(null)
const recent = ref<BackupFile[]>([])
const conns = ref<Connection[]>([])
const loading = ref(true)

const connMap = computed(() => {
  const m = new Map<number, Connection>()
  for (const c of conns.value) m.set(c.id, c)
  return m
})

const hasDailyData = computed(() => (trends.value?.daily ?? []).some((d) => d.success > 0 || d.failed > 0))
const hasStorageData = computed(() => (trends.value?.by_type ?? []).some((t) => t.storage_bytes > 0))

const chartTheme = computed(() => ({
  text: dark.value ? '#94a3b8' : '#64748b',
  split: dark.value ? 'rgba(148, 163, 184, 0.12)' : 'rgba(15, 23, 42, 0.08)',
  tooltipBg: dark.value ? '#1e293b' : '#ffffff',
  tooltipBorder: dark.value ? 'rgba(148, 163, 184, 0.2)' : 'rgba(15, 23, 42, 0.1)',
  tooltipText: dark.value ? '#f1f5f9' : '#0f172a',
}))

const dailyOption = computed(() => ({
  tooltip: {
    trigger: 'axis',
    backgroundColor: chartTheme.value.tooltipBg,
    borderColor: chartTheme.value.tooltipBorder,
    textStyle: { color: chartTheme.value.tooltipText, fontSize: 12 },
  },
  legend: {
    data: ['成功', '失败'],
    top: 0,
    right: 0,
    textStyle: { color: chartTheme.value.text, fontSize: 12 },
  },
  grid: { left: 10, right: 10, top: 36, bottom: 8, containLabel: true },
  xAxis: {
    type: 'category',
    data: (trends.value?.daily ?? []).map((d) => d.date.slice(5)),
    axisLine: { lineStyle: { color: chartTheme.value.split } },
    axisLabel: { color: chartTheme.value.text, fontSize: 11 },
  },
  yAxis: {
    type: 'value',
    minInterval: 1,
    splitLine: { lineStyle: { color: chartTheme.value.split, type: 'dashed' } },
    axisLabel: { color: chartTheme.value.text, fontSize: 11 },
  },
  series: [
    {
      name: '成功',
      type: 'bar',
      stack: 't',
      barMaxWidth: 18,
      itemStyle: { color: '#10b981', borderRadius: [3, 3, 0, 0] },
      data: (trends.value?.daily ?? []).map((d) => d.success),
    },
    {
      name: '失败',
      type: 'bar',
      stack: 't',
      barMaxWidth: 18,
      itemStyle: { color: '#ef4444', borderRadius: [3, 3, 0, 0] },
      data: (trends.value?.daily ?? []).map((d) => d.failed),
    },
  ],
}))

const pieOption = computed(() => ({
  tooltip: {
    trigger: 'item',
    backgroundColor: chartTheme.value.tooltipBg,
    borderColor: chartTheme.value.tooltipBorder,
    textStyle: { color: chartTheme.value.tooltipText, fontSize: 12 },
    formatter: (p: any) => `${p.name}: ${fmtBytes(p.value)} (${p.percent}%)`,
  },
  legend: {
    bottom: 0,
    type: 'scroll',
    textStyle: { color: chartTheme.value.text, fontSize: 12 },
  },
  series: [
    {
      type: 'pie',
      radius: ['48%', '74%'],
      center: ['50%', '44%'],
      itemStyle: {
        borderRadius: 6,
        borderColor: dark.value ? '#111827' : '#ffffff',
        borderWidth: 2,
      },
      label: { show: false },
      data: (trends.value?.by_type ?? []).map((t) => {
        const meta = dbMeta(t.type)
        return {
          name: meta.label,
          value: t.storage_bytes,
          itemStyle: { color: meta.color },
        }
      }),
    },
  ],
}))

const recentColumns: DataTableColumns<BackupFile> = [
  {
    title: '连接',
    key: 'connection_id',
    render: (r) => {
      const c = connMap.value.get(r.connection_id)
      return h('div', { class: 'cell-conn' }, [
        c ? h(DbTypeTag, { type: c.type, showLabel: false }) : null,
        h('span', { class: 'cell-conn-name' }, c?.name ?? `#${r.connection_id}`),
      ])
    },
  },
  { title: '数据库', key: 'db_name', render: (r) => r.db_name || '全部' },
  { title: '状态', key: 'status', render: (r) => statusTag(r.status) },
  { title: '大小', key: 'size', render: (r) => h('span', { class: 'mono' }, fmtBytes(r.size, '—')) },
  { title: '耗时', key: 'duration_ms', render: (r) => h('span', { class: 'mono' }, fmtDuration(r.duration_ms)) },
  {
    title: '时间',
    key: 'started_at',
    render: (r) => h('span', { title: fullTime(r.started_at), class: 'muted-ts' }, relativeTime(r.started_at)),
  },
]

async function load() {
  loading.value = true
  try {
    const [s, t, b, c] = await Promise.all([
      api.getStats(),
      api.getTrends(),
      bkApi.listBackups({ limit: 6 }),
      connApi.listConnections(),
    ])
    stats.value = s.data
    trends.value = t.data
    recent.value = b.data
    conns.value = c.data
  } catch {
    msg.error('加载仪表盘数据失败')
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <PageHeader title="仪表盘" description="备份任务运行态势、存储分布与最近记录">
    <n-space :size="8">
      <n-button quaternary @click="load">
        <template #icon><AppIcon name="refresh" :size="16" /></template>
        刷新
      </n-button>
      <n-button @click="router.push('/connections')">
        <template #icon><AppIcon name="plus" :size="16" /></template>
        新增连接
      </n-button>
      <n-button type="primary" @click="router.push('/backups')">
        <template #icon><AppIcon name="play" :size="15" /></template>
        立即备份
      </n-button>
    </n-space>
  </PageHeader>

  <n-spin :show="loading">
    <!-- 4 KPI Cards -->
    <n-grid cols="1 s:2 l:4" responsive="screen" :x-gap="16" :y-gap="16">
      <n-grid-item>
        <div class="kpi-card ops-card ops-card-interactive">
          <div class="kpi-top">
            <span class="kpi-label">备份总次数</span>
            <span class="kpi-icon is-indigo"><AppIcon name="layers" :size="17" /></span>
          </div>
          <div class="kpi-value mono">{{ stats?.total ?? 0 }}</div>
          <div class="kpi-sub">
            成功 <span class="mono">{{ stats?.success ?? 0 }}</span> · 失败
            <span class="mono" :class="{ 'text-rose': (stats?.failed ?? 0) > 0 }">{{ stats?.failed ?? 0 }}</span>
          </div>
        </div>
      </n-grid-item>

      <n-grid-item>
        <div class="kpi-card ops-card ops-card-interactive">
          <div class="kpi-top">
            <span class="kpi-label">备份成功率</span>
            <span class="kpi-icon is-emerald"><AppIcon name="shield-check" :size="17" /></span>
          </div>
          <div class="kpi-value mono">{{ ((stats?.success_rate ?? 0) * 100).toFixed(1) }}%</div>
          <div class="kpi-sub">
            共 <span class="mono">{{ conns.length }}</span> 个已配置数据源
          </div>
        </div>
      </n-grid-item>

      <n-grid-item>
        <div class="kpi-card ops-card ops-card-interactive">
          <div class="kpi-top">
            <span class="kpi-label">本地存储占用</span>
            <span class="kpi-icon is-sky"><AppIcon name="hard-drive" :size="17" /></span>
          </div>
          <div class="kpi-value mono">{{ fmtBytes(stats?.storage_bytes ?? 0) }}</div>
          <div class="kpi-sub">已压缩归档总容量</div>
        </div>
      </n-grid-item>

      <n-grid-item>
        <div class="kpi-card ops-card ops-card-interactive">
          <div class="kpi-top">
            <span class="kpi-label">进行中任务</span>
            <span class="kpi-icon is-amber"><AppIcon name="activity" :size="17" /></span>
          </div>
          <div class="kpi-value-row">
            <span class="kpi-value mono">{{ stats?.running ?? 0 }}</span>
            <span v-if="(stats?.running ?? 0) > 0" class="live-badge">
              <span class="pulse-dot is-active" /> 运行中
            </span>
          </div>
          <div class="kpi-sub">
            {{ (stats?.running ?? 0) > 0 ? 'Worker 正在执行任务' : '当前队列空闲' }}
          </div>
        </div>
      </n-grid-item>
    </n-grid>

    <!-- Charts -->
    <n-grid cols="1 l:3" responsive="screen" :x-gap="16" :y-gap="16" style="margin-top: 16px">
      <n-grid-item span="1 l:2">
        <n-card title="近 30 天备份趋势">
          <v-chart v-if="hasDailyData" :option="dailyOption" style="height: 280px" autoresize />
          <EmptyState v-else icon="activity" text="近 30 天暂无备份趋势" description="触发一次备份后即可在此查看每日成功/失败趋势" />
        </n-card>
      </n-grid-item>

      <n-grid-item>
        <n-card title="存储分布">
          <v-chart v-if="hasStorageData" :option="pieOption" style="height: 280px" autoresize />
          <EmptyState v-else icon="database" text="暂无存储占用" description="成功生成备份归档后将按数据库类型展示容量占比" />
        </n-card>
      </n-grid-item>
    </n-grid>

    <!-- Recent Backups -->
    <n-card title="最近备份记录" style="margin-top: 16px">
      <template #header-extra>
        <n-button text type="primary" size="small" @click="router.push('/backups')">
          查看全部
          <template #icon><AppIcon name="arrow-right" :size="14" /></template>
        </n-button>
      </template>
      <n-data-table
        v-if="recent.length"
        :columns="recentColumns"
        :data="recent"
        :bordered="false"
        size="small"
        :scroll-x="620"
      />
      <EmptyState
        v-else
        icon="backups"
        text="还没有备份记录"
        description="先配置一个数据库连接，然后立即运行一次备份。"
        action-text="前往备份中心"
        @action="router.push('/backups')"
      />
    </n-card>
  </n-spin>
</template>

<style scoped>
.kpi-card {
  padding: 18px 20px;
}

.kpi-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.kpi-label {
  font-size: 13px;
  font-weight: 500;
  color: var(--text-muted);
}

.kpi-icon {
  width: 34px;
  height: 34px;
  border-radius: 9px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.kpi-icon.is-indigo { color: var(--accent); background: var(--accent-soft); }
.kpi-icon.is-emerald { color: var(--emerald); background: var(--emerald-soft); }
.kpi-icon.is-sky { color: var(--sky); background: var(--sky-soft); }
.kpi-icon.is-amber { color: var(--amber); background: var(--amber-soft); }

.kpi-value-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.kpi-value {
  font-size: 28px;
  font-weight: 700;
  line-height: 1.15;
  letter-spacing: -0.02em;
  color: var(--text-primary);
}

.kpi-sub {
  margin-top: 8px;
  font-size: 12.5px;
  color: var(--text-muted);
}

.text-rose {
  color: var(--rose);
  font-weight: 600;
}

.live-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--sky);
  background: var(--sky-soft);
}

:deep(.cell-conn) {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

:deep(.cell-conn-name) {
  font-weight: 500;
}

:deep(.muted-ts) {
  color: var(--text-muted);
  font-size: 12.5px;
}
</style>
