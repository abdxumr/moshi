import { useEffect, useMemo, useState } from 'react'
import { exportDocument, getExportCapabilities, getReview, getReviewPreview } from '../api/client'
import type { ExportResult, ReviewData, ReviewPreview } from '../api/types'

interface Props { documentId: string; fileType: string }

export default function ExportPanel({ documentId, fileType }: Props) {
  const [review, setReview] = useState<ReviewData | null>(null)
  const [preview, setPreview] = useState<ReviewPreview | null>(null)
  const [pdfAvailable, setPdfAvailable] = useState(false)
  const [pdfReason, setPdfReason] = useState('Checking LibreOffice availability…')
  const [formats, setFormats] = useState<string[]>(['report', 'json', 'revised'])
  const [highlight, setHighlight] = useState(true)
  const [result, setResult] = useState<ExportResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    Promise.all([getReview(documentId), getReviewPreview(documentId), getExportCapabilities()]).then(([r, p, c]) => {
      if (!active) return
      setReview(r); setPreview(p); setPdfAvailable(c.pdf_available); setPdfReason(c.pdf_reason ?? '')
    }).catch(e => { if (active) setError(e instanceof Error ? e.message : 'Export status unavailable') })
    return () => { active = false }
  }, [documentId])
  const counts = useMemo(() => ({ applied: preview?.changes.length ?? 0, notApplied: preview?.not_applicable.length ?? 0, pending: review?.summary.pending ?? 0, rejected: review?.summary.rejected ?? 0 }), [review, preview])
  const toggle = (format: string, checked: boolean) => setFormats(items => checked ? [...new Set([...items, format])] : items.filter(item => item !== format))
  const runExport = async () => {
    if (!window.confirm(`${counts.applied} applied, ${counts.notApplied} will not be applied (reasons), ${counts.pending} still pending, ${counts.rejected} rejected. A new copy will be created; your original file is never changed.`)) return
    setBusy(true); setError('')
    try { setResult(await exportDocument(documentId, formats, highlight)) } catch (e) { setError(e instanceof Error ? e.message : 'Export failed') } finally { setBusy(false) }
  }
  return <section aria-label="Export">
    <h2>Export</h2>
    <p>{counts.applied} applied, {counts.notApplied} will not be applied (reasons), {counts.pending} still pending, {counts.rejected} rejected</p>
    {counts.pending > 0 && <p role="status">Some findings are still pending. They will not appear in a revised copy.</p>}
    {error && <p role="alert">{error}</p>}
    <fieldset><legend>Formats</legend>
      <label><input type="checkbox" checked={formats.includes('report')} onChange={e => toggle('report', e.target.checked)} /> Markdown report</label>
      <label><input type="checkbox" checked={formats.includes('json')} onChange={e => toggle('json', e.target.checked)} /> JSON</label>
      <label><input type="checkbox" checked={formats.includes('revised')} onChange={e => toggle('revised', e.target.checked)} /> Revised copy ({fileType.toUpperCase() === 'PDF' ? 'MD reconstruction' : fileType.toUpperCase()})</label>
      <label><input type="checkbox" checked={formats.includes('pdf')} disabled={!pdfAvailable} title={pdfReason} onChange={e => toggle('pdf', e.target.checked)} /> PDF {pdfAvailable ? '' : `(${pdfReason})`}</label>
      <label><input type="checkbox" checked={highlight} onChange={e => setHighlight(e.target.checked)} /> Highlight applied text</label>
    </fieldset>
    <button disabled={busy || !review || review.running || formats.length === 0} onClick={() => void runExport()}>{busy ? 'Exporting…' : 'Create export'}</button>
    {result && <><p role="status">Export complete · {result.summary.applied} applied · {result.summary.not_applied.length} not applied · {result.summary.pending} pending · {result.summary.rejected} rejected</p><h3>Export files</h3><ul>{result.files.map(file => <li key={file.name}><a href={`/api/documents/${encodeURIComponent(documentId)}/exports/${encodeURIComponent(file.name)}`} download>{file.name}</a> · {file.bytes} bytes</li>)}</ul>
      {result.summary.not_applied.length > 0 && <><h3>Not applied</h3><ul>{result.summary.not_applied.map(item => <li key={item.finding_id}>{item.finding_id}: {item.reason}</li>)}</ul></>}
    </>}
  </section>
}
