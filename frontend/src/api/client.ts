import type { HealthStatus, NormalizedDocument } from './types'

export async function getHealth(): Promise<HealthStatus> {
  const response = await fetch('/api/health')
  if (!response.ok) throw new Error(`Health check failed (${response.status})`)
  return response.json() as Promise<HealthStatus>
}

export async function getModels(): Promise<string[]> {
  const response = await fetch('/api/models')
  if (!response.ok) throw new Error(`Model list failed (${response.status})`)
  const payload = await response.json() as { installed_models: string[] }
  return payload.installed_models
}

export async function uploadDocument(file: File): Promise<NormalizedDocument> {
  const form = new FormData()
  form.append('file', file)
  const response = await fetch('/api/documents/preview', { method: 'POST', body: form })
  if (!response.ok) {
    const result = await response.json().catch(() => null) as { detail?: string } | null
    throw new Error(result?.detail ?? `Upload failed (${response.status})`)
  }
  return response.json() as Promise<NormalizedDocument>
}
