export interface HealthStatus {
  backend: 'ok'
  ollama: 'ok' | 'unreachable'
  model_status: 'ok' | 'no_models' | 'default_model_missing'
  default_model: string
  installed_models: string[]
}

export interface DocumentBlock {
  id: string
  kind: 'heading' | 'paragraph' | 'list_item' | 'table_cell'
  text: string
  section_path: string[]
  page: number | null
  source_index: number | null
}

export interface NormalizedDocument {
  blocks: DocumentBlock[]
  warnings: string[]
  stats: { block_count: number; character_count: number; page_count: number }
  extraction_confidence: 'high' | 'medium' | 'low'
}
