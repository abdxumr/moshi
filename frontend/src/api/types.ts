export interface HealthStatus {
  backend: 'ok'
  ollama: 'ok' | 'unreachable'
  model_status: 'ok' | 'no_models' | 'default_model_missing'
  default_model: string
  installed_models: string[]
}

export interface DocumentBlock {
  id: string
  kind: 'heading' | 'paragraph' | 'list_item' | 'table_row' | 'other'
  text: string
  section_path: string
  level: number | null
  is_header: boolean
  page: number | null
  source_index: number | null
}

export interface NormalizedDocument {
  blocks: DocumentBlock[]
  stats: { blocks: number; headings: number; characters: number; pages: number | null }
  warnings: { level: 'info' | 'warning'; message: string }[]
  extraction_confidence: number
  document_id: string
}

export interface Limits {
  max_upload_bytes: number
  max_pdf_pages: number
  max_text_chars: number
}

export interface Finding {
  id: string; source?: 'rule'|'llm'; rule_id: string; category: string; severity: string; title: string
  location: { section_path: string; excerpt_id: string }; related_excerpt_ids: string[]
  evidence: string; issue: string; impact: string; question: string; confidence: number
}
export interface AnalysisResult { findings: Finding[]; stats: { by_severity: Record<string, number> } }
export interface Job { job_id?: string; state: 'queued'|'running'|'done'|'cancelled'|'failed'; progress: { windows_done:number; windows_total:number; windows_skipped:number; pairs_done:number; pairs_total:number; elapsed_s:number; eta_s:number|null }; findings: Finding[]; stats: { dropped_invalid:number; dropped_contradicted:number; windows_failed:number }; error?:string }
