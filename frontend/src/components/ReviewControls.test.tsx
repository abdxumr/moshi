import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { AnalysisResult, ReviewData, ReviewPreview } from '../api/types'
import FindingsPanel from './FindingsPanel'

const analysis: AnalysisResult = {stats:{by_severity:{medium:2}},findings:[
  {id:'F-001',source:'rule',rule_id:'R001',category:'incompleteness',severity:'medium',title:'First item',location:{section_path:'Access',excerpt_id:'E-001'},related_excerpt_ids:[],evidence:'access setting',issue:'Unclear.',impact:'May vary.',question:'What applies?',confidence:.8,proposal:{action:'replace',text:'Original wording.'}},
  {id:'F-002',source:'rule',rule_id:'R002',category:'risk',severity:'medium',title:'Second item',location:{section_path:'Access',excerpt_id:'E-001'},related_excerpt_ids:[],evidence:'user data',issue:'Risk.',impact:'Could matter.',question:'Which data?',confidence:.7,proposal:{action:'no_change',text:''}},
]}
function harness(initialRunning=false) {
  let review:ReviewData={findings:analysis.findings.map(f=>({...f,decision:{state:'pending',original_proposal:f.proposal!,edited:null,decided_at:null,decided_by:null},effective_proposal:f.proposal!,applicable:f.proposal!.action!=='no_change',applicability_reason:f.proposal!.action==='no_change'?'no change':null})),summary:{pending:2,approved:0,rejected:0,applicable_approved:0},carry_over:{carried:0,dropped:0,new:2},running:initialRunning}
  let preview:ReviewPreview={changes:[],not_applicable:[]}
  const fetchMock=vi.fn(async(input:RequestInfo|URL,init?:RequestInit)=>{
    const url=String(input), json=(payload:unknown)=>({ok:true,json:async()=>structuredClone(payload)})
    if(url.endsWith('/review/preview'))return json(preview)
    if(url.endsWith('/review'))return json(review)
    if(url.endsWith('/findings/bulk')){const body=JSON.parse(init?.body as string) as {ids:string[];decision:'approved'|'rejected'};review.findings.forEach(f=>{if(body.ids.includes(f.id))f.decision.state=body.decision});return json({updated:body.ids.length})}
    if(url.includes('/findings/')){const id=url.split('/').at(-1)!;const body=JSON.parse(init?.body as string) as {decision:'approved'|'rejected'|'pending';edited?:{action:string;text:string}};const f=review.findings.find(x=>x.id===id)!;f.decision.state=body.decision;if(body.edited){f.decision.edited=body.edited;f.effective_proposal=body.edited}if(body.decision==='approved'&&f.applicable)preview={changes:[{finding_id:f.id,excerpt_id:f.location.excerpt_id,source_index:0,action:f.effective_proposal.action,before:'Before text',after:f.effective_proposal.text}],not_applicable:[]};return json({decision:f.decision})}
    throw new Error(`Unexpected request ${url}`)
  })
  vi.stubGlobal('fetch',fetchMock)
  return {fetchMock,cleanup:()=>vi.unstubAllGlobals()}
}

describe('review controls',()=>{
  it('approves, rejects, and saves an edit that appears in the approved preview',async()=>{
    const h=harness();const patch=vi.spyOn(window,'confirm').mockReturnValue(true)
    try{
      render(<FindingsPanel analysis={analysis} error="" onHighlight={()=>undefined} documentId="doc-1"/>)
      await screen.findByRole('heading',{name:'First item'})
      expect(screen.getByText('Effective proposal: replace: Original wording.')).toBeInTheDocument()
      fireEvent.click(screen.getAllByRole('button',{name:'Edit'})[0])
      expect(screen.getByLabelText('Change type')).toHaveValue('replace')
      fireEvent.change(screen.getByLabelText('Change type'),{target:{value:'insert_after'}})
      fireEvent.change(screen.getByLabelText('Proposed text'),{target:{value:'User edited wording.'}})
      fireEvent.click(screen.getByRole('button',{name:'Save and approve'}))
      await waitFor(()=>expect(screen.getByText(/User edited wording/)).toBeInTheDocument())
      expect(screen.getByText('Effective proposal: insert_after: User edited wording.')).toBeInTheDocument()
      expect(screen.getByText('After: User edited wording.')).toBeInTheDocument()
      fireEvent.click(screen.getAllByRole('button',{name:'Reject'})[1])
      await waitFor(()=>expect(screen.getByText('rejected')).toBeInTheDocument())
      expect(h.fetchMock).toHaveBeenCalledWith('/api/documents/doc-1/findings/F-001',expect.objectContaining({method:'PATCH'}))
    }finally{patch.mockRestore();h.cleanup()}
  })

  it('requires a selection and confirmation before bulk approval',async()=>{
    const h=harness();const confirm=vi.spyOn(window,'confirm').mockReturnValue(false)
    try{
      render(<FindingsPanel analysis={analysis} error="" onHighlight={()=>undefined} documentId="doc-1"/>)
      await screen.findByRole('heading',{name:'First item'})
      const button=screen.getByRole('button',{name:'Approve selected'})
      expect(button).toBeDisabled();fireEvent.click(button)
      fireEvent.click(screen.getByLabelText('Select F-001'));expect(button).toBeEnabled()
      fireEvent.click(button);expect(confirm).toHaveBeenCalledWith('Approve 1 findings?')
      expect(h.fetchMock).not.toHaveBeenCalledWith('/api/documents/doc-1/findings/bulk',expect.anything())
      confirm.mockReturnValue(true);fireEvent.click(button)
      await waitFor(()=>expect(h.fetchMock).toHaveBeenCalledWith('/api/documents/doc-1/findings/bulk',expect.objectContaining({method:'POST'})))
    }finally{confirm.mockRestore();h.cleanup()}
  })

  it('disables decision controls during analysis and shows the permanent notice',()=>{
    const h=harness(true)
    try{
      render(<FindingsPanel analysis={analysis} error="" onHighlight={()=>undefined} documentId="doc-1" running/>)
      expect(screen.getByRole('status')).toHaveTextContent('disabled while analysis is running')
      expect(screen.getAllByRole('button',{name:'Approve'})[0]).toBeDisabled()
      expect(screen.getByRole('note')).toHaveTextContent('Nothing in your document has been changed')
    }finally{h.cleanup()}
  })

  it('filters by decision state and groups findings by excerpt',async()=>{
    const h=harness()
    try{
      render(<FindingsPanel analysis={analysis} error="" onHighlight={()=>undefined} documentId="doc-1"/>)
      await screen.findByRole('heading',{name:'First item'})
      fireEvent.change(screen.getByLabelText('Status'),{target:{value:'rejected'}})
      expect(screen.getByText('No findings')).toBeInTheDocument()
      fireEvent.change(screen.getByLabelText('Status'),{target:{value:'all'}})
      fireEvent.click(screen.getByLabelText('Group by block'))
      expect(screen.getByText('E-001 (2)')).toBeInTheDocument()
    }finally{h.cleanup()}
  })
})
