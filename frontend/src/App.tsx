import { useEffect, useState } from 'react'
import { analyzeDocument, deleteDocument, getHealth, getLimits, getModels, uploadDocument } from './api/client'
import type { AnalysisResult, HealthStatus, NormalizedDocument } from './api/types'
import StatusPanel from './components/StatusPanel'
import UploadForm from './components/UploadForm'
import ExtractionPreview from './components/ExtractionPreview'
import type { Limits } from './api/types'
import FindingsPanel from './components/FindingsPanel'

export default function App() {
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [backendReachable, setBackendReachable] = useState(true)
  const [models, setModels] = useState<string[]>([])
  const [selectedModel, setSelectedModel] = useState('')
  const [document, setDocument] = useState<NormalizedDocument | null>(null)
  const [limits, setLimits] = useState<Limits | null>(null)
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null)
  const [analysisError, setAnalysisError] = useState('')
  const [highlightedId, setHighlightedId] = useState('')
  const [busy, setBusy] = useState(false)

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
      <ExtractionPreview document={document} onRemove={async () => { if (document) { await deleteDocument(document.document_id); setDocument(null); setAnalysis(null) } }} highlightedId={highlightedId} />
      {document && <p>Findings are advisory suggestions. Nothing in your document is changed.</p>}
      <FindingsPanel analysis={analysis} error={analysisError} onHighlight={setHighlightedId} />
    </main>
  )
}
