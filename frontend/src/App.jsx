import { useState } from 'react'
import FileUpload from './components/FileUpload'
import Notebook from './components/Notebook'

export default function App() {
  const [fileData, setFileData] = useState(null)

  return (
    <div className="app">
      {/* ── Header ── */}
      <header className="header">
        <div className="header-logo">
          <span className="header-icon">◈</span>
          <span className="header-title">Natural DS</span>
          <span className="header-subtitle">AI-Powered Data Analysis</span>
        </div>
        <div className="header-hint">
          Upload a dataset → ask questions in plain English → get instant insights
        </div>
      </header>

      {/* ── Body ── */}
      <div className="body">
        {/* Left sidebar */}
        <aside className="sidebar">
          <FileUpload onUpload={setFileData} currentFile={fileData} />
        </aside>

        {/* Main notebook area */}
        <main className="content">
          {fileData ? (
            <Notebook fileId={fileData.file_id} />
          ) : (
            <EmptyState />
          )}
        </main>
      </div>
    </div>
  )
}

function EmptyState() {
  return (
    <div className="empty-state">
      <div className="empty-icon">📊</div>
      <h2>Upload a dataset to get started</h2>
      <p>
        Drag & drop a <strong>CSV</strong> or <strong>Excel</strong> file in the
        sidebar, then ask questions like:
      </p>
      <ul className="empty-examples">
        <li>"Create a histogram chart by age"</li>
        <li>"Show the top 10 customers by revenue"</li>
        <li>"Plot monthly sales trend with a line chart"</li>
        <li>"What is the correlation between price and quantity?"</li>
        <li>"Show a box plot of salary by department"</li>
      </ul>
    </div>
  )
}
