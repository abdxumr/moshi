import { useEffect, useState } from 'react'
import { deleteDocument, getHealth, getLimits, getModels, uploadDocument } from './api/client'
import type { HealthStatus, NormalizedDocument } from './api/types'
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
      <UploadForm limits={limits} onUpload={async (file, type) => setDocument(await uploadDocument(file, type))} />
      <ExtractionPreview document={document} onRemove={async () => { if (document) { await deleteDocument(document.document_id); setDocument(null) } }} />
    </main>
  )
}
