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
