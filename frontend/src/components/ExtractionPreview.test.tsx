import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { NormalizedDocument } from '../api/types'
import ExtractionPreview from './ExtractionPreview'

const normalized: NormalizedDocument = {
  document_id: 'doc-1', extraction_confidence: 0.8,
  blocks: [{ id: 'E-001', kind: 'paragraph', text: '<script>not code</script>', section_path: 'Overview', level: null, is_header: false, page: 2, source_index: 0 }],
  warnings: [{ level: 'warning', message: 'A scanned page was skipped.' }],
  stats: { blocks: 1, headings: 0, characters: 24, pages: 2 },
}
describe('ExtractionPreview', () => {
  it('renders warnings, IDs, kinds and text safely', () => {
    render(<ExtractionPreview document={normalized} onRemove={vi.fn()} />)
    expect(screen.getByText('A scanned page was skipped.')).toBeInTheDocument()
    expect(screen.getByText('E-001')).toBeInTheDocument()
    expect(screen.getByText('paragraph')).toBeInTheDocument()
    expect(screen.getByText('<script>not code</script>')).toBeInTheDocument()
  })
  it('removes a document through its callback', () => {
    const remove = vi.fn().mockResolvedValue(undefined)
    render(<ExtractionPreview document={normalized} onRemove={remove} />)
    fireEvent.click(screen.getByRole('button', { name: 'Remove document' }))
    expect(remove).toHaveBeenCalled()
  })
})
