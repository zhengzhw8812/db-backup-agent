import { h } from 'vue'
import { NTag } from 'naive-ui'

type TagType = 'success' | 'warning' | 'error' | 'info' | 'default'

const STATUS_META: Record<string, { type: TagType; label: string; pulse?: boolean }> = {
  success: { type: 'success', label: '成功' },
  passed: { type: 'success', label: '通过' },
  partial: { type: 'warning', label: '部分成功' },
  warning: { type: 'warning', label: '警告' },
  failed: { type: 'error', label: '失败' },
  error: { type: 'error', label: '错误' },
  running: { type: 'info', label: '运行中', pulse: true },
  info: { type: 'info', label: '信息' },
  cancelled: { type: 'default', label: '已取消' },
}

export function statusLabel(s: string | null | undefined): string {
  if (!s) return '未知'
  return STATUS_META[s]?.label ?? s
}

/** 状态 → NTag 渲染函数(全站统一中文化 + 语义点)。 */
export function useStatusTag() {
  return (s: string) => {
    const meta = STATUS_META[s] ?? { type: 'default' as TagType, label: s }
    return h(
      NTag,
      { type: meta.type, size: 'small', bordered: false, round: true },
      {
        default: () =>
          h('span', { class: 'status-pill' }, [
            h('span', { class: ['pulse-dot', meta.pulse ? 'is-active' : ''] }),
            meta.label,
          ]),
      },
    )
  }
}
