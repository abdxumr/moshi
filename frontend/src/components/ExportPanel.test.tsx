import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import ExportPanel from './ExportPanel'

function setup() {
  const review = { findings: [], summary: { pending: 1, approved: 2, rejected: 1, applicable_approved: 1 }, carry_over: { carried: 0, dropped: 0, new: 4 }, running: false }
  const preview = { changes: [{ finding_id: 'F-001', excerpt_id: 'E-001', source_index: 0, action: 'replace', before: 'Before', after: 'After' }], not_applicable: [{ finding_id: 'F-002', title: 'Unsafe', reason: 'table row' }] }
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input), json = (payload: unknown) => ({ ok: true, json: async () => structuredClone(payload) })
    if (url.endsWith('/review')) return json(review)
    if (url.endsWith('/review/preview')) return json(preview)
    if (url.endsWith('/api/export/capabilities')) return json({ pdf_available: false, pdf_reason: 'LibreOffice is not installed; PDF export is unavailable.' })
    if (url.endsWith('/export') && init?.method === 'POST') return json({ files: [{ name: 'Spec.moshi-report.md', kind: 'report', bytes: 42, sha256: 'hash' }], summary: { applied: 1, not_applied: [{ finding_id: 'F-002', reason: 'table row' }], pending: 1, rejected: 1, approved_questions: 0 } })
    throw new Error(`Unexpected request ${url}`)
  })
  vi.stubGlobal('fetch', fetchMock)
  return { fetchMock, cleanup: () => vi.unstubAllGlobals() }
}

describe('ExportPanel', () => {
  it('shows counts and a non-blocking pending warning', async () => {
    const h = setup()
    try {
      render(<ExportPanel documentId="doc-1" fileType="docx" />)
      expect(await screen.findByText('1 applied, 1 will not be applied (reasons), 1 still pending, 1 rejected')).toBeInTheDocument()
      expect(screen.getByRole('status')).toHaveTextContent('still pending')
    } finally { h.cleanup() }
  })

  it('disables PDF with a clear LibreOffice explanation', async () => {
    const h = setup()
    try {
      render(<ExportPanel documentId="doc-1" fileType="docx" />)
      expect(await screen.findByLabelText(/PDF/)).toBeDisabled()
      expect(screen.getByText(/LibreOffice is not installed/)).toBeInTheDocument()
    } finally { h.cleanup() }
  })

  it('repeats the counts in confirmation and renders files and not-applied reasons', async () => {
    const h = setup(), confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
    try {
      render(<ExportPanel documentId="doc-1" fileType="docx" />)
      const button = await screen.findByRole('button', { name: 'Create export' })
      fireEvent.click(button)
      await waitFor(() => expect(confirm).toHaveBeenCalledWith(expect.stringContaining('A new copy will be created; your original file is never changed.')))
      expect(await screen.findByRole('link', { name: 'Spec.moshi-report.md' })).toHaveAttribute('href', '/api/documents/doc-1/exports/Spec.moshi-report.md')
      expect(screen.getByText('F-002: table row')).toBeInTheDocument()
      expect(h.fetchMock).toHaveBeenCalledWith('/api/documents/doc-1/export', expect.objectContaining({ method: 'POST' }))
    } finally { confirm.mockRestore(); h.cleanup() }
  })

  it('toggles output formats and highlights', async () => {
    const h = setup()
    try {
      render(<ExportPanel documentId="doc-1" fileType="md" />)
      await screen.findByRole('button', { name: 'Create export' })
      fireEvent.click(screen.getByLabelText('JSON'))
      fireEvent.click(screen.getByLabelText('Highlight applied text'))
      expect(screen.getByLabelText('JSON')).not.toBeChecked()
      expect(screen.getByLabelText('Highlight applied text')).not.toBeChecked()
      expect(screen.getByLabelText('Revised copy (MD)')).toBeChecked()
    } finally { h.cleanup() }
  })
})
