import type { NormalizedDocument } from '../api/types'

interface Props {
  document: NormalizedDocument | null
}

export default function ExtractionPreview({ document }: Props) {
  if (!document) return null
  return (
    <section aria-labelledby="preview-title">
      <h2 id="preview-title">Extracted content</h2>
      <p>Confidence: {document.extraction_confidence}. {document.stats.block_count} blocks, {document.stats.character_count} characters.</p>
      {document.warnings.length > 0 && (
        <div aria-label="Extraction warnings">
          <h3>Warnings</h3>
          <ul>{document.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>
        </div>
      )}
      <ol>
        {document.blocks.map((block) => (
          <li key={block.id} data-kind={block.kind}>
            <span>{block.section_path.join(' › ')}</span>
            {block.page !== null && <span> · Page {block.page}</span>}
            <p>{block.text}</p>
          </li>
        ))}
      </ol>
    </section>
  )
}
