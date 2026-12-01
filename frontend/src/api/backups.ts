import client from './client'

export interface BackupFile {
  id: number
  connection_id: number
  trigger: string
  db_name: string | null
  status: string
  file_path: string | null
  size: number | null
  checksum: string | null
  duration_ms: number | null
  started_at: string
  finished_at: string | null
  verify_status: string | null
  verified_at: string | null
  verify_error: string | null
  db_names: string | null  // 备份集:JSON 数组文本
}

export const listBackups = (params?: { limit?: number; offset?: number }) =>
  client.get<BackupFile[]>('/backups', { params })
export const deleteBackup = (id: number) => client.delete(`/backups/${id}`)
export const downloadUrl = (id: number) => `/api/v1/backups/${id}/download`
export const verifyBackup = (id: number) => client.post(`/backups/${id}/verify`)
