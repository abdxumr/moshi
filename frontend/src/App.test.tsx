import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import StatusPanel from './components/StatusPanel'
import type { HealthStatus } from './api/types'
import App from './App'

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

describe('document preview lifecycle', () => {
  it('Remove document deletes it and resets the preview', async () => {
    const uploaded = {
      document_id: 'doc-1', display_name: 'spec.txt', file_type: 'txt', sha256: 'hash', document_type: 'UNKNOWN',
      blocks: [{ id: 'E-001', kind: 'paragraph', text: 'Document body', level: null, section_path: '(document)', page: null, source_index: 0, is_header: false }],
      warnings: [], stats: { blocks: 1, headings: 0, characters: 13, pages: null }, extraction_confidence: 1,
    }
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const json = (payload: unknown) => ({ ok: true, json: async () => payload })
      if (url.endsWith('/api/health')) return json(ready)
      if (url.endsWith('/api/models')) return json({ installed_models: ready.installed_models })
      if (url.endsWith('/api/limits')) return json({ max_upload_bytes: 2097152, max_pdf_pages: 30, max_text_chars: 150000 })
      if (url.endsWith('/api/documents') && init?.method === 'POST') return json(uploaded)
      if (url.includes('/api/documents/') && init?.method === 'DELETE') return { ok: true, json: async () => null }
      throw new Error(`Unexpected request: ${url}`)
    })
    vi.stubGlobal('fetch', fetchMock)
    try {
      render(<App />)
      const file = new File(['Document body'], 'spec.txt', { type: 'text/plain' })
      fireEvent.change(screen.getByLabelText(/Choose a DOCX/), { target: { files: [file] } })
      fireEvent.click(screen.getByRole('button', { name: 'Preview text' }))
      expect(await screen.findByText('E-001')).toBeInTheDocument()
      fireEvent.click(screen.getByRole('button', { name: 'Remove document' }))
      await waitFor(() => expect(screen.queryByText('E-001')).not.toBeInTheDocument())
      expect(fetchMock).toHaveBeenCalledWith('/api/documents/doc-1', { method: 'DELETE' })
    } finally {
      vi.unstubAllGlobals()
    }
  })
})
