import { useState, type FormEvent } from 'react'

interface Props {
  onUpload: (file: File) => Promise<void>
}

export default function UploadForm({ onUpload }: Props) {
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!file || busy) return
    setBusy(true)
    setError(null)
    try {
      await onUpload(file)
    } catch (uploadError) {
      setError(uploadError instanceof Error ? uploadError.message : 'Upload failed.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section aria-labelledby="upload-title">
      <h2 id="upload-title">Extraction preview</h2>
      <form onSubmit={submit}>
        <label htmlFor="document-file">Choose a DOCX, PDF, Markdown, or TXT file</label>
        <input
          id="document-file"
          type="file"
          accept=".docx,.pdf,.md,.txt"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
        />
        <button type="submit" disabled={!file || busy}>{busy ? 'Reading…' : 'Preview text'}</button>
      </form>
      {error && <p role="alert">{error}</p>}
    </section>
  )
}
