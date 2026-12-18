import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { AnalysisResult } from '../api/types'
import FindingsPanel from './FindingsPanel'

const analysis: AnalysisResult = {
  stats: { by_severity: { high: 1, low: 1 } },
  findings: [
    { id: 'F-001', rule_id: 'R001', category: 'incompleteness', severity: 'high', title: 'Placeholder text', location: { section_path: 'Login', excerpt_id: 'E-001' }, related_excerpt_ids: [], evidence: 'TBD', issue: 'Unresolved placeholder', impact: 'May be incomplete', question: 'What value belongs here?', confidence: 0.9 },
    { id: 'F-002', rule_id: 'R003', category: 'ambiguity', severity: 'low', title: 'Vague terms', location: { section_path: 'Search', excerpt_id: 'E-002' }, related_excerpt_ids: ['E-001'], evidence: 'several', issue: 'Unclear quantity', impact: 'May be hard to verify', question: 'What measure applies?', confidence: 0.7 },
  ],
}

describe('FindingsPanel', () => {
  it('renders finding cards and their evidence and questions', () => {
    render(<FindingsPanel analysis={analysis} error="" onHighlight={vi.fn()} />)
    expect(screen.getByRole('heading', { name: 'Placeholder text' })).toBeInTheDocument()
    expect(screen.getByText('TBD')).toBeInTheDocument()
    expect(screen.getByText('What value belongs here?')).toBeInTheDocument()
  })

  it('filters findings by severity, category, and rule', () => {
    render(<FindingsPanel analysis={analysis} error="" onHighlight={vi.fn()} />)
    fireEvent.change(screen.getByLabelText('Severity'), { target: { value: 'low' } })
    expect(screen.queryByRole('heading', { name: 'Placeholder text' })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Vague terms' })).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Category'), { target: { value: 'incompleteness' } })
    expect(screen.getByText('No findings')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Severity'), { target: { value: 'all' } })
    fireEvent.change(screen.getByLabelText('Category'), { target: { value: 'all' } })
    fireEvent.change(screen.getByLabelText('Rule'), { target: { value: 'R001' } })
    expect(screen.getByRole('heading', { name: 'Placeholder text' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Vague terms' })).not.toBeInTheDocument()
  })

  it('calls the highlight handler when an excerpt ID is clicked', () => {
    const onHighlight = vi.fn()
    render(<FindingsPanel analysis={analysis} error="" onHighlight={onHighlight} />)
    fireEvent.click(screen.getByRole('link', { name: 'E-002' }))
    expect(onHighlight).toHaveBeenCalledWith('E-002')
  })

  it('shows the empty and error states', () => {
    render(<FindingsPanel analysis={{ findings: [], stats: { by_severity: {} } }} error="" onHighlight={vi.fn()} />)
    expect(screen.getByText('No findings')).toBeInTheDocument()
  })

  it('shows analysis errors accessibly', () => {
    render(<FindingsPanel analysis={null} error="Analysis unavailable" onHighlight={vi.fn()} />)
    expect(screen.getByRole('alert')).toHaveTextContent('Analysis unavailable')
  })

  it('labels model findings as suggestions to verify', () => {
    const modelAnalysis: AnalysisResult = { stats: { by_severity: {} }, findings: [{ ...analysis.findings[0], id: 'F-003', source: 'llm' }] }
    render(<FindingsPanel analysis={modelAnalysis} error="" onHighlight={vi.fn()} />)
    expect(screen.getByText('model suggestion, verify')).toBeInTheDocument()
  })
})
