import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import UploadForm from './UploadForm'

describe('UploadForm', () => {
  it('passes the selected file to the preview action', async () => {
    const onUpload = vi.fn().mockResolvedValue(undefined)
    render(<UploadForm onUpload={onUpload} limits={null} />)
    const file = new File(['# Brief'], 'brief.md', { type: 'text/markdown' })

    fireEvent.change(screen.getByLabelText(/Choose a DOCX/), { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: 'Preview text' }))

    await waitFor(() => expect(onUpload).toHaveBeenCalledWith(file, 'UNKNOWN'))
  })

  it('shows an upload error without rendering it as markup', async () => {
    const onUpload = vi.fn().mockRejectedValue(new Error('<bad file>'))
    render(<UploadForm onUpload={onUpload} limits={null} />)
    fireEvent.change(screen.getByLabelText(/Choose a DOCX/), {
      target: { files: [new File(['bad'], 'bad.txt')] },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Preview text' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('<bad file>')
    expect(screen.queryByText('bad file', { selector: 'b' })).not.toBeInTheDocument()
  })
})
