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

describe('full analysis progress', () => {
  it('shows a failed job message and keeps findings returned so far', async () => {
    const uploaded = {
      document_id: 'full-doc', display_name: 'spec.txt', file_type: 'txt', sha256: 'hash', document_type: 'SRS',
      blocks: [{ id: 'E-001', kind: 'paragraph', text: 'REQ-1 shall be TBD for access.', level: null, section_path: 'Access', page: null, source_index: 0, is_header: false }],
      warnings: [], stats: { blocks: 1, headings: 0, characters: 30, pages: null }, extraction_confidence: 1,
    }
    const job = {
      state: 'failed', progress: { windows_done: 1, windows_total: 2, windows_skipped: 0, pairs_done: 0, pairs_total: 0, elapsed_s: 3, eta_s: 3 },
      findings: [{ id: 'F-001', source: 'rule', rule_id: 'R001', category: 'incompleteness', severity: 'high', title: 'Placeholder text', location: { section_path: 'Access', excerpt_id: 'E-001' }, related_excerpt_ids: [], evidence: 'TBD', issue: 'Placeholder remains.', impact: 'May be incomplete.', question: 'What value applies?', confidence: 0.9 }],
      stats: { dropped_invalid: 0, windows_failed: 1 }, error: 'Model provider unavailable; rule findings remain available.',
    }
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const json = (payload: unknown) => ({ ok: true, json: async () => payload })
      if (url.endsWith('/api/health')) return json(ready)
      if (url.endsWith('/api/models')) return json({ installed_models: ready.installed_models })
      if (url.endsWith('/api/limits')) return json({ max_upload_bytes: 2097152, max_pdf_pages: 30, max_text_chars: 150000 })
      if (url.endsWith('/api/documents') && init?.method === 'POST') return json(uploaded)
      if (url.endsWith('/analyze')) {
        expect(JSON.parse(init?.body as string)).toMatchObject({ mode: 'full', model: 'qwen3:4b', sections: [], pairs: true })
        return json({ job_id: 'job-1' })
      }
      if (url.endsWith('/api/jobs/job-1')) return json(job)
      throw new Error(`Unexpected request: ${url}`)
    })
    vi.stubGlobal('fetch', fetchMock)
    try {
      render(<App />)
      fireEvent.change(screen.getByLabelText(/Choose a DOCX/), { target: { files: [new File(['text'], 'spec.txt')] } })
      fireEvent.click(screen.getByRole('button', { name: 'Preview text' }))
      await screen.findByText('E-001')
      fireEvent.click(screen.getByRole('button', { name: 'Analyze (Full)' }))
      expect(await screen.findByText(/Model provider unavailable/)).toBeInTheDocument()
      expect(screen.getByRole('heading', { name: 'Placeholder text' })).toBeInTheDocument()
      expect(screen.getByText(/Windows 1\/2/)).toBeInTheDocument()
    } finally {
      vi.unstubAllGlobals()
    }
  })

  it('streams the current findings and sends cancellation for a running job', async () => {
    const uploaded = {
      document_id: 'full-doc', display_name: 'spec.txt', file_type: 'txt', sha256: 'hash', document_type: 'SRS',
      blocks: [{ id: 'E-001', kind: 'paragraph', text: 'REQ-1 shall be TBD for access.', level: null, section_path: 'Access', page: null, source_index: 0, is_header: false }],
      warnings: [], stats: { blocks: 1, headings: 0, characters: 30, pages: null }, extraction_confidence: 1,
    }
    const job = {
      state: 'running', progress: { windows_done: 1, windows_total: 2, windows_skipped: 0, pairs_done: 0, pairs_total: 1, elapsed_s: 3, eta_s: 3 },
      findings: [{ id: 'F-001', source: 'llm', rule_id: 'LLM-A', category: 'ambiguity', severity: 'medium', title: 'Current streamed finding', location: { section_path: 'Access', excerpt_id: 'E-001' }, related_excerpt_ids: [], evidence: 'TBD', issue: 'Placeholder remains.', impact: 'May be incomplete.', question: 'What value applies?', confidence: 0.5 }],
      stats: { dropped_invalid: 0, windows_failed: 0 },
    }
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const json = (payload: unknown) => ({ ok: true, json: async () => payload })
      if (url.endsWith('/api/health')) return json(ready)
      if (url.endsWith('/api/models')) return json({ installed_models: ready.installed_models })
      if (url.endsWith('/api/limits')) return json({ max_upload_bytes: 2097152, max_pdf_pages: 30, max_text_chars: 150000 })
      if (url.endsWith('/api/documents') && init?.method === 'POST') return json(uploaded)
      if (url.endsWith('/analyze')) return json({ job_id: 'job-1' })
      if (url.endsWith('/api/jobs/job-1') && init?.method === 'DELETE') return json({ state: 'cancelling' })
      if (url.endsWith('/api/jobs/job-1')) return json(job)
      throw new Error(`Unexpected request: ${url}`)
    })
    vi.stubGlobal('fetch', fetchMock)
    try {
      render(<App />)
      fireEvent.change(screen.getByLabelText(/Choose a DOCX/), { target: { files: [new File(['text'], 'spec.txt')] } })
      fireEvent.click(screen.getByRole('button', { name: 'Preview text' }))
      await screen.findByText('E-001')
      fireEvent.click(screen.getByRole('button', { name: 'Analyze (Full)' }))
      expect(await screen.findByRole('heading', { name: 'Current streamed finding' })).toBeInTheDocument()
      expect(screen.getByText(/Windows 1\/2/)).toBeInTheDocument()
      fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
      await waitFor(() => expect(fetchMock).toHaveBeenCalledWith('/api/jobs/job-1', { method: 'DELETE' }))
    } finally {
      vi.unstubAllGlobals()
    }
  })

  it('shows the done summary with dropped and failed window counts', async () => {
    const uploaded = {
      document_id: 'full-doc', display_name: 'spec.txt', file_type: 'txt', sha256: 'hash', document_type: 'SRS',
      blocks: [{ id: 'E-001', kind: 'paragraph', text: 'REQ-1 shall be TBD for access.', level: null, section_path: 'Access', page: null, source_index: 0, is_header: false }],
      warnings: [], stats: { blocks: 1, headings: 0, characters: 30, pages: null }, extraction_confidence: 1,
    }
    const job = { state: 'done', progress: { windows_done: 2, windows_total: 2, windows_skipped: 0, pairs_done: 1, pairs_total: 1, elapsed_s: 10, eta_s: 0 }, findings: [], stats: { dropped_invalid: 2, dropped_contradicted: 0, windows_failed: 1 } }
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const json = (payload: unknown) => ({ ok: true, json: async () => payload })
      if (url.endsWith('/api/health')) return json(ready)
      if (url.endsWith('/api/models')) return json({ installed_models: ready.installed_models })
      if (url.endsWith('/api/limits')) return json({ max_upload_bytes: 2097152, max_pdf_pages: 30, max_text_chars: 150000 })
      if (url.endsWith('/api/documents') && init?.method === 'POST') return json(uploaded)
      if (url.endsWith('/analyze')) return json({ job_id: 'job-1' })
      if (url.endsWith('/api/jobs/job-1')) return json(job)
      if (url.endsWith('/review')) return json({ findings: [], summary: { pending: 0, approved: 0, rejected: 0, applicable_approved: 0 }, carry_over: { carried: 0, dropped: 0, new: 0 }, running: false })
      if (url.endsWith('/review/preview')) return json({ changes: [], not_applicable: [] })
      if (url.endsWith('/api/export/capabilities')) return json({ pdf_available: false, pdf_reason: 'LibreOffice is not installed; PDF export is unavailable.' })
      throw new Error(`Unexpected request: ${url}`)
    })
    vi.stubGlobal('fetch', fetchMock)
    try {
      render(<App />)
      fireEvent.change(screen.getByLabelText(/Choose a DOCX/), { target: { files: [new File(['text'], 'spec.txt')] } })
      fireEvent.click(screen.getByRole('button', { name: 'Preview text' }))
      await screen.findByText('E-001')
      fireEvent.click(screen.getByRole('button', { name: 'Analyze (Full)' }))
      expect(await screen.findByText(/Complete.*0 findings.*2 discarded.*0 contradicted.*1 windows failed/)).toBeInTheDocument()
    } finally {
      vi.unstubAllGlobals()
    }
  })
})
