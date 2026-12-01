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
  NInputNumber,
  NModal,
  NPopconfirm,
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
import { fmtBytes } from '../utils/format'
import * as setApi from '../api/settings'
import type { Channel, ChannelInput, ChannelType, NotificationGlobal } from '../api/settings'
import * as sbApi from '../api/self-backup'

const { isMobile } = useBreakpoint()
const msg = useMessage()

// ---------- 配置库 SQL 导入还原 ----------
const fileInputRef = ref<HTMLInputElement | null>(null)
const importFile = ref<File | null>(null)
const importing = ref(false)
const restoring = ref('')
const selfBacking = ref<'gz' | 'sql' | null>(null)

function triggerFilePick() {
  fileInputRef.value?.click()
}

function pickImport(e: Event) {
  const t = e.target as HTMLInputElement
  importFile.value = t.files?.[0] ?? null
}

function clearImportFile() {
  importFile.value = null
  if (fileInputRef.value) fileInputRef.value.value = ''
}

async function importSql() {
  if (!importFile.value) {
    msg.warning('请先选择 .sql 文件')
    return
  }
  importing.value = true
  const fd = new FormData()
  fd.append('file', importFile.value)
  try {
    await sbApi.importSql(fd)
    msg.success('已校验并暂存，重启容器后生效')
    clearImportFile()
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '导入失败')
  } finally {
    importing.value = false
  }
}

async function restoreListed(name: string) {
  restoring.value = name
  try {
    await sbApi.restoreListed(name)
    msg.success('已暂存，重启容器后生效')
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '还原失败')
  } finally {
    restoring.value = ''
  }
}

// ---------- 全局通知开关 ----------
const globalLoading = ref(false)
const globalLoaded = ref(false)
const g = ref<NotificationGlobal>({ notify_on_success: true, notify_on_failure: true, notify_watchdog: true })

async function loadGlobal() {
  try {
    g.value = (await setApi.getGlobalNotifications()).data
    globalLoaded.value = true
  } catch {
    msg.error('加载通知设置失败，请刷新重试')
  }
}

async function saveGlobal() {
  globalLoading.value = true
  try {
    g.value = (await setApi.putGlobalNotifications(g.value)).data
    msg.success('通知开关已保存')
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '保存失败')
  } finally {
    globalLoading.value = false
  }
}

// ---------- 通知渠道列表 ----------
const channels = ref<Channel[]>([])
const showChannel = ref(false)
const editingChannel = ref<Channel | null>(null)
const channelSaving = ref(false)
const testing = ref<number | null>(null)
const testingAll = ref(false)

const typeOptions: Array<{ label: string; value: ChannelType }> = [
  { label: '邮箱 (SMTP)', value: 'email' },
  { label: '企业微信', value: 'wechat' },
  { label: '飞书机器人', value: 'feishu' },
  { label: 'Server酱', value: 'serverchan' },
]
const typeLabel = (t: string) => typeOptions.find((o) => o.value === t)?.label ?? t

const cform = ref<{
  type: ChannelType
  name: string
  enabled: boolean
  config: {
    smtp_host?: string
    smtp_port?: number | null
    smtp_ssl?: boolean
    smtp_starttls?: boolean
    smtp_user?: string
    smtp_from?: string
    recipients?: string
    corp_id?: string
    agent_id?: string
  }
  secret: { password?: string; secret?: string; webhook?: string; sign?: string; sendkey?: string }
}>({ type: 'email', name: '', enabled: true, config: {}, secret: {} })

function onChannelTypeChange(newType: ChannelType) {
  cform.value.type = newType
  if (!editingChannel.value) {
    cform.value.config = newType === 'email' ? { smtp_ssl: true, smtp_starttls: false } : {}
    cform.value.secret = {}
  }
}

function openChannelAdd() {
  editingChannel.value = null
  cform.value = { type: 'email', name: '', enabled: true, config: { smtp_ssl: true, smtp_starttls: false }, secret: {} }
  showChannel.value = true
}

function openChannelEdit(row: Channel) {
  editingChannel.value = row
  cform.value = {
    type: row.type,
    name: row.name,
    enabled: row.enabled,
    config: { ...(row.config as typeof cform.value.config) },
    secret: {},
  }
  showChannel.value = true
}

async function saveChannel() {
  if (!cform.value.name.trim()) {
    msg.warning('请输入渠道名称')
    return
  }
  channelSaving.value = true
  try {
    const secretEmpty = !Object.values(cform.value.secret).some((v) => v && v.trim())
    const payload: ChannelInput = {
      type: cform.value.type,
      name: cform.value.name,
      enabled: cform.value.enabled,
      config: cform.value.config as Record<string, unknown>,
      secret: secretEmpty ? null : cform.value.secret,
    }
    if (editingChannel.value) await setApi.updateChannel(editingChannel.value.id, payload)
    else await setApi.createChannel(payload)
    msg.success('渠道已保存')
    showChannel.value = false
    await loadChannels()
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '保存失败')
  } finally {
    channelSaving.value = false
  }
}

async function toggleChannel(row: Channel, val: boolean) {
  try {
    await setApi.updateChannel(row.id, {
      type: row.type,
      name: row.name,
      enabled: val,
      config: row.config,
      secret: null,
    })
    await loadChannels()
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '更新失败')
  }
}

async function removeChannel(id: number) {
  try {
    await setApi.deleteChannel(id)
    msg.success('已删除')
    await loadChannels()
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '删除失败')
  }
}

async function testOne(row: Channel) {
  testing.value = row.id
  try {
    const { data } = await setApi.testChannel(row.id)
    if (data.ok) msg.success(`「${row.name}」测试消息已发出`)
    else msg.error(data.error || `「${row.name}」发送失败`)
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '测试失败')
  } finally {
    testing.value = null
  }
}

async function testAll() {
  testingAll.value = true
  try {
    const { data } = await setApi.testAllChannels()
    const okCount = data.filter((x) => x.ok).length
    const failCount = data.length - okCount
    if (!data.length) msg.info('没有启用的通知渠道')
    else if (failCount === 0) msg.success(`全部 ${okCount} 个渠道测试成功`)
    else msg.warning(`测试完成：${okCount} 个成功，${failCount} 个失败`)
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '批量测试失败')
  } finally {
    testingAll.value = false
  }
}

async function loadChannels() {
  try {
    channels.value = (await setApi.listChannels()).data
  } catch {
    msg.error('加载通知渠道失败')
  }
}

const channelColumns: DataTableColumns<Channel> = [
  {
    title: '类型',
    key: 'type',
    width: 140,
    render: (r) => h(NTag, { size: 'small', bordered: false }, { default: () => typeLabel(r.type) }),
  },
  { title: '名称', key: 'name', render: (r) => h('span', { style: 'font-weight:500' }, r.name) },
  {
    title: '启用',
    key: 'enabled',
    width: 85,
    render: (r) => h(NSwitch, { value: r.enabled, size: 'small', 'onUpdate:value': (v: boolean) => toggleChannel(r, v) }),
  },
  {
    title: '操作',
    key: 'actions',
    width: 220,
    render: (r) =>
      h(NSpace, { size: 'small' }, {
        default: () => [
          h(NButton, { size: 'small', loading: testing.value === r.id, onClick: () => testOne(r) }, { default: () => '测试' }),
          h(NButton, { size: 'small', onClick: () => openChannelEdit(r) }, { default: () => '编辑' }),
          h(
            NPopconfirm,
            { onPositiveClick: () => removeChannel(r.id) },
            {
              trigger: () => h(NButton, { size: 'small', type: 'error', ghost: true }, { default: () => '删除' }),
              default: () => `确认删除渠道「${r.name}」?`,
            },
          ),
        ],
      }),
  },
]

// ---------- 备份验证 ----------
const verifyAuto = ref(false)
const verifySaving = ref(false)

async function loadVerify() {
  try {
    const { data } = await setApi.getVerifySettings()
    verifyAuto.value = data.auto_enabled
  } catch {
    msg.error('加载验证设置失败')
  }
}

async function saveVerify() {
  verifySaving.value = true
  try {
    await setApi.putVerifySettings({ auto_enabled: verifyAuto.value })
    msg.success('验证策略已保存')
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '保存失败')
  } finally {
    verifySaving.value = false
  }
}

// ---------- 配置库自备份 ----------
const snaps = ref<Array<{ name: string; kind: 'gz' | 'sql'; size: number; created_at: string }>>([])

async function loadSnaps() {
  try {
    snaps.value = (await sbApi.listSelfBackups()).data
  } catch {
    /* 静默 */
  }
}

async function runSelfBackupNow(fmt: 'gz' | 'sql' = 'gz') {
  selfBacking.value = fmt
  try {
    const r = await sbApi.runSelfBackup(fmt)
    msg.success(`自备份完成：${r.data.name}`)
    await loadSnaps()
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '自备份失败')
  } finally {
    selfBacking.value = null
  }
}

async function removeSnap(name: string) {
  try {
    await sbApi.deleteSelfBackup(name)
    msg.success('快照已删除')
    await loadSnaps()
  } catch (e: any) {
    msg.error(e.response?.data?.detail || '删除失败')
  }
}

const isSecretEdit = computed(() => !!editingChannel.value)

onMounted(() => {
  loadGlobal()
  loadChannels()
  loadVerify()
  loadSnaps()
})
</script>

<template>
  <PageHeader title="系统设置" description="配置通知触发策略、多渠道推送、自动校验与配置库自备份" />

  <n-space vertical :size="16">
    <!-- Global Notification Toggles -->
    <n-card title="通知触发策略">
      <div class="toggle-grid">
        <div class="toggle-item">
          <div>
            <div class="toggle-title">备份成功通知</div>
            <div class="toggle-desc">单库或备份集完成时发送摘要</div>
          </div>
          <n-switch v-model:value="g.notify_on_success" />
        </div>
        <div class="toggle-item">
          <div>
            <div class="toggle-title">备份失败通知</div>
            <div class="toggle-desc">备份或自动校验异常时发送告警</div>
          </div>
          <n-switch v-model:value="g.notify_on_failure" />
        </div>
        <div class="toggle-item">
          <div>
            <div class="toggle-title">计划失联告警</div>
            <div class="toggle-desc">超过 2×Cron 周期未成功备份时触发</div>
          </div>
          <n-switch v-model:value="g.notify_watchdog" />
        </div>
      </div>
      <div class="card-footer-bar">
        <n-text depth="3" style="font-size: 12.5px">上述全局开关作用于下方所有已启用渠道。</n-text>
        <n-button type="primary" size="small" :loading="globalLoading" :disabled="!globalLoaded" @click="saveGlobal">
          保存策略
        </n-button>
      </div>
    </n-card>

    <!-- Notification Channels -->
    <n-card title="通知渠道">
      <template #header-extra>
        <n-space :size="8">
          <n-button size="small" :loading="testingAll" :disabled="!channels.length" @click="testAll">
            测试全部
          </n-button>
          <n-button type="primary" size="small" @click="openChannelAdd">
            <template #icon><AppIcon name="plus" :size="15" /></template>
            新建渠道
          </n-button>
        </n-space>
      </template>

      <template v-if="!isMobile">
        <n-data-table
          v-if="channels.length"
          :columns="channelColumns"
          :data="channels"
          :bordered="false"
          size="small"
          striped
          :scroll-x="560"
        />
        <EmptyState
          v-else
          icon="bell"
          text="还没有通知渠道"
          description="同一类型可配置多个账号（如多群机器人或多人邮箱），触发时逐一推送。"
          action-text="新建渠道"
          @action="openChannelAdd"
        />
      </template>

      <template v-else>
        <div v-if="channels.length" class="mcard-list">
          <div v-for="ch in channels" :key="ch.id" class="mcard">
            <div class="mcard-head">
              <span>{{ ch.name }}</span>
              <n-switch :value="ch.enabled" size="small" @update:value="(v: boolean) => toggleChannel(ch, v)" />
            </div>
            <div class="mrow"><span class="mlabel">类型</span><n-tag size="small" :bordered="false">{{ typeLabel(ch.type) }}</n-tag></div>
            <div class="mactions">
              <n-button size="small" :loading="testing === ch.id" @click="testOne(ch)">测试</n-button>
              <n-button size="small" @click="openChannelEdit(ch)">编辑</n-button>
              <n-popconfirm @positive-click="removeChannel(ch.id)">
                <template #trigger><n-button size="small" type="error" ghost>删除</n-button></template>
                确认删除?
              </n-popconfirm>
            </div>
          </div>
        </div>
        <EmptyState v-else icon="bell" text="还没有通知渠道" action-text="新建渠道" @action="openChannelAdd" />
      </template>
    </n-card>

    <!-- Auto Verify -->
    <n-card title="备份完整性自动校验">
      <div class="toggle-item" style="border: none; padding: 0">
        <div>
          <div class="toggle-title">每周自动校验（周一 03:30）</div>
          <div class="toggle-desc">校验过去未验证或超过 30 天未复检的备份（gzip CRC + SHA-256），损坏时触发失败告警。</div>
        </div>
        <n-space align="center">
          <n-switch v-model:value="verifyAuto" />
          <n-button type="primary" size="small" :loading="verifySaving" @click="saveVerify">保存</n-button>
        </n-space>
      </div>
    </n-card>

    <!-- Self Backup & SQL Import -->
    <n-card title="配置库自备份与迁移还原">
      <div class="ops-toolbar">
        <div class="ops-toolbar-group">
          <n-button type="primary" :loading="selfBacking === 'gz'" :disabled="!!selfBacking" @click="runSelfBackupNow('gz')">
            <template #icon><AppIcon name="hard-drive" :size="15" /></template>
            立即备份 (.db.gz)
          </n-button>
          <n-button :loading="selfBacking === 'sql'" :disabled="!!selfBacking" @click="runSelfBackupNow('sql')">
            <template #icon><AppIcon name="file-text" :size="15" /></template>
            导出 SQL
          </n-button>
        </div>

        <div class="ops-toolbar-group">
          <input ref="fileInputRef" type="file" accept=".sql" style="display: none" @change="pickImport" />
          <n-button @click="triggerFilePick">
            <template #icon><AppIcon name="folder" :size="15" /></template>
            {{ importFile ? importFile.name : '选择 .sql 文件' }}
          </n-button>
          <n-button v-if="importFile" quaternary size="small" @click="clearImportFile">
            <template #icon><AppIcon name="x" :size="14" /></template>
          </n-button>
          <n-popconfirm @positive-click="importSql">
            <template #trigger>
              <n-button type="warning" :loading="importing" :disabled="!importFile">
                <template #icon><AppIcon name="upload" :size="15" /></template>
                导入 SQL 还原
              </n-button>
            </template>
            确认暂存该 SQL 文件？容器重启时将替换当前配置库并自动留底原库。
          </n-popconfirm>
        </div>
      </div>

      <n-text depth="3" style="font-size: 12.5px; display: block; margin-bottom: 14px">
        每日 04:00 自动生成配置库快照并上传至已启用的远程目标（本地保留 7 份 / 云端保留 30 份）。
      </n-text>

      <div v-if="snaps.length" class="snap-list">
        <div v-for="s in snaps" :key="s.name" class="snap-row">
          <div class="snap-info">
            <n-tag size="small" :bordered="false" :type="s.kind === 'sql' ? 'info' : 'default'" class="mono">
              {{ s.kind.toUpperCase() }}
            </n-tag>
            <span class="mono snap-name">{{ s.name }}</span>
            <span class="mono snap-size">{{ fmtBytes(s.size) }}</span>
          </div>
          <div class="snap-actions">
            <n-popconfirm v-if="s.kind === 'sql'" @positive-click="restoreListed(s.name)">
              <template #trigger>
                <n-button size="small" type="warning" ghost :loading="restoring === s.name">还原</n-button>
              </template>
              将覆盖当前配置库，重启容器后生效，并自动留底原库。确认？
            </n-popconfirm>
            <n-button size="small" tag="a" :href="sbApi.downloadUrl(s.name)" target="_blank">下载</n-button>
            <n-popconfirm @positive-click="removeSnap(s.name)">
              <template #trigger>
                <n-button size="small" type="error" ghost>删除</n-button>
              </template>
              确认删除快照 {{ s.name }}？（本地与云端副本一并删除）
            </n-popconfirm>
          </div>
        </div>
      </div>
      <EmptyState v-else icon="hard-drive" text="暂无配置库快照" description="点击上方按钮立即生成 .db.gz 快照或导出纯文本 SQL。" />
    </n-card>
  </n-space>

  <!-- Channel Modal -->
  <n-modal
    v-model:show="showChannel"
    preset="card"
    class="ops-modal"
    :title="editingChannel ? '编辑通知渠道' : '新建通知渠道'"
    :mask-closable="false"
  >
    <n-form label-placement="top">
      <n-grid cols="1 s:2" responsive="screen" :x-gap="12">
        <n-grid-item>
          <n-form-item label="渠道类型">
            <n-select
              :value="cform.type"
              :options="typeOptions"
              :disabled="!!editingChannel"
              @update:value="onChannelTypeChange"
            />
          </n-form-item>
        </n-grid-item>
        <n-grid-item>
          <n-form-item label="渠道名称">
            <n-input v-model:value="cform.name" placeholder="例如：运维邮箱 / 值班群" />
          </n-form-item>
        </n-grid-item>
      </n-grid>

      <n-form-item label="启用状态">
        <n-switch v-model:value="cform.enabled" />
      </n-form-item>

      <template v-if="cform.type === 'email'">
        <n-grid cols="1 s:3" responsive="screen" :x-gap="12">
          <n-grid-item span="1 s:2">
            <n-form-item label="SMTP 主机">
              <n-input v-model:value="cform.config.smtp_host" placeholder="smtp.example.com" />
            </n-form-item>
          </n-grid-item>
          <n-grid-item>
            <n-form-item label="端口">
              <n-input-number v-model:value="cform.config.smtp_port" :min="1" :max="65535" style="width: 100%" placeholder="465" />
            </n-form-item>
          </n-grid-item>
        </n-grid>
        <n-grid cols="1 s:2" responsive="screen" :x-gap="12">
          <n-grid-item>
            <n-form-item label="用户名">
              <n-input v-model:value="cform.config.smtp_user" />
            </n-form-item>
          </n-grid-item>
          <n-grid-item>
            <n-form-item :label="isSecretEdit ? '密码（留空不改）' : '密码'">
              <n-input
                v-model:value="cform.secret.password"
                type="password"
                show-password-on="click"
                :placeholder="isSecretEdit ? '留空保持不变' : '请输入授权码或密码'"
              />
            </n-form-item>
          </n-grid-item>
        </n-grid>
        <n-grid cols="1 s:2" responsive="screen" :x-gap="12">
          <n-grid-item>
            <n-form-item label="发件人地址">
              <n-input v-model:value="cform.config.smtp_from" placeholder="默认同用户名" />
            </n-form-item>
          </n-grid-item>
          <n-grid-item>
            <n-form-item label="收件人（逗号分隔）">
              <n-input v-model:value="cform.config.recipients" placeholder="a@example.com, b@example.com" />
            </n-form-item>
          </n-grid-item>
        </n-grid>
        <n-space :size="20">
          <n-form-item label="SSL"><n-switch v-model:value="cform.config.smtp_ssl" /></n-form-item>
          <n-form-item label="STARTTLS"><n-switch v-model:value="cform.config.smtp_starttls" /></n-form-item>
        </n-space>
      </template>

      <template v-else-if="cform.type === 'wechat'">
        <n-grid cols="1 s:2" responsive="screen" :x-gap="12">
          <n-grid-item>
            <n-form-item label="Corp ID"><n-input v-model:value="cform.config.corp_id" /></n-form-item>
          </n-grid-item>
          <n-grid-item>
            <n-form-item label="Agent ID"><n-input v-model:value="cform.config.agent_id" /></n-form-item>
          </n-grid-item>
        </n-grid>
        <n-form-item :label="isSecretEdit ? 'Secret（留空不改）' : '应用 Secret'">
          <n-input
            v-model:value="cform.secret.secret"
            type="password"
            show-password-on="click"
            :placeholder="isSecretEdit ? '留空保持不变' : '请输入应用 Secret'"
          />
        </n-form-item>
      </template>

      <template v-else-if="cform.type === 'feishu'">
        <n-form-item :label="isSecretEdit ? 'Webhook 地址（留空不改）' : 'Webhook 地址'">
          <n-input
            v-model:value="cform.secret.webhook"
            :placeholder="isSecretEdit ? '留空保持不变' : 'https://open.feishu.cn/open-apis/bot/v2/hook/xxx'"
          />
        </n-form-item>
        <n-form-item :label="isSecretEdit ? '加签密钥（可选，留空不改）' : '加签密钥（可选）'">
          <n-input
            v-model:value="cform.secret.sign"
            type="password"
            show-password-on="click"
            :placeholder="isSecretEdit ? '留空保持不变' : '未开启签名校验可留空'"
          />
        </n-form-item>
      </template>

      <template v-else>
        <n-form-item :label="isSecretEdit ? 'Server酱 SendKey（留空不改）' : 'Server酱 SendKey'">
          <n-input
            v-model:value="cform.secret.sendkey"
            :placeholder="isSecretEdit ? '留空保持不变' : 'SCT...'"
          />
        </n-form-item>
      </template>

      <n-space justify="end" style="margin-top: 8px">
        <n-button @click="showChannel = false">取消</n-button>
        <n-button type="primary" :loading="channelSaving" @click="saveChannel">保存</n-button>
      </n-space>
    </n-form>
  </n-modal>
</template>

<style scoped>
.toggle-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}

.toggle-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 14px;
  border-radius: 10px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-subtle);
}

.toggle-title {
  font-size: 13.5px;
  font-weight: 600;
  color: var(--text-primary);
}

.toggle-desc {
  font-size: 12px;
  color: var(--text-muted);
  margin-top: 2px;
}

.card-footer-bar {
  margin-top: 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.snap-list {
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  overflow: hidden;
}

.snap-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--border-subtle);
  flex-wrap: wrap;
}

.snap-row:last-child {
  border-bottom: none;
}

.snap-info {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  flex-wrap: wrap;
}

.snap-name {
  font-size: 13px;
  font-weight: 500;
}

.snap-size {
  font-size: 12px;
  color: var(--text-muted);
}

.snap-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

@media (max-width: 900px) {
  .toggle-grid {
    grid-template-columns: 1fr;
  }
}
</style>
