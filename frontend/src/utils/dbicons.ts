/** 数据库类型 → 线性图标名、显示名与品牌语义色(全应用统一)。 */
export interface DbMetaInfo {
  icon: string
  label: string
  color: string
  bg: string
}

export const DB_META: Record<string, DbMetaInfo> = {
  pg: {
    icon: 'pg',
    label: 'PostgreSQL',
    color: '#3b82f6',
    bg: 'rgba(59, 130, 246, 0.12)',
  },
  mysql: {
    icon: 'mysql',
    label: 'MySQL',
    color: '#0ea5e9',
    bg: 'rgba(14, 165, 233, 0.12)',
  },
  mongo: {
    icon: 'mongo',
    label: 'MongoDB',
    color: '#10b981',
    bg: 'rgba(16, 185, 129, 0.12)',
  },
  redis: {
    icon: 'redis',
    label: 'Redis',
    color: '#ef4444',
    bg: 'rgba(239, 68, 68, 0.12)',
  },
  sqlite: {
    icon: 'sqlite',
    label: 'SQLite',
    color: '#8b5cf6',
    bg: 'rgba(139, 92, 246, 0.12)',
  },
}

export const DB_DEFAULT_PORT: Record<string, number | null> = {
  pg: 5432,
  mysql: 3306,
  mongo: 27017,
  redis: 6379,
  sqlite: null,
}

export function dbMeta(type: string | null | undefined): DbMetaInfo {
  return (
    DB_META[type ?? ''] ?? {
      icon: 'database',
      label: type ?? '未知',
      color: '#64748b',
      bg: 'rgba(100, 116, 139, 0.12)',
    }
  )
}
