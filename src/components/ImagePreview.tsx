import { useEffect, useState } from 'react'

export function ImagePreview({ file }: { file: File }) {
  const [preview, setPreview] = useState<{ file: File; src: string }>()

  useEffect(() => {
    const url = URL.createObjectURL(file)
    setPreview({ file, src: url })
    return () => URL.revokeObjectURL(url)
  }, [file])

  return preview?.file === file && (
    <img className="image-preview" src={preview.src} alt="Pratinjau gambar yang dipilih" decoding="async" />
  )
}
