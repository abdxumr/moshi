import { useState } from 'react'
import type { AnalysisResult } from '../api/types'

interface Props {
  analysis: AnalysisResult | null
  error: string
  onHighlight: (excerptId: string) => void
}

export default function FindingsPanel({ analysis, error, onHighlight }: Props) {
  const [severity, setSeverity] = useState('all')
  const [category, setCategory] = useState('all')
  const [rule, setRule] = useState('all')
  if (error) return <p role="alert">{error}</p>
  if (!analysis) return null
  const shown = analysis.findings.filter(f => (severity === 'all' || f.severity === severity) && (category === 'all' || f.category === category) && (rule === 'all' || f.rule_id === rule))
  return <section aria-label="Findings"><h2>Findings</h2>
    {analysis.findings.length > 0 && <p>{Object.entries(analysis.stats.by_severity).map(([s,n]) => `${s}: ${n}`).join(' · ')}</p>}
    {analysis.findings.length > 0 && <>
      <label>Severity <select value={severity} onChange={e => setSeverity(e.target.value)}><option value="all">All</option>{['critical','high','medium','low'].map(x => <option key={x}>{x}</option>)}</select></label>{' '}
      <label>Category <select value={category} onChange={e => setCategory(e.target.value)}><option value="all">All</option>{[...new Set(analysis.findings.map(f => f.category))].map(x => <option key={x}>{x}</option>)}</select></label>{' '}
      <label>Rule <select value={rule} onChange={e => setRule(e.target.value)}><option value="all">All</option>{[...new Set(analysis.findings.map(f => f.rule_id))].map(x => <option key={x}>{x}</option>)}</select></label>
    </>}
    {shown.length === 0 && <p>No findings</p>}
    {shown.map(f => <article className="finding" key={f.id}><strong>{f.severity}</strong> · {f.category} · {f.rule_id} · {f.source==='llm'?'model':'rule'} {f.source==='llm'&&<small>model suggestion, verify</small>}<h3>{f.title}</h3><p>{f.location.section_path} · <a href={`#${f.location.excerpt_id}`} onClick={event => { event.preventDefault(); onHighlight(f.location.excerpt_id) }}>{f.location.excerpt_id}</a></p><blockquote>{f.evidence}</blockquote><p>{f.issue}</p><p>{f.impact}</p><p>{f.question}</p>{'also_found_by' in f&&<p>Also found by: {(f as typeof f & {also_found_by:string[]}).also_found_by.join(', ')}</p>}{'model_note' in f&&<p>{(f as typeof f & {model_note:string}).model_note}</p>}<p>Related: {f.related_excerpt_ids.join(', ') || 'None'} · Confidence: {Math.round(f.confidence*100)}%</p></article>)}
  </section>
}
