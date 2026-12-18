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
  display_name?: string
  file_type?: string
  sha256?: string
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
  proposal?: {action:string;text:string}
}
export interface AnalysisResult { findings: Finding[]; stats: { by_severity: Record<string, number> } }
export interface Job { job_id?: string; state: 'queued'|'running'|'done'|'cancelled'|'failed'; progress: { windows_done:number; windows_total:number; windows_skipped:number; pairs_done:number; pairs_total:number; elapsed_s:number; eta_s:number|null }; findings: Finding[]; stats: { dropped_invalid:number; dropped_contradicted:number; windows_failed:number }; error?:string }
export interface ReviewDecision { state: 'pending'|'approved'|'rejected'; original_proposal: {action:string;text:string}; edited: {action:string;text:string}|null; decided_at:string|null; decided_by:string|null }
export interface ReviewFinding extends Finding { decision:ReviewDecision; effective_proposal:{action:string;text:string}; applicable:boolean; applicability_reason:string|null }
export interface ReviewData { findings:ReviewFinding[]; summary:{pending:number;approved:number;rejected:number;applicable_approved:number}; carry_over:{carried:number;dropped:number;new:number}; running:boolean }
export interface ReviewPreview { changes:Array<{finding_id:string;excerpt_id:string;source_index:number;action:string;before:string;after:string}>; not_applicable:Array<{finding_id:string;title:string;reason:string}> }
export interface ExportCapabilities { pdf_available:boolean; pdf_reason:string|null }
export interface ExportResult { files:Array<{name:string;kind:string;bytes:number;sha256:string}>; summary:{applied:number;not_applied:Array<{finding_id:string;reason:string}>;pending:number;rejected:number;approved_questions:number} }
