import { useState, type FormEvent, type DragEvent } from 'react'
import type { Limits } from '../api/types'

interface Props { onUpload: (file: File, documentType: string) => Promise<void>; limits: Limits | null }
export default function UploadForm({ onUpload, limits }: Props) {
  const [file, setFile] = useState<File | null>(null); const [type, setType] = useState('UNKNOWN')
  const [busy, setBusy] = useState(false); const [error, setError] = useState<string | null>(null); const [drag, setDrag] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!file || busy) return
    setBusy(true); setError(null)
    try { await onUpload(file, type) } catch (e) { setError(e instanceof Error ? e.message : 'Upload failed.') } finally { setBusy(false) }
  }
  function drop(e: DragEvent<HTMLElement>) { e.preventDefault(); setDrag(false); setFile(e.dataTransfer.files[0] ?? null) }
  return <section aria-labelledby="upload-title">
    <h2 id="upload-title">Extraction preview</h2>
    {limits && <p>Limits: {Math.round(limits.max_upload_bytes / 1024 / 1024 * 10) / 10} MB · {limits.max_pdf_pages} PDF pages · {limits.max_text_chars.toLocaleString()} extracted characters</p>}
    <form onSubmit={submit}>
      <label htmlFor="document-file">Choose a DOCX, PDF, Markdown, or TXT file</label>
      <div className={drag ? 'drop-zone dragging' : 'drop-zone'} onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)} onDrop={drop}>Drop a document here or use the file picker.
        <input id="document-file" type="file" accept=".docx,.pdf,.md,.txt" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
      </div>
      <label htmlFor="document-type">Document type</label><select id="document-type" value={type} onChange={(e) => setType(e.target.value)}>{['SRS','PRD','VISION','UNKNOWN'].map(v => <option key={v}>{v}</option>)}</select>
      <button type="submit" disabled={!file || busy}>{busy ? 'Reading…' : 'Preview text'}</button>
    </form>
    {error && <p role="alert">{error}</p>}
  </section>
}
