import type { HealthStatus } from '../api/types'

export type StatusKind = 'backend-unreachable' | 'ollama-unreachable' | 'no-model' | 'default-missing' | 'ready'

export function getStatusKind(health: HealthStatus | null, backendReachable = true): StatusKind {
  if (!backendReachable || !health) return 'backend-unreachable'
  if (health.ollama === 'unreachable') return 'ollama-unreachable'
  if (health.model_status === 'no_models') return 'no-model'
  if (health.model_status === 'default_model_missing') return 'default-missing'
  return 'ready'
}

const statusCopy: Record<StatusKind, { title: string; detail: string }> = {
  'backend-unreachable': { title: 'Backend unreachable', detail: 'Start Moshi with npm.cmd run dev.' },
  'ollama-unreachable': {
    title: 'Ollama unreachable',
    detail: 'Install and start Ollama, then retry the status check.',
  },
  'no-model': { title: 'No model installed', detail: 'Install the default model with ollama pull qwen3:4b.' },
  'default-missing': { title: 'Default model missing', detail: 'Install qwen3:4b or choose another installed model.' },
  ready: { title: 'Ready', detail: 'Backend, Ollama, and the default model are available.' },
}

interface Props {
  health: HealthStatus | null
  backendReachable?: boolean
  models: string[]
  selectedModel: string
  onModelChange: (model: string) => void
}

export default function StatusPanel({
  health,
  backendReachable = true,
  models,
  selectedModel,
  onModelChange,
}: Props) {
  const kind = getStatusKind(health, backendReachable)
  const copy = statusCopy[kind]
  return (
    <section className={`status-panel status-${kind}`} aria-live="polite" aria-label="System status">
      <h2>{copy.title}</h2>
      <p>{copy.detail}</p>
      <label htmlFor="model-select">Model</label>
      <select
        id="model-select"
        value={selectedModel}
        onChange={(event) => onModelChange(event.target.value)}
        disabled={!backendReachable || models.length === 0}
      >
        {models.length === 0 && <option value="">No installed models</option>}
        {models.map((model) => <option key={model} value={model}>{model}</option>)}
      </select>
    </section>
  )
}
