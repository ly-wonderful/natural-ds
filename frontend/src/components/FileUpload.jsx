import { useState, useRef } from 'react'

export default function FileUpload({ onUpload, currentFile }) {
  const [dragging, setDragging] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const inputRef = useRef()

  async function handleFile(file) {
    if (!file) return
    setLoading(true)
    setError(null)

    const formData = new FormData()
    formData.append('file', file)

    try {
      const res = await fetch('/upload', { method: 'POST', body: formData })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || 'Upload failed')
      onUpload(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const onDrop = (e) => {
    e.preventDefault()
    setDragging(false)
    handleFile(e.dataTransfer.files[0])
  }

  if (currentFile) {
    return (
      <div>
        {/* Current file card */}
        <div className="file-card">
          <div className="file-card-header">
            <span className="file-card-icon">📄</span>
            <div>
              <div className="file-card-name">{currentFile.filename}</div>
              <div className="file-card-meta">
                {currentFile.rows.toLocaleString()} rows · {currentFile.columns_count} columns
              </div>
            </div>
          </div>
          <span
            className="file-card-change"
            onClick={() => { onUpload(null); inputRef.current?.click() }}
          >
            ↺ Upload different file
          </span>
          <input
            ref={inputRef}
            type="file"
            accept=".csv,.xlsx,.xls"
            onChange={(e) => handleFile(e.target.files[0])}
          />
        </div>

        {/* Column list */}
        <div className="columns-section">
          <h4>Columns ({currentFile.columns.length})</h4>
          {currentFile.columns.map((col) => (
            <div key={col.name} className="column-item">
              <span className="column-name">{col.name}</span>
              <DtypeBadge dtype={col.dtype} />
            </div>
          ))}
        </div>

        {/* Preview */}
        {currentFile.preview?.length > 0 && (
          <div className="preview-section">
            <h4>Preview</h4>
            <div className="preview-scroll">
              <table className="preview-table">
                <thead>
                  <tr>
                    {Object.keys(currentFile.preview[0]).map((k) => (
                      <th key={k}>{k}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {currentFile.preview.map((row, i) => (
                    <tr key={i}>
                      {Object.values(row).map((v, j) => (
                        <td key={j}>{v == null ? '' : String(v)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    )
  }

  return (
    <div>
      <div
        className={`upload-zone ${dragging ? 'dragging' : ''}`}
        onClick={() => inputRef.current?.click()}
        onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".csv,.xlsx,.xls"
          onChange={(e) => handleFile(e.target.files[0])}
        />
        <div className="upload-icon">{loading ? '⏳' : '📂'}</div>
        <div className="upload-label">
          {loading ? 'Uploading…' : 'Click or drag & drop'}
        </div>
        <div className="upload-hint">Supports CSV, Excel (.xlsx, .xls)</div>
      </div>

      {error && (
        <div className="result-error" style={{ marginTop: 8 }}>
          <div className="result-error-title">Upload error</div>
          <div className="result-error-msg">{error}</div>
        </div>
      )}
    </div>
  )
}

function DtypeBadge({ dtype }) {
  let cls = 'dtype-other'
  if (/int|float/.test(dtype))  cls = 'dtype-number'
  else if (/object|string/.test(dtype)) cls = 'dtype-text'
  else if (/datetime/.test(dtype))      cls = 'dtype-date'
  else if (/bool/.test(dtype))          cls = 'dtype-bool'

  const label = dtype
    .replace('64', '').replace('32', '')
    .replace('datetime', 'date')
    .replace('object', 'text')

  return <span className={`column-dtype ${cls}`}>{label}</span>
}
