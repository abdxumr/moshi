import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import StatusPanel from './components/StatusPanel'
import type { HealthStatus } from './api/types'

const ready: HealthStatus = {
  backend: 'ok', ollama: 'ok', model_status: 'ok', default_model: 'qwen3:4b', installed_models: ['qwen3:4b', 'qwen3:1.7b'],
}

describe('system status panel', () => {
  const states: Array<[HealthStatus | null, boolean, string]> = [
    [null, false, 'Backend unreachable'],
    [{ ...ready, ollama: 'unreachable' }, true, 'Ollama unreachable'],
    [{ ...ready, model_status: 'no_models', installed_models: [] }, true, 'No model installed'],
    [{ ...ready, model_status: 'default_model_missing', installed_models: ['qwen3:1.7b'] }, true, 'Default model missing'],
    [ready, true, 'Ready'],
  ]

  it.each(states)('shows %s state', (health, backendReachable, expected) => {
    render(<StatusPanel health={health} backendReachable={backendReachable} models={health?.installed_models ?? []} selectedModel="" onModelChange={() => undefined} />)
    expect(screen.getByRole('heading', { name: expected })).toBeInTheDocument()
  })

  it('fills the dropdown and reports selection changes', () => {
    const onChange = vi.fn()
    render(<StatusPanel health={ready} models={ready.installed_models} selectedModel="qwen3:4b" onModelChange={onChange} />)
    expect(screen.getByRole('option', { name: 'qwen3:1.7b' })).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Model'), { target: { value: 'qwen3:1.7b' } })
    expect(onChange).toHaveBeenCalledWith('qwen3:1.7b')
  })
})
