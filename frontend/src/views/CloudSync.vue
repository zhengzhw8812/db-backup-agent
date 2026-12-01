<script setup lang="ts">
import { computed, h, onMounted, ref } from 'vue'
import {
  NButton,
  NCard,
  NDataTable,
  NForm,
  NFormItem,
  NGrid,
  NGridItem,
  NInput,
  NModal,
  NPopconfirm,
  NRadioButton,
  NRadioGroup,
  NSelect,
  NSpace,
  NSwitch,
  NTag,
  NText,
  useMessage,
  type DataTableColumns,
} from 'naive-ui'
import PageHeader from '../components/PageHeader.vue'
import EmptyState from '../components/EmptyState.vue'
import AppIcon from '../components/AppIcon.vue'
import { useBreakpoint } from '../composables/useBreakpoint'
import { relativeTime } from '../composables/useRelativeTime'
import { fmtBytes } from '../utils/format'
import * as cloudApi from '../api/cloud'
import type { CloudDestination, SyncTarget } from '../api/cloud'
import * as connApi from '../api/connections'
import type { Connection } from '../api/connections'
import * as bkApi from '../api/backups'
import type { BackupFile } from '../api/backups'

const { isMobile } = useBreakpoint()
const msg = useMessage()

const dests = ref<CloudDestination[]>([])
const targets = ref<SyncTarget[]>([])
const conns = ref<Connection[]>([])
const backups = ref<BackupFile[]>([])

const loading = ref(false)
const showDest = ref(false)
const showTarget = ref(false)
const editingDest = ref<CloudDestination | null>(null)
const savingDest = ref(false)
const savingTarget = ref(false)
const draftTesting = ref(false)
const testingId = ref<number | null>(null)
const syncing = ref(false)

const selConn = ref<number | null>(null)
const selDest = ref<number | null>(null)
const selBackup = ref<number | null>(null)

const emptyDestForm = () => ({
  name: '',
  provider: 's3',
  endpoint: '',
  region: '',
  bucket: '',
  access_key: '',
  secret: '',
  prefix: '',
  secure: false,
  enabled: true,
  mount: { server: '', export: '', version: 'nfs4', share: '', domain: '', username: '' },
  mount_password: '',
})
const destForm = ref(emptyDestForm())

const providerLabels: Record<string, string> = {
  s3: 'S3 / MinIO',
  nfs: 'NFS 共享',
  smb: 'SMB / CIFS',
}

const modalTitle = computed(() => {
  const action = editingDest.value ? '编辑存储目标' : '添加存储目标'
  return `${action}（${providerLabels[destForm.value.provider] || destForm.value.provider}）`
})

const connOptions = computed(() =>
  conns.value.map((c) => ({ label: `${c.name} (${c.type})`, value: c.id })),
)

const backupOptions = computed(() =>
  backups.value
    .filter((x) => x.status === 'success' && x.file_path)
    .map((x) => ({
      label: `#${x.id} · ${connName(x.connection_id)} · ${x.db_name || (x.db_names ? '多库集合' : '全部')} · ${relativeTime(x.started_at)} · ${fmtBytes(x.size, '—')}`,
      value: x.id,
    })),
)

const destOptions = computed(() =>
  dests.value.map((d) => ({ label: `${d.name} (${providerLabels[d.provider] || d.provider})`, value: d.id })),
)

function connName(id: number) {
  return conns.value.find((c) => c.id === id)?.name ?? `#${id}`
}

function destName(id: number) {
  return dests.value.find((d) => d.id === id)?.name ?? `#${id}`
}

async function load() {
  loading.value = true
  try {
    const [d, t, c, b] = await Promise.all([
      cloudApi.listDestinations(),
      cloudApi.listTargets(),
      connApi.listConnections(),
      bkApi.listBackups({ limit: 100 }),
    ])
    dests.value = d.data
    targets.value = t.data
    conns.value = c.data
    backups.value = b.data
  } catch {
    msg.error('加载云存储配置失败')
  } finally {
    loading.value = false
  }
}

function openAddDest() {
  editingDest.value = null
  destForm.value = emptyDestForm()
  showDest.value = true
}

function openEditDest(d: CloudDestination) {
  editingDest.value = d
  let m: Record<string, any> = {}
  try {
    m = d.mount_config ? JSON.parse(d.mount_config) : {}
  } catch {
    m = {}
  }
  destForm.value = {
    ...emptyDestForm(),
    name: d.name,
    provider: d.provider,
    endpoint: d.endpoint,
    region: d.region || '',
    bucket: d.bucket,
    prefix: d.prefix || '',
    secure: d.secure,
    enabled: d.enabled,
    mount: {
      server: m.server || '',
      export: m.export || '',
      version: m.version || 'nfs4',
      share: m.share || '',
      domain: m.domain || '',
      username: m.username || '',
    },
  }
  showDest.value = true
}

function buildDestPayload() {
  const f = destForm.value
  const base: Record<string, unknown> = {
    name: f.name,
    provider: f.provider,
    prefix: f.prefix,
    enabled: f.enabled,
  }
  if (f.provider === 's3') {
    return {
      ...base,
      endpoint: f.endpoint,
      region: f.region || null,
      bucket: f.bucket,
      access_key: f.access_key,
      secret: f.secret,
      secure: f.secure,
    }
  }
  const m = f.mount
  const mount =
    f.provider === 'nfs'
      ? { server: m.server, export: m.export, version: m.version }
      : { server: m.server, share: m.share, domain: m.domain || null, username: m.username || null }
  return {
    ...base,
    endpoint: '',
    bucket: '',
    access_key: '',
    secret: '',
    mount,
    mount_password: f.mount_password || null,
  }
}

async function testDraftDest() {
  draftTesting.value = true
  try {
    // 编辑态且未重新填密钥时，直接测试已落库凭据
    if (editingDest.value && !destForm.value.access_key && !destForm.value.secret) {
      await cloudApi.testDestination(editingDest.value.id)
    } else {
      await cloudApi.testDestinationDraft(buildDestPayload())
    }
    msg.success('连接测试成功，存储桶可读写')
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '连接测试失败')
  } finally {
    draftTesting.value = false
  }
}

async function saveDest() {
  if (!destForm.value.name.trim()) {
    msg.warning('请输入目标名称')
    return
  }
  savingDest.value = true
  try {
    const payload = buildDestPayload()
    if (editingDest.value) {
      const { data } = await cloudApi.updateDestination(editingDest.value.id, payload)
      if (data.warning) msg.warning(data.warning)
      else msg.success('存储目标已更新')
    } else {
      await cloudApi.createDestination(payload)
      msg.success('已添加存储目标')
    }
    showDest.value = false
    await load()
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '保存失败')
  } finally {
    savingDest.value = false
  }
}

async function testDest(id: number) {
  testingId.value = id
  try {
    await cloudApi.testDestination(id)
    msg.success('连接/读写探针测试通过')
    await load()
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '测试失败')
  } finally {
    testingId.value = null
  }
}

async function delDest(id: number) {
  try {
    await cloudApi.deleteDestination(id)
    msg.success('已删除')
    await load()
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '删除失败')
  }
}

async function saveTarget() {
  if (selConn.value == null || selDest.value == null) {
    msg.warning('请选择连接和存储目标')
    return
  }
  savingTarget.value = true
  try {
    await cloudApi.createTarget({
      connection_id: selConn.value,
      cloud_destination_id: selDest.value,
      enabled: true,
    })
    msg.success('同步规则已添加')
    showTarget.value = false
    await load()
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '添加失败')
  } finally {
    savingTarget.value = false
  }
}

async function delTarget(id: number) {
  try {
    await cloudApi.deleteTarget(id)
    msg.success('已删除')
    await load()
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '删除失败')
  }
}

async function syncNow() {
  if (selBackup.value == null) {
    msg.warning('请先选择一份成功的备份')
    return
  }
  syncing.value = true
  try {
    await cloudApi.syncRun(selBackup.value)
    msg.success('同步任务已入队，可在系统日志查看结果')
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '入队失败')
  } finally {
    syncing.value = false
  }
}

function destEndpointText(r: CloudDestination) {
  if (r.provider === 's3') return `${r.endpoint} / ${r.bucket}`
  try {
    const m = r.mount_config ? JSON.parse(r.mount_config) : {}
    return r.provider === 'nfs' ? `${m.server || ''}:${m.export || ''}` : `//${m.server || ''}/${m.share || ''}`
  } catch {
    return '—'
  }
}

function statusMeta(r: CloudDestination) {
  if (!r.enabled) return { type: 'default' as const, label: '已禁用' }
  if (r.provider === 's3') return { type: 'success' as const, label: '已启用' }
  return r.mounted
    ? { type: 'success' as const, label: '已挂载' }
    : { type: 'warning' as const, label: '未挂载' }
}

const destCols: DataTableColumns<CloudDestination> = [
  { title: '名称', key: 'name', render: (r) => h('span', { style: 'font-weight:600' }, r.name) },
  {
    title: '类型',
    key: 'provider',
    width: 120,
    render: (r) => h(NTag, { size: 'small', bordered: false }, { default: () => providerLabels[r.provider] || r.provider }),
  },
  {
    title: '目标位置',
    key: 'endpoint',
    ellipsis: { tooltip: true },
    render: (r) => h('span', { class: 'mono', style: 'font-size:12.5px' }, destEndpointText(r)),
  },
  { title: '前缀', key: 'prefix', render: (r) => h('span', { class: 'mono' }, r.prefix || '—') },
  {
    title: '状态',
    key: 'enabled',
    width: 100,
    render: (r) => {
      const m = statusMeta(r)
      return h(NTag, { type: m.type, size: 'small', bordered: false, round: true }, { default: () => m.label })
    },
  },
  {
    title: '操作',
    key: 'actions',
    width: 210,
    render: (r) =>
      h(NSpace, { size: 'small' }, {
        default: () => [
          h(NButton, { size: 'small', loading: testingId.value === r.id, onClick: () => testDest(r.id) }, { default: () => '测试' }),
          h(NButton, { size: 'small', onClick: () => openEditDest(r) }, { default: () => '编辑' }),
          h(
            NPopconfirm,
            { onPositiveClick: () => delDest(r.id) },
            {
              trigger: () => h(NButton, { size: 'small', type: 'error', ghost: true }, { default: () => '删除' }),
              default: () => `确认删除目标「${r.name}」?`,
            },
          ),
        ],
      }),
  },
]

const targetCols: DataTableColumns<SyncTarget> = [
  { title: '数据库连接', key: 'connection_id', render: (r) => h('span', { style: 'font-weight:500' }, connName(r.connection_id)) },
  { title: '同步至目标', key: 'cloud_destination_id', render: (r) => destName(r.cloud_destination_id) },
  {
    title: '状态',
    key: 'enabled',
    width: 90,
    render: (r) =>
      h(NTag, { type: r.enabled ? 'success' : 'default', size: 'small', bordered: false, round: true }, { default: () => (r.enabled ? '已启用' : '已禁用') }),
  },
  {
    title: '操作',
    key: 'actions',
    width: 100,
    render: (r) =>
      h(
        NPopconfirm,
        { onPositiveClick: () => delTarget(r.id) },
        {
          trigger: () => h(NButton, { size: 'small', type: 'error', ghost: true }, { default: () => '删除' }),
          default: () => '确认删除该同步规则?',
        },
      ),
  },
]

onMounted(load)
</script>

<template>
  <PageHeader title="云端同步" description="配置 S3 / MinIO / NFS / SMB 存储目标及自动同步规则">
    <n-button quaternary @click="load">
      <template #icon><AppIcon name="refresh" :size="16" /></template>
      刷新
    </n-button>
  </PageHeader>

  <n-space vertical :size="16">
    <!-- Destinations -->
    <n-card title="远程存储目标">
      <template #header-extra>
        <n-button type="primary" size="small" @click="openAddDest">
          <template #icon><AppIcon name="plus" :size="15" /></template>
          添加目标
        </n-button>
      </template>

      <template v-if="!isMobile">
        <n-data-table
          v-if="dests.length"
          :columns="destCols"
          :data="dests"
          :loading="loading"
          :bordered="false"
          size="small"
          striped
          :scroll-x="740"
        />
        <EmptyState
          v-else-if="!loading"
          icon="cloud"
          text="还没有配置远程存储目标"
          description="支持 S3 / MinIO / Cloudflare R2 / Backblaze B2 以及 NFS / SMB 网络共享。"
          action-text="添加存储目标"
          @action="openAddDest"
        />
      </template>

      <template v-else>
        <div v-if="dests.length" class="mcard-list">
          <div v-for="d in dests" :key="d.id" class="mcard">
            <div class="mcard-head">
              <span>{{ d.name }}</span>
              <n-tag :type="statusMeta(d).type" size="small" :bordered="false" round>{{ statusMeta(d).label }}</n-tag>
            </div>
            <div class="mrow"><span class="mlabel">类型</span><span class="mval">{{ providerLabels[d.provider] || d.provider }}</span></div>
            <div class="mrow"><span class="mlabel">位置</span><span class="mval mono">{{ destEndpointText(d) }}</span></div>
            <div class="mrow"><span class="mlabel">前缀</span><span class="mval mono">{{ d.prefix || '—' }}</span></div>
            <div class="mactions">
              <n-button size="small" :loading="testingId === d.id" @click="testDest(d.id)">测试</n-button>
              <n-button size="small" @click="openEditDest(d)">编辑</n-button>
              <n-popconfirm @positive-click="delDest(d.id)">
                <template #trigger><n-button size="small" type="error" ghost>删除</n-button></template>
                确认删除?
              </n-popconfirm>
            </div>
          </div>
        </div>
        <EmptyState v-else-if="!loading" icon="cloud" text="还没有远程存储目标" action-text="添加存储目标" @action="openAddDest" />
      </template>
    </n-card>

    <!-- Sync Rules -->
    <n-card title="自动同步规则">
      <template #header-extra>
        <n-button size="small" type="primary" ghost :disabled="!dests.length || !conns.length" @click="showTarget = true">
          <template #icon><AppIcon name="plus" :size="15" /></template>
          绑定连接
        </n-button>
      </template>

      <template v-if="!isMobile">
        <n-data-table
          v-if="targets.length"
          :columns="targetCols"
          :data="targets"
          :bordered="false"
          size="small"
          striped
          :scroll-x="540"
        />
        <EmptyState
          v-else
          icon="arrow-right"
          text="还没有同步规则"
          description="将数据库连接绑定到远程目标后，每次备份成功会自动上传归档。"
          :action-text="dests.length && conns.length ? '添加同步规则' : undefined"
          @action="showTarget = true"
        />
      </template>

      <template v-else>
        <div v-if="targets.length" class="mcard-list">
          <div v-for="t in targets" :key="t.id" class="mcard">
            <div class="mcard-head">
              <span>{{ connName(t.connection_id) }} → {{ destName(t.cloud_destination_id) }}</span>
              <n-tag :type="t.enabled ? 'success' : 'default'" size="small" :bordered="false" round>
                {{ t.enabled ? '已启用' : '已禁用' }}
              </n-tag>
            </div>
            <div class="mactions">
              <n-popconfirm @positive-click="delTarget(t.id)">
                <template #trigger><n-button size="small" type="error" ghost>删除规则</n-button></template>
                确认删除?
              </n-popconfirm>
            </div>
          </div>
        </div>
        <EmptyState v-else icon="arrow-right" text="还没有同步规则" />
      </template>
    </n-card>

    <!-- Manual Sync -->
    <n-card title="手动补传同步">
      <div class="ops-toolbar" style="margin-bottom: 0">
        <div class="ops-toolbar-group" style="flex: 1">
          <n-select
            v-model:value="selBackup"
            :options="backupOptions"
            placeholder="选择一份成功的本地备份"
            style="width: min(440px, 100%)"
            filterable
          />
          <n-button type="primary" :loading="syncing" :disabled="!targets.length" @click="syncNow">
            <template #icon><AppIcon name="upload" :size="15" /></template>
            立即同步
          </n-button>
        </div>
        <n-text depth="3" style="font-size: 12.5px">将按上方绑定的同步规则上传至所有已启用的目标。</n-text>
      </div>
    </n-card>
  </n-space>

  <!-- Destination Modal -->
  <n-modal v-model:show="showDest" preset="card" class="ops-modal-wide" :title="modalTitle" :mask-closable="false">
    <n-form label-placement="top">
      <n-form-item label="存储协议类型">
        <n-radio-group v-model:value="destForm.provider" :disabled="!!editingDest">
          <n-radio-button value="s3">S3 / MinIO</n-radio-button>
          <n-radio-button value="nfs">NFS 共享</n-radio-button>
          <n-radio-button value="smb">SMB / CIFS</n-radio-button>
        </n-radio-group>
      </n-form-item>

      <n-grid cols="1 s:2" responsive="screen" :x-gap="12">
        <n-grid-item>
          <n-form-item label="目标名称">
            <n-input v-model:value="destForm.name" placeholder="例如：阿里云 OSS / 家庭 NAS" />
          </n-form-item>
        </n-grid-item>
        <n-grid-item>
          <n-form-item label="目录前缀（可选）">
            <n-input v-model:value="destForm.prefix" placeholder="例如：prod/db-backups" />
          </n-form-item>
        </n-grid-item>
      </n-grid>

      <template v-if="destForm.provider === 's3'">
        <n-grid cols="1 s:2" responsive="screen" :x-gap="12">
          <n-grid-item>
            <n-form-item label="Endpoint（host:port，不带 http://）">
              <n-input v-model:value="destForm.endpoint" placeholder="minio:9000 或 s3.amazonaws.com" />
            </n-form-item>
          </n-grid-item>
          <n-grid-item>
            <n-form-item label="Bucket 名称">
              <n-input v-model:value="destForm.bucket" placeholder="db-backups" />
            </n-form-item>
          </n-grid-item>
        </n-grid>
        <n-grid cols="1 s:2" responsive="screen" :x-gap="12">
          <n-grid-item>
            <n-form-item :label="editingDest ? 'Access Key（留空不改）' : 'Access Key'">
              <n-input v-model:value="destForm.access_key" :placeholder="editingDest ? '留空保持不变' : '请输入 Access Key'" />
            </n-form-item>
          </n-grid-item>
          <n-grid-item>
            <n-form-item :label="editingDest ? 'Secret Key（留空不改）' : 'Secret Key'">
              <n-input
                v-model:value="destForm.secret"
                type="password"
                show-password-on="click"
                :placeholder="editingDest ? '留空保持不变' : '请输入 Secret Key'"
              />
            </n-form-item>
          </n-grid-item>
        </n-grid>
        <n-grid cols="1 s:3" responsive="screen" :x-gap="12">
          <n-grid-item>
            <n-form-item label="Region（可选）">
              <n-input v-model:value="destForm.region" placeholder="us-east-1" />
            </n-form-item>
          </n-grid-item>
          <n-grid-item>
            <n-form-item label="启用 HTTPS">
              <n-switch v-model:value="destForm.secure" />
            </n-form-item>
          </n-grid-item>
          <n-grid-item>
            <n-form-item label="启用目标">
              <n-switch v-model:value="destForm.enabled" />
            </n-form-item>
          </n-grid-item>
        </n-grid>
      </template>

      <template v-else-if="destForm.provider === 'nfs'">
        <n-grid cols="1 s:2" responsive="screen" :x-gap="12">
          <n-grid-item>
            <n-form-item label="NFS 服务器地址">
              <n-input v-model:value="destForm.mount.server" placeholder="192.168.1.10" />
            </n-form-item>
          </n-grid-item>
          <n-grid-item>
            <n-form-item label="导出路径（Export）">
              <n-input v-model:value="destForm.mount.export" placeholder="/volume1/backups" />
            </n-form-item>
          </n-grid-item>
        </n-grid>
        <n-grid cols="1 s:2" responsive="screen" :x-gap="12">
          <n-grid-item>
            <n-form-item label="NFS 协议版本">
              <n-radio-group v-model:value="destForm.mount.version">
                <n-radio-button value="nfs4">NFSv4.1</n-radio-button>
                <n-radio-button value="nfs3">NFSv3</n-radio-button>
              </n-radio-group>
            </n-form-item>
          </n-grid-item>
          <n-grid-item>
            <n-form-item label="启用目标">
              <n-switch v-model:value="destForm.enabled" />
            </n-form-item>
          </n-grid-item>
        </n-grid>
        <n-text depth="3" style="font-size: 12px; display: block; margin-bottom: 12px">
          NFS 挂载需容器启用 SYS_ADMIN 权限，保存后将立即执行挂载验证。
        </n-text>
      </template>

      <template v-else>
        <n-grid cols="1 s:2" responsive="screen" :x-gap="12">
          <n-grid-item>
            <n-form-item label="SMB 服务器地址">
              <n-input v-model:value="destForm.mount.server" placeholder="192.168.1.10" />
            </n-form-item>
          </n-grid-item>
          <n-grid-item>
            <n-form-item label="共享名（Share）">
              <n-input v-model:value="destForm.mount.share" placeholder="backups" />
            </n-form-item>
          </n-grid-item>
        </n-grid>
        <n-grid cols="1 s:2" responsive="screen" :x-gap="12">
          <n-grid-item>
            <n-form-item label="用户名（可选）">
              <n-input v-model:value="destForm.mount.username" placeholder="留空按 guest 挂载" />
            </n-form-item>
          </n-grid-item>
          <n-grid-item>
            <n-form-item :label="editingDest ? '密码（留空不改）' : '密码（可选）'">
              <n-input
                v-model:value="destForm.mount_password"
                type="password"
                show-password-on="click"
                :placeholder="editingDest ? '留空保持不变' : '请输入共享密码'"
              />
            </n-form-item>
          </n-grid-item>
        </n-grid>
        <n-grid cols="1 s:2" responsive="screen" :x-gap="12">
          <n-grid-item>
            <n-form-item label="工作组 / 域（可选）">
              <n-input v-model:value="destForm.mount.domain" placeholder="WORKGROUP" />
            </n-form-item>
          </n-grid-item>
          <n-grid-item>
            <n-form-item label="启用目标">
              <n-switch v-model:value="destForm.enabled" />
            </n-form-item>
          </n-grid-item>
        </n-grid>
      </template>

      <n-space justify="end" style="margin-top: 8px">
        <n-button
          v-if="destForm.provider === 's3'"
          :loading="draftTesting"
          @click="testDraftDest"
        >
          测试连接
        </n-button>
        <n-button @click="showDest = false">取消</n-button>
        <n-button type="primary" :loading="savingDest" @click="saveDest">保存</n-button>
      </n-space>
    </n-form>
  </n-modal>

  <!-- Sync Target Modal -->
  <n-modal v-model:show="showTarget" preset="card" class="ops-modal" title="绑定自动同步规则" :mask-closable="false">
    <n-form label-placement="top">
      <n-form-item label="数据库连接">
        <n-select v-model:value="selConn" :options="connOptions" placeholder="选择连接" filterable />
      </n-form-item>
      <n-form-item label="远程存储目标">
        <n-select v-model:value="selDest" :options="destOptions" placeholder="选择目标" filterable />
      </n-form-item>
      <n-space justify="end" style="margin-top: 8px">
        <n-button @click="showTarget = false">取消</n-button>
        <n-button type="primary" :loading="savingTarget" @click="saveTarget">保存</n-button>
      </n-space>
    </n-form>
  </n-modal>
</template>
