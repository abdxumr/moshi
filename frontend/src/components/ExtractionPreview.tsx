import type { NormalizedDocument } from '../api/types'
interface Props { document: NormalizedDocument | null; onRemove: () => Promise<void> }
export default function ExtractionPreview({ document, onRemove }: Props) {
  if (!document) return null
  const headings = document.blocks.filter(b => b.kind === 'heading')
  return <section aria-labelledby="preview-title"><h2 id="preview-title">Extracted content</h2>
    <p>{document.stats.blocks} blocks · {document.stats.headings} headings · {document.stats.characters} characters{document.stats.pages !== null ? ` · ${document.stats.pages} pages` : ''}</p>
    <p>Extraction confidence: {Math.round(document.extraction_confidence * 100)}%</p>
    {document.warnings.length > 0 && <div aria-label="Extraction warnings"><h3>Warnings</h3><ul>{document.warnings.map((w, i) => <li className={`warning-${w.level}`} key={`${i}-${w.message}`}>{w.message}</li>)}</ul></div>}
    <details><summary>Document outline</summary><ol>{headings.map(b => <li key={b.id}>{b.section_path}</li>)}</ol></details>
    <div className="block-list" aria-label="Extracted blocks">{document.blocks.map(b => <article className={b.kind === 'table_row' ? 'block table-row' : 'block'} key={b.id}>
      <strong>{b.id}</strong> <span>{b.kind}</span> <span>{b.section_path}</span>{b.page !== null && <span> · Page {b.page}</span>}<p>{b.text}</p>
    </article>)}</div>
    <button type="button" onClick={() => void onRemove()}>Remove document</button>
  </section>
}
