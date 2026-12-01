<script setup lang="ts">
// 备份计划 Tab:数据由壳页面传入;行内「立即执行」emit 给壳执行并跳转文件 Tab
import { computed, h, ref } from 'vue'
import {
  NButton,
  NCard,
  NDataTable,
  NForm,
  NFormItem,
  NGrid,
  NGridItem,
  NInput,
  NInputNumber,
  NModal,
  NPopconfirm,
  NSelect,
  NSpace,
  NSwitch,
  NTag,
  useMessage,
  type DataTableColumns,
} from 'naive-ui'
import { useBreakpoint } from '../../composables/useBreakpoint'
import { fullTime, parseTs } from '../../composables/useRelativeTime'
import type { Schedule } from '../../api/schedules'
import type { Connection } from '../../api/connections'
import * as schedApi from '../../api/schedules'
import EmptyState from '../EmptyState.vue'
import AppIcon from '../AppIcon.vue'

const { isMobile } = useBreakpoint()
const msg = useMessage()
const props = defineProps<{ schedules: Schedule[]; conns: Connection[] }>()
const emit = defineEmits<{
  (e: 'refresh'): void
  (e: 'run-now', connectionId: number): void
}>()

const show = ref(false)
const saving = ref(false)
const editing = ref<Schedule | null>(null)
const form = ref<any>({})

const connOptions = computed(() =>
  props.conns.map((c) => ({ label: `${c.name} (${c.type})`, value: c.id })),
)

function connLabel(id: number) {
  return props.conns.find((x) => x.id === id)?.name ?? `#${id}`
}

function openAdd() {
  editing.value = null
  form.value = { connection_id: props.conns[0]?.id ?? null, cron_expr: '0 2 * * *', enabled: true, retention_days: 7 }
  show.value = true
}

function openEdit(row: Schedule) {
  editing.value = row
  form.value = {
    connection_id: row.connection_id,
    cron_expr: row.cron_expr,
    enabled: row.enabled,
    retention_days: row.retention_days,
  }
  show.value = true
}

async function save() {
  if (!editing.value && form.value.connection_id == null) {
    msg.warning('请选择数据库连接')
    return
  }
  if (!form.value.cron_expr?.trim()) {
    msg.warning('请输入 Cron 表达式')
    return
  }
  saving.value = true
  try {
    if (editing.value) await schedApi.updateSchedule(editing.value.id, form.value)
    else await schedApi.createSchedule(form.value)
    msg.success('计划已保存')
    show.value = false
    emit('refresh')
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '保存失败')
  } finally {
    saving.value = false
  }
}

async function toggle(row: Schedule, val: boolean) {
  try {
    await schedApi.updateSchedule(row.id, { enabled: val })
    emit('refresh')
  } catch {
    msg.error('更新状态失败')
  }
}

async function remove(id: number) {
  try {
    await schedApi.deleteSchedule(id)
    msg.success('已删除')
    emit('refresh')
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '删除失败')
  }
}

const columns: DataTableColumns<Schedule> = [
  { title: '连接', key: 'connection_id', render: (r) => h('span', { style: 'font-weight:500' }, connLabel(r.connection_id)) },
  {
    title: 'Cron 表达式',
    key: 'cron_expr',
    render: (r) => h(NTag, { size: 'small', bordered: false, class: 'mono' }, { default: () => r.cron_expr }),
  },
  { title: '保留天数', key: 'retention_days', render: (r) => h('span', { class: 'mono' }, `${r.retention_days} 天`) },
  {
    title: '下次运行',
    key: 'next_run_at',
    render: (r) =>
      r.next_run_at
        ? h('span', { title: fullTime(r.next_run_at), class: 'mono', style: 'font-size:12.5px' }, parseTs(r.next_run_at).toLocaleString('zh-CN'))
        : '—',
  },
  {
    title: '启用',
    key: 'enabled',
    width: 80,
    render: (r) => h(NSwitch, { value: r.enabled, size: 'small', 'onUpdate:value': (v: boolean) => toggle(r, v) }),
  },
  {
    title: '操作',
    key: 'actions',
    width: 220,
    render: (r) =>
      h(NSpace, { size: 'small' }, {
        default: () => [
          h(
            NPopconfirm,
            { onPositiveClick: () => emit('run-now', r.connection_id) },
            {
              trigger: () => h(NButton, { size: 'small', type: 'primary', ghost: true }, { default: () => '立即执行' }),
              default: () => `立即按该计划备份一次(${connLabel(r.connection_id)})?`,
            },
          ),
          h(NButton, { size: 'small', onClick: () => openEdit(r) }, { default: () => '编辑' }),
          h(
            NPopconfirm,
            { onPositiveClick: () => remove(r.id) },
            {
              trigger: () => h(NButton, { size: 'small', type: 'error', ghost: true }, { default: () => '删除' }),
              default: () => '确认删除该计划?',
            },
          ),
        ],
      }),
  },
]
</script>

<template>
  <n-card title="定时备份计划">
    <template #header-extra>
      <n-button type="primary" size="small" @click="openAdd">
        <template #icon><AppIcon name="plus" :size="15" /></template>
        新增计划
      </n-button>
    </template>

    <template v-if="!isMobile">
      <n-data-table
        v-if="schedules.length"
        :columns="columns"
        :data="schedules"
        :bordered="false"
        size="small"
        striped
        :scroll-x="720"
      />
      <EmptyState
        v-else
        icon="clock"
        text="还没有备份计划"
        description="创建 Cron 定时任务后，系统会自动备份并按保留天数清理过期归档。"
        action-text="新增计划"
        @action="openAdd"
      />
    </template>

    <template v-else>
      <div v-if="schedules.length" class="mcard-list">
        <div v-for="s in schedules" :key="s.id" class="mcard">
          <div class="mcard-head">
            <span>{{ connLabel(s.connection_id) }}</span>
            <n-switch :value="s.enabled" size="small" @update:value="(v: boolean) => toggle(s, v)" />
          </div>
          <div class="mrow"><span class="mlabel">Cron</span><n-tag size="small" :bordered="false" class="mono">{{ s.cron_expr }}</n-tag></div>
          <div class="mrow"><span class="mlabel">保留天数</span><span class="mval mono">{{ s.retention_days }} 天</span></div>
          <div class="mrow"><span class="mlabel">下次运行</span><span class="mval mono">{{ s.next_run_at ? parseTs(s.next_run_at).toLocaleString('zh-CN') : '—' }}</span></div>
          <div class="mactions">
            <n-popconfirm @positive-click="emit('run-now', s.connection_id)">
              <template #trigger><n-button size="small" type="primary" ghost>立即执行</n-button></template>
              立即按该计划备份一次({{ connLabel(s.connection_id) }})?
            </n-popconfirm>
            <n-button size="small" @click="openEdit(s)">编辑</n-button>
            <n-popconfirm @positive-click="remove(s.id)">
              <template #trigger><n-button size="small" type="error" ghost>删除</n-button></template>
              确认删除?
            </n-popconfirm>
          </div>
        </div>
      </div>
      <EmptyState v-else icon="clock" text="还没有备份计划" action-text="新增计划" @action="openAdd" />
    </template>
  </n-card>

  <n-modal
    v-model:show="show"
    preset="card"
    class="ops-modal"
    :title="editing ? '编辑备份计划' : '新增备份计划'"
    :mask-closable="false"
  >
    <n-form label-placement="top">
      <n-form-item label="数据库连接">
        <n-select
          v-model:value="form.connection_id"
          :options="connOptions"
          :disabled="!!editing"
          placeholder="选择数据库连接"
          filterable
        />
      </n-form-item>
      <n-form-item label="Cron 表达式（5 字段：分 时 日 月 周）">
        <n-input v-model:value="form.cron_expr" class="mono" placeholder="例：0 2 * * * (每天 02:00)" />
      </n-form-item>
      <n-grid cols="2" :x-gap="12">
        <n-grid-item>
          <n-form-item label="保留天数">
            <n-input-number v-model:value="form.retention_days" :min="1" style="width: 100%" />
          </n-form-item>
        </n-grid-item>
        <n-grid-item>
          <n-form-item label="启用状态">
            <n-switch v-model:value="form.enabled" />
          </n-form-item>
        </n-grid-item>
      </n-grid>
      <n-space justify="end" style="margin-top: 8px">
        <n-button @click="show = false">取消</n-button>
        <n-button type="primary" :loading="saving" @click="save">保存</n-button>
      </n-space>
    </n-form>
  </n-modal>
</template>
