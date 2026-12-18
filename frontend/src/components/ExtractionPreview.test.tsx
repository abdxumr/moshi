import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { NormalizedDocument } from '../api/types'
import ExtractionPreview from './ExtractionPreview'

const normalized: NormalizedDocument = {
  blocks: [{
    id: 'E-001', kind: 'paragraph', text: '<script>not code</script>',
    section_path: ['Overview'], page: 2, source_index: 0,
  }],
  warnings: ['A scanned page was skipped.'],
  stats: { block_count: 1, character_count: 24, page_count: 2 },
  extraction_confidence: 'medium',
}

describe('ExtractionPreview', () => {
  it('renders normalized blocks and extraction warnings as text', () => {
    const { container } = render(<ExtractionPreview document={normalized} />)
    expect(screen.getByText('A scanned page was skipped.')).toBeInTheDocument()
    expect(screen.getByText('<script>not code</script>')).toBeInTheDocument()
    expect(container.querySelector('ol li')?.textContent).toContain('Overview')
    expect(container.querySelector('ol li')?.textContent).toContain('Page 2')
    expect(document.querySelector('section script')).toBeNull()
  })

  it('renders nothing before a document is available', () => {
    const { container } = render(<ExtractionPreview document={null} />)
    expect(container).toBeEmptyDOMElement()
  })
})
