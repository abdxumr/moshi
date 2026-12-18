import type { AnalysisResult, HealthStatus, Job, Limits, NormalizedDocument } from './types'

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

export async function uploadDocument(file: File, documentType: string): Promise<NormalizedDocument> {
  const form = new FormData()
  form.append('file', file)
  form.append('document_type', documentType)
  const response = await fetch('/api/documents', { method: 'POST', body: form })
  if (!response.ok) {
    const result = await response.json().catch(() => null) as { detail?: string } | null
    throw new Error(result?.detail ?? `Upload failed (${response.status})`)
  }
  return response.json() as Promise<NormalizedDocument>
}

export async function getLimits(): Promise<Limits> {
  const response = await fetch('/api/limits')
  if (!response.ok) throw new Error(`Limits unavailable (${response.status})`)
  return response.json() as Promise<Limits>
}

export async function deleteDocument(id: string): Promise<void> {
  const response = await fetch(`/api/documents/${encodeURIComponent(id)}`, { method: 'DELETE' })
  if (!response.ok) throw new Error(`Could not remove document (${response.status})`)
}

export async function analyzeDocument(id: string, mode: 'fast' | 'full'): Promise<AnalysisResult> {
  const response = await fetch(`/api/documents/${encodeURIComponent(id)}/analyze`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode }) })
  const result = await response.json().catch(() => null) as AnalysisResult | { detail?: string } | null
  if (!response.ok) throw new Error((result as { detail?: string } | null)?.detail ?? `Analysis failed (${response.status})`)
  return result as AnalysisResult
}

export async function startFull(id:string, model:string, sections:string[], pairs:boolean):Promise<{job_id:string}> {
  const response=await fetch(`/api/documents/${encodeURIComponent(id)}/analyze`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:'full',model,sections,pairs})})
  const payload=await response.json() as {job_id?:string;detail?:string}; if(!response.ok) throw new Error(payload.detail??`Analysis failed (${response.status})`); return payload as {job_id:string}
}
export async function getJob(id:string):Promise<Job>{const response=await fetch(`/api/jobs/${encodeURIComponent(id)}`);if(!response.ok)throw new Error(`Job check failed (${response.status})`);return response.json() as Promise<Job>}
export async function cancelJob(id:string):Promise<void>{await fetch(`/api/jobs/${encodeURIComponent(id)}`,{method:'DELETE'})}
