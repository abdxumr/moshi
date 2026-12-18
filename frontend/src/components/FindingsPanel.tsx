import { useEffect, useState } from 'react'
import type { AnalysisResult, ReviewData, ReviewPreview } from '../api/types'
import { bulkDecide, decideFinding, getReview, getReviewPreview } from '../api/client'

interface Props { analysis: AnalysisResult | null; error: string; onHighlight: (excerptId: string) => void; documentId?: string; running?: boolean }

export default function FindingsPanel({ analysis, error, onHighlight, documentId, running = false }: Props) {
  const [review, setReview] = useState<ReviewData | null>(null)
  const [preview, setPreview] = useState<ReviewPreview | null>(null)
  const [stateFilter, setStateFilter] = useState('all')
  const [severity, setSeverity] = useState('all')
  const [category, setCategory] = useState('all')
  const [rule, setRule] = useState('all')
  const [grouped, setGrouped] = useState(false)
  const [selected, setSelected] = useState<string[]>([])
  const [editing, setEditing] = useState<string | null>(null)
  const [editAction, setEditAction] = useState('no_change')
  const [editText, setEditText] = useState('')
  const [panelError, setPanelError] = useState('')
  const load = async () => {
    if (!documentId) return
    try { const r = await getReview(documentId); setReview(r); if (r.running) { setPreview(null); return } const p = await getReviewPreview(documentId); setPreview(p) } catch (e) { setPanelError(e instanceof Error ? e.message : 'Review unavailable') }
  }
  useEffect(() => { if (analysis && documentId && !running) void load(); else if (!analysis) { setReview(null); setPreview(null) } }, [analysis, documentId, running])
  const update = async (id: string, decision: 'pending'|'approved'|'rejected', edited?:{action:string;text:string}) => { if (!documentId) return; try { await decideFinding(documentId,id,decision,edited); setPanelError(''); await load(); setEditing(null) } catch(e) { setPanelError(e instanceof Error?e.message:'Could not save decision') } }
  if (error) return <p role="alert">{error}</p>
  if (!analysis) return null
  const all = review && !review.running ? review.findings : analysis.findings.map(f => ({...f, decision:{state:'pending' as const,original_proposal:f.proposal??{action:'no_change',text:''},edited:null,decided_at:null,decided_by:null},effective_proposal:f.proposal??{action:'no_change',text:''},applicable:false,applicability_reason:'analysis running'}))
  const controlsDisabled = running || !!review?.running
  const visible = all.filter(f => (stateFilter === 'all' || f.decision.state === stateFilter) && (severity === 'all' || f.severity === severity) && (category === 'all' || f.category === category) && (rule === 'all' || f.rule_id === rule))
  const groups = visible.reduce<Record<string, typeof visible>>((acc,f)=>{(acc[f.location.excerpt_id]??=[]).push(f);return acc},{})
  const card = (f: typeof all[number]) => <article className="finding" key={f.id}>
    <label><input type="checkbox" aria-label={`Select ${f.id}`} checked={selected.includes(f.id)} disabled={controlsDisabled} onChange={e=>setSelected(v=>e.target.checked?[...v,f.id]:v.filter(id=>id!==f.id))}/> Select</label>{' '}
    <strong>{f.severity}</strong> · {f.category} · {f.rule_id} · {f.source==='llm'?'model':'rule'} {f.source==='llm'&&<small>model suggestion, verify</small>} <span className={`status-${f.decision.state}`}>{f.decision.state}</span>
    <h3>{f.title}</h3><p>{f.location.section_path} · <a href={`#${f.location.excerpt_id}`} onClick={event=>{event.preventDefault();onHighlight(f.location.excerpt_id)}}>{f.location.excerpt_id}</a></p>
    <blockquote>{f.evidence}</blockquote><p>{f.issue}</p><p>{f.impact}</p><p>{f.question}</p>
    <p>Original proposal: <span>{f.decision.original_proposal.action}: {f.decision.original_proposal.text || '(no text)'}</span></p>
    <p>Effective proposal: {f.effective_proposal.action}: {f.effective_proposal.text || '(no text)'}</p>
    <p>Applicable: {f.applicable ? 'Yes' : `No — ${f.applicability_reason}`}</p>
    {'also_found_by' in f&&<p>Also found by: {(f as typeof f & {also_found_by:string[]}).also_found_by.join(', ')}</p>}{'model_note' in f&&<p>{(f as typeof f & {model_note:string}).model_note}</p>}
    <p>Related: {f.related_excerpt_ids.join(', ') || 'None'} · Confidence: {Math.round(f.confidence*100)}%</p>
    {editing===f.id ? <div aria-label={`Edit ${f.id}`}><label>Change type <select value={editAction} onChange={e=>setEditAction(e.target.value)}><option value="no_change">Question only</option><option value="replace">Replace paragraph</option><option value="insert_after">Insert after</option></select></label><label>Proposed text <textarea value={editText} onChange={e=>setEditText(e.target.value)} maxLength={2000}/></label><button disabled={controlsDisabled||(editAction!=='no_change'&&!editText.trim())} onClick={()=>void update(f.id,'approved',{action:editAction,text:editText})}>Save and approve</button>{' '}<button disabled={controlsDisabled} onClick={()=>setEditing(null)}>Cancel</button></div> : <div><button disabled={controlsDisabled} onClick={()=>void update(f.id,'approved')}>Approve</button>{' '}<button disabled={controlsDisabled} onClick={()=>void update(f.id,'rejected')}>Reject</button>{' '}<button disabled={controlsDisabled} onClick={()=>{setEditing(f.id);setEditAction(f.effective_proposal.action);setEditText(f.effective_proposal.text)}}>Edit</button></div>}
  </article>
  return <>
    <p role="note">Nothing in your document has been changed. Approved changes will only be applied when you export a new copy.</p>
    {controlsDisabled && <p role="status">Review controls are disabled while analysis is running.</p>}
    {panelError&&<p role="alert">{panelError}</p>}
    <section aria-label="Findings"><h2>Findings</h2>
      {analysis.findings.length>0&&<p>{Object.entries(analysis.stats.by_severity).map(([s,n])=>`${s}: ${n}`).join(' · ')}</p>}
      <p>{review && !review.running ? `${all.length-review.summary.pending} of ${all.length} reviewed` : running || review?.running ? `0 of ${all.length} reviewed` : 'Loading review…'}</p>
      <label>Status <select value={stateFilter} onChange={e=>setStateFilter(e.target.value)}><option value="all">All</option><option value="pending">Pending</option><option value="approved">Approved</option><option value="rejected">Rejected</option></select></label>{' '}
      <label>Severity <select value={severity} onChange={e=>setSeverity(e.target.value)}><option value="all">All</option>{['critical','high','medium','low'].map(x=><option key={x}>{x}</option>)}</select></label>{' '}
      <label>Category <select value={category} onChange={e=>setCategory(e.target.value)}><option value="all">All</option>{[...new Set(all.map(f=>f.category))].map(x=><option key={x}>{x}</option>)}</select></label>{' '}
      <label>Rule <select value={rule} onChange={e=>setRule(e.target.value)}><option value="all">All</option>{[...new Set(all.map(f=>f.rule_id))].map(x=><option key={x}>{x}</option>)}</select></label>{' '}
      <label><input type="checkbox" checked={grouped} onChange={e=>setGrouped(e.target.checked)}/> Group by block</label>
      <button disabled={controlsDisabled||selected.length===0} onClick={()=>{if(window.confirm(`Approve ${selected.length} findings?`)){void bulkDecide(documentId!,selected,'approved').then(load).catch(e=>setPanelError(e instanceof Error?e.message:'Bulk decision failed'));setSelected([])}}}>Approve selected</button>{' '}
      <button disabled={controlsDisabled||selected.length===0} onClick={()=>{if(window.confirm(`Reject ${selected.length} findings?`)){void bulkDecide(documentId!,selected,'rejected').then(load).catch(e=>setPanelError(e instanceof Error?e.message:'Bulk decision failed'));setSelected([])}}}>Reject selected</button>
      {visible.length===0&&<p>No findings</p>}
      {grouped ? Object.entries(groups).map(([excerpt,items])=><details key={excerpt} open><summary>{excerpt} ({items.length})</summary>{items.map(card)}</details>) : visible.map(card)}
    </section>
    <section aria-label="Approved changes preview"><h2>Approved changes preview</h2>{!preview&&<p>Loading preview…</p>}{preview?.changes.map(c=><article key={c.finding_id}><h3>{c.finding_id} · {c.action==='insert_after'?'Addition':'Replacement'}</h3><p>Before: {c.before}</p><p>After: {c.after}</p></article>)}{preview?.not_applicable.length ? <><h3>Approved items not applied automatically</h3><ul>{preview.not_applicable.map(i=><li key={i.finding_id}>{i.finding_id}: {i.title} — {i.reason}</li>)}</ul></>:null}{preview&&!preview.changes.length&&!preview.not_applicable.length&&<p>No approved applicable changes.</p>}</section>
  </>
}
