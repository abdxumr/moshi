export interface HealthStatus {
  backend: 'ok'
  ollama: 'ok' | 'unreachable'
  model_status: 'ok' | 'no_models' | 'default_model_missing'
  default_model: string
  installed_models: string[]
}
