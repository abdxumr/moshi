import { useEffect, useState } from 'react'
import { analyzeDocument, deleteDocument, getHealth, getLimits, getModels, uploadDocument } from './api/client'
import type { AnalysisResult, HealthStatus, NormalizedDocument } from './api/types'
import StatusPanel from './components/StatusPanel'
import UploadForm from './components/UploadForm'
import ExtractionPreview from './components/ExtractionPreview'
import type { Limits } from './api/types'

export default function App() {
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [backendReachable, setBackendReachable] = useState(true)
  const [models, setModels] = useState<string[]>([])
  const [selectedModel, setSelectedModel] = useState('')
  const [document, setDocument] = useState<NormalizedDocument | null>(null)
  const [limits, setLimits] = useState<Limits | null>(null)
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null)
  const [analysisError, setAnalysisError] = useState('')
  const [busy, setBusy] = useState(false)
  const [severity, setSeverity] = useState('all')
  const [category, setCategory] = useState('all')
  const [rule, setRule] = useState('all')

  useEffect(() => { getLimits().then(setLimits).catch(() => setLimits(null)) }, [])

  useEffect(() => {
    let active = true
    Promise.all([getHealth(), getModels()])
      .then(([result, installedModels]) => {
        if (!active) return
        setHealth(result)
        setModels(installedModels)
        setBackendReachable(true)
        setSelectedModel(installedModels.includes(result.default_model)
          ? result.default_model
          : installedModels[0] ?? '')
      })
      .catch(() => {
        if (active) setBackendReachable(false)
      })
    return () => { active = false }
  }, [])

  return (
    <main>
      <h1>Moshi</h1>
      <p>Local system status</p>
      <StatusPanel
        health={health}
        backendReachable={backendReachable}
        models={models}
        selectedModel={selectedModel}
        onModelChange={setSelectedModel}
      />
      <UploadForm limits={limits} onUpload={async (file, type) => { setAnalysis(null); setDocument(await uploadDocument(file, type)) }} />
      {document && <div><button type="button" disabled={busy} onClick={async () => { setBusy(true); setAnalysisError(''); try { setAnalysis(await analyzeDocument(document.document_id, 'fast')) } catch (e) { setAnalysisError(e instanceof Error ? e.message : 'Analysis failed') } finally { setBusy(false) } }}>{busy ? 'Analyzing…' : 'Analyze (Fast)'}</button> <button type="button" disabled title="Coming in Phase 4">Analyze (Full) — Coming in Phase 4</button></div>}
      <ExtractionPreview document={document} onRemove={async () => { if (document) { await deleteDocument(document.document_id); setDocument(null); setAnalysis(null) } }} highlightedId={analysis?.findings.find(f => f.location.excerpt_id)?.location.excerpt_id} />
      {document && <p>Findings are advisory suggestions. Nothing in your document is changed.</p>}
      {analysisError && <p role="alert">{analysisError}</p>}
      {analysis && <section aria-label="Findings"><h2>Findings</h2><p>{Object.entries(analysis.stats.by_severity).map(([s,n]) => `${s}: ${n}`).join(' · ') || 'No findings'}</p>
        <label>Severity <select value={severity} onChange={e => setSeverity(e.target.value)}><option value="all">All</option>{['critical','high','medium','low'].map(x => <option key={x}>{x}</option>)}</select></label>{' '}
        <label>Category <select value={category} onChange={e => setCategory(e.target.value)}><option value="all">All</option>{[...new Set(analysis.findings.map(f => f.category))].map(x => <option key={x}>{x}</option>)}</select></label>{' '}
        <label>Rule <select value={rule} onChange={e => setRule(e.target.value)}><option value="all">All</option>{[...new Set(analysis.findings.map(f => f.rule_id))].map(x => <option key={x}>{x}</option>)}</select></label>
        {analysis.findings.filter(f => (severity === 'all' || f.severity === severity) && (category === 'all' || f.category === category) && (rule === 'all' || f.rule_id === rule)).map(f => <article className="finding" key={f.id}><strong>{f.severity}</strong> · {f.category} · {f.rule_id}<h3>{f.title}</h3><p>{f.location.section_path} · <a href={`#${f.location.excerpt_id}`}>{f.location.excerpt_id}</a></p><blockquote>{f.evidence}</blockquote><p>{f.issue}</p><p>{f.impact}</p><p>{f.question}</p><p>Related: {f.related_excerpt_ids.join(', ') || 'None'} · Confidence: {Math.round(f.confidence*100)}%</p></article>)}
      </section>}
    </main>
  )
}
