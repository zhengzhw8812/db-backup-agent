<script setup lang="ts">
import { computed, h, onMounted, onUnmounted, ref, watch } from 'vue'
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
  NText,
  useMessage,
  type DataTableColumns,
} from 'naive-ui'
import PageHeader from '../components/PageHeader.vue'
import EmptyState from '../components/EmptyState.vue'
import DbTypeTag from '../components/DbTypeTag.vue'
import AppIcon from '../components/AppIcon.vue'
import { useBreakpoint } from '../composables/useBreakpoint'
import { DB_DEFAULT_PORT } from '../utils/dbicons'
import * as api from '../api/connections'
import type { Connection } from '../api/connections'

const { isMobile } = useBreakpoint()
const msg = useMessage()

const data = ref<Connection[]>([])
const loading = ref(false)
const saving = ref(false)
const testingId = ref<number | null>(null)
const show = ref(false)
const editing = ref<Connection | null>(null)
const form = ref<any>({})

const keyword = ref('')
const typeFilter = ref('')

const dbOptions = ref<{ label: string; value: string }[]>([])
const loadingDbs = ref(false)
let detectTimer: number | undefined

function clearDetectTimer() {
  if (detectTimer) {
    window.clearTimeout(detectTimer)
    detectTimer = undefined
  }
}

watch(show, (open) => {
  if (!open) clearDetectTimer()
})

const typeOptions = [
  { label: 'PostgreSQL', value: 'pg' },
  { label: 'MySQL', value: 'mysql' },
  { label: 'MongoDB', value: 'mongo' },
  { label: 'Redis', value: 'redis' },
  { label: 'SQLite', value: 'sqlite' },
]

const filterTypeOptions = [{ label: '全部类型', value: '' }, ...typeOptions]

function onTypeChange(newType: string) {
  form.value.type = newType
  clearDetectTimer()
  dbOptions.value = []
  if (!editing.value) {
    form.value.port = DB_DEFAULT_PORT[newType] ?? null
    form.value.db_names = []
    form.value.db_name = null
    if (newType === 'sqlite') {
      form.value.host = null
      form.value.username = null
      form.value.password = ''
    }
  }
}

async function fetchDbs() {
  loadingDbs.value = true
  try {
    let resp
    if (editing.value && !form.value.password) {
      resp = await api.listDatabasesForConnection(editing.value.id)
    } else {
      resp = await api.listDatabases({
        type: form.value.type,
        host: form.value.host,
        port: form.value.port,
        username: form.value.username,
        password: form.value.password,
        db_name: form.value.db_name,
      })
    }
    const list = resp.data.databases || []
    dbOptions.value = list.map((d: string) => ({ label: d, value: d }))
    form.value.db_names = [...list]
    if (!list.length) {
      msg.warning('该账号没有可备份的数据库(权限不足，或服务器上没有业务库)')
    } else {
      msg.success(`检测通过：可备份 ${list.length} 个数据库，已默认全选`)
    }
    return list.length > 0
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '权限检测失败，请检查主机/账号/密码')
    return false
  } finally {
    loadingDbs.value = false
  }
}

function selectAllDbs() {
  form.value.db_names = dbOptions.value.map((o) => o.value)
}

const canDetect = computed(
  () => !!form.value.host && !!form.value.username && (!!form.value.password || !!editing.value),
)

function tryAutoDetect() {
  const f = form.value
  if (!['pg', 'mysql', 'mongo'].includes(f.type)) return
  if (!f.host || !f.username || (!f.password && !editing.value)) return
  clearDetectTimer()
  detectTimer = window.setTimeout(() => {
    if (show.value) fetchDbs()
  }, 800)
}

async function load() {
  loading.value = true
  try {
    data.value = (await api.listConnections()).data
  } catch {
    msg.error('加载连接列表失败')
  } finally {
    loading.value = false
  }
}

function openAdd() {
  editing.value = null
  form.value = { type: 'pg', port: 5432, db_names: [] }
  dbOptions.value = []
  show.value = true
}

function openEdit(row: Connection) {
  editing.value = row
  const names = row.db_names ? [...row.db_names] : []
  form.value = {
    name: row.name,
    type: row.type,
    host: row.host,
    port: row.port,
    db_name: row.db_name,
    db_names: names,
    username: row.username,
    password: '',
  }
  dbOptions.value = names.map((d) => ({ label: d, value: d }))
  show.value = true
}

async function save() {
  if (!form.value.name?.trim()) {
    msg.warning('请输入连接名称')
    return
  }
  saving.value = true
  try {
    if (editing.value) await api.updateConnection(editing.value.id, form.value)
    else await api.createConnection(form.value)
    msg.success('连接已保存')
    show.value = false
    await load()
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '保存失败')
  } finally {
    saving.value = false
  }
}

async function testConn(row: Connection) {
  testingId.value = row.id
  try {
    await api.testConnection(row.id)
    msg.success(`「${row.name}」连接正常`)
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '连接测试失败')
  } finally {
    testingId.value = null
  }
}

async function remove(id: number) {
  try {
    await api.deleteConnection(id)
    msg.success('已删除')
    await load()
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '删除失败')
  }
}

function dbScopeText(row: Connection) {
  if (row.db_names && row.db_names.length) return row.db_names.join(', ')
  if (row.db_name) return row.db_name
  return row.type === 'mysql' ? '全部库' : '—'
}

const filtered = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  return data.value.filter((c) => {
    if (typeFilter.value && c.type !== typeFilter.value) return false
    if (!kw) return true
    return (
      c.name.toLowerCase().includes(kw) ||
      (c.host || '').toLowerCase().includes(kw) ||
      dbScopeText(c).toLowerCase().includes(kw)
    )
  })
})

const columns: DataTableColumns<Connection> = [
  { title: '名称', key: 'name', render: (r) => h('span', { style: 'font-weight:600' }, r.name) },
  { title: '类型', key: 'type', width: 130, render: (row) => h(DbTypeTag, { type: row.type }) },
  {
    title: '地址',
    key: 'host',
    render: (r) =>
      r.type === 'sqlite'
        ? h('span', { class: 'mono', style: 'font-size:12.5px' }, '本地文件')
        : h('span', { class: 'mono', style: 'font-size:12.5px' }, r.host ? `${r.host}${r.port ? ':' + r.port : ''}` : '—'),
  },
  {
    title: '数据库范围',
    key: 'db_names',
    ellipsis: { tooltip: true },
    render: (row) => h('span', { class: 'mono', style: 'font-size:12.5px' }, dbScopeText(row)),
  },
  { title: '用户', key: 'username', render: (r) => r.username || '—' },
  {
    title: '操作',
    key: 'actions',
    width: 220,
    render(row) {
      return h(NSpace, { size: 'small' }, {
        default: () => [
          h(
            NButton,
            { size: 'small', loading: testingId.value === row.id, onClick: () => testConn(row) },
            { default: () => '测试' },
          ),
          h(NButton, { size: 'small', onClick: () => openEdit(row) }, { default: () => '编辑' }),
          h(
            NPopconfirm,
            { onPositiveClick: () => remove(row.id) },
            {
              trigger: () => h(NButton, { size: 'small', type: 'error', ghost: true }, { default: () => '删除' }),
              default: () => `确认删除连接「${row.name}」? 关联备份文件与计划也会一并清理。`,
            },
          ),
        ],
      })
    },
  },
]

onMounted(load)
onUnmounted(clearDetectTimer)
</script>

<template>
  <PageHeader title="数据库连接" description="集中管理待备份与待恢复的数据库实例">
    <n-button quaternary @click="load">
      <template #icon><AppIcon name="refresh" :size="16" /></template>
      刷新
    </n-button>
    <n-button type="primary" @click="openAdd">
      <template #icon><AppIcon name="plus" :size="16" /></template>
      新增连接
    </n-button>
  </PageHeader>

  <n-card>
    <div class="ops-toolbar">
      <div class="ops-toolbar-group">
        <n-input
          v-model:value="keyword"
          placeholder="搜索连接名、主机或库名…"
          clearable
          style="width: 240px; max-width: 100%"
        >
          <template #prefix><AppIcon name="search" :size="15" /></template>
        </n-input>
        <n-select
          v-model:value="typeFilter"
          :options="filterTypeOptions"
          style="width: 140px"
        />
      </div>
      <n-text depth="3" class="tabular" style="font-size: 12.5px">
        共 {{ filtered.length }} 个连接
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
        :scroll-x="720"
      />
      <EmptyState
        v-else-if="!loading && !data.length"
        icon="connections"
        text="还没有数据库连接"
        description="添加 PostgreSQL、MySQL、MongoDB、Redis 或 SQLite 连接以开始备份。"
        action-text="新增连接"
        @action="openAdd"
      />
      <EmptyState v-else-if="!loading" icon="search" text="没有匹配的数据库连接" />
    </template>

    <template v-else>
      <div v-if="filtered.length" class="mcard-list">
        <div v-for="c in filtered" :key="c.id" class="mcard">
          <div class="mcard-head">
            <span>{{ c.name }}</span>
            <DbTypeTag :type="c.type" />
          </div>
          <div v-if="c.type !== 'sqlite'" class="mrow">
            <span class="mlabel">地址</span>
            <span class="mval mono">{{ c.host || '—' }}{{ c.port ? ':' + c.port : '' }}</span>
          </div>
          <div class="mrow">
            <span class="mlabel">数据库</span>
            <span class="mval mono">{{ dbScopeText(c) }}</span>
          </div>
          <div v-if="c.type !== 'sqlite'" class="mrow">
            <span class="mlabel">用户</span>
            <span class="mval">{{ c.username || '—' }}</span>
          </div>
          <div class="mactions">
            <n-button size="small" :loading="testingId === c.id" @click="testConn(c)">测试</n-button>
            <n-button size="small" @click="openEdit(c)">编辑</n-button>
            <n-popconfirm @positive-click="remove(c.id)">
              <template #trigger><n-button size="small" type="error" ghost>删除</n-button></template>
              确认删除该连接?
            </n-popconfirm>
          </div>
        </div>
      </div>
      <EmptyState
        v-else-if="!loading && !data.length"
        icon="connections"
        text="还没有数据库连接"
        action-text="新增连接"
        @action="openAdd"
      />
      <EmptyState v-else-if="!loading" icon="search" text="没有匹配的数据库连接" />
    </template>
  </n-card>

  <n-modal
    v-model:show="show"
    preset="card"
    class="ops-modal"
    :title="editing ? '编辑连接' : '新增连接'"
    :mask-closable="false"
  >
    <n-form label-placement="top">
      <n-grid cols="1 s:2" responsive="screen" :x-gap="12">
        <n-grid-item>
          <n-form-item label="连接名称">
            <n-input v-model:value="form.name" placeholder="例如：生产主库" />
          </n-form-item>
        </n-grid-item>
        <n-grid-item>
          <n-form-item label="数据库类型">
            <n-select
              :value="form.type"
              :options="typeOptions"
              @update:value="onTypeChange"
            />
          </n-form-item>
        </n-grid-item>
      </n-grid>

      <template v-if="form.type !== 'sqlite'">
        <n-grid cols="1 s:3" responsive="screen" :x-gap="12">
          <n-grid-item span="1 s:2">
            <n-form-item label="主机地址">
              <n-input v-model:value="form.host" placeholder="127.0.0.1" @blur="tryAutoDetect" />
            </n-form-item>
          </n-grid-item>
          <n-grid-item>
            <n-form-item label="端口">
              <n-input-number v-model:value="form.port" :min="1" :max="65535" style="width: 100%" />
            </n-form-item>
          </n-grid-item>
        </n-grid>

        <n-grid cols="1 s:2" responsive="screen" :x-gap="12">
          <n-grid-item>
            <n-form-item label="用户名">
              <n-input v-model:value="form.username" placeholder="数据库账号" @blur="tryAutoDetect" />
            </n-form-item>
          </n-grid-item>
          <n-grid-item>
            <n-form-item :label="editing ? '密码（留空不改）' : '密码'">
              <n-input
                v-model:value="form.password"
                type="password"
                show-password-on="click"
                :placeholder="editing ? '留空表示不修改' : '请输入密码'"
                @blur="tryAutoDetect"
              />
            </n-form-item>
          </n-grid-item>
        </n-grid>
      </template>

      <n-form-item :label="form.type === 'sqlite' ? 'SQLite 文件路径' : '备份数据库'">
        <template v-if="['pg', 'mysql', 'mongo'].includes(form.type)">
          <div style="width: 100%; display: flex; flex-direction: column; gap: 8px">
            <n-select
              v-model:value="form.db_names"
              multiple
              filterable
              :options="dbOptions"
              :loading="loadingDbs"
              placeholder="填完账号后点击检测权限并选择要备份的库"
            />
            <n-space size="small">
              <n-button size="small" :loading="loadingDbs" :disabled="!canDetect" @click="fetchDbs">
                检测可选库
              </n-button>
              <n-button size="small" :disabled="!dbOptions.length" @click="selectAllDbs">
                全选
              </n-button>
              <n-text v-if="form.type === 'mysql'" depth="3" style="font-size: 12px">
                不选任何库时将按全库模式导出
              </n-text>
            </n-space>
          </div>
        </template>
        <template v-else-if="form.type === 'sqlite'">
          <div style="width: 100%">
            <n-input v-model:value="form.db_name" placeholder="例如：app/mydata.db（需位于数据目录 data_dir 内）" />
            <n-text depth="3" style="font-size: 12px; display: block; margin-top: 4px">
              出于安全限制，仅允许访问 data_dir 内的文件（禁止 keys/ 与 sqlite/ 目录）。
            </n-text>
          </div>
        </template>
        <template v-else>
          <n-input v-model:value="form.db_name" placeholder="Redis 留空即可（整实例 RDB 快照）" />
        </template>
      </n-form-item>

      <n-space justify="end" style="margin-top: 8px">
        <n-button @click="show = false">取消</n-button>
        <n-button type="primary" :loading="saving" @click="save">保存</n-button>
      </n-space>
    </n-form>
  </n-modal>
</template>
