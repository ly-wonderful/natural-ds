import { useState, useRef, useCallback } from 'react'

const PHASES = [
  { key: 'understanding', label: '🧠 Understanding' },
  { key: 'coding',        label: '✍️ Coding'        },
  { key: 'executing',     label: '⚙️ Executing'    },
  { key: 'explaining',    label: '💡 Insights'      },
]

const initialPhaseState = () =>
  Object.fromEntries(PHASES.map(({ key }) => [key, 'idle']))

export default function Cell({
  cellNum,
  fileId,
  question,
  onQuestionChange,
  onDelete,
  canDelete,
}) {
  const [phases,        setPhases]        = useState(initialPhaseState)
  const [phaseContent,  setPhaseContent]  = useState({})
  const [code,          setCode]          = useState('')
  const [result,        setResult]        = useState(null)
  const [isRunning,     setIsRunning]     = useState(false)
  const [isDone,        setIsDone]        = useState(false)
  const [cellError,     setCellError]     = useState(null)
  const [openPanels,    setOpenPanels]    = useState({ understanding: false, code: true })

  const wsRef = useRef(null)

  const reset = () => {
    setPhases(initialPhaseState())
    setPhaseContent({})
    setCode('')
    setResult(null)
    setIsDone(false)
    setCellError(null)
  }

  const run = useCallback(() => {
    if (!question.trim() || isRunning) return
    reset()
    setIsRunning(true)

    const ws = new WebSocket(`ws://localhost:8000/ws/${fileId}`)
    wsRef.current = ws

    ws.onopen = () => {
      ws.send(JSON.stringify({ question }))
    }

    ws.onmessage = (event) => {
      const msg = JSON.parse(event.data)

      switch (msg.type) {
        case 'phase':
          setPhases((prev) => ({ ...prev, [msg.phase]: msg.status }))
          if (msg.content) {
            setPhaseContent((prev) => ({ ...prev, [msg.phase]: msg.content }))
          }
          if (msg.status === 'start' && msg.phase === 'understanding') {
            setOpenPanels((prev) => ({ ...prev, understanding: true }))
          }
          break

        case 'code_delta':
          setCode((prev) => prev + msg.content)
          break

        case 'result':
          setResult(msg)
          break

        case 'done':
          setIsDone(true)
          setIsRunning(false)
          ws.close()
          break

        case 'error':
          setCellError(msg.message)
          setIsRunning(false)
          ws.close()
          break

        default:
          break
      }
    }

    ws.onerror = () => {
      setCellError('WebSocket connection error. Is the backend running?')
      setIsRunning(false)
    }

    ws.onclose = () => {
      setIsRunning(false)
    }
  }, [question, fileId, isRunning])

  const handleKeyDown = (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
      e.preventDefault()
      run()
    }
  }

  const togglePanel = (key) =>
    setOpenPanels((prev) => ({ ...prev, [key]: !prev[key] }))

  const cellStatus = cellError ? 'error' : isDone ? 'done' : isRunning ? 'running' : ''

  return (
    <div className={`cell ${cellStatus}`}>
      {/* Header */}
      <div className="cell-header">
        <span className="cell-num">In [{cellNum}]</span>
        <div className="cell-actions">
          <button
            className={`btn-run ${isRunning ? 'running' : ''}`}
            onClick={run}
            disabled={isRunning || !question.trim()}
            title="Run (Ctrl+Enter)"
          >
            {isRunning ? (
              <>
                <div className="spinner" style={{ borderColor: '#fff', borderTopColor: '#c2410c' }} />
                Running…
              </>
            ) : (
              <>▶ Run</>
            )}
          </button>
          {canDelete && (
            <button className="btn-delete" onClick={onDelete} title="Delete cell">
              ✕
            </button>
          )}
        </div>
      </div>

      {/* Input */}
      <div className="cell-input">
        <textarea
          className="cell-textarea"
          placeholder="Ask anything about your data… e.g. &quot;Create a histogram chart by age&quot; (Ctrl+Enter to run)"
          value={question}
          onChange={(e) => onQuestionChange(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={isRunning}
          rows={3}
        />
      </div>

      {/* Phase bar — only visible once running starts */}
      {(isRunning || isDone || cellError) && (
        <PhaseBar phases={phases} />
      )}

      {/* Output */}
      {(code || result || phaseContent.understanding || phaseContent.explaining || cellError) && (
        <div className="cell-output">

          {/* Understanding panel */}
          {phaseContent.understanding && (
            <CollapsiblePanel
              label="🧠 Understanding"
              color="#6366f1"
              open={openPanels.understanding}
              onToggle={() => togglePanel('understanding')}
            >
              <p className="understanding-text">{phaseContent.understanding}</p>
            </CollapsiblePanel>
          )}

          {/* Code panel */}
          {code && (
            <CollapsiblePanel
              label="📝 Generated Code"
              color="#0891b2"
              open={openPanels.code}
              onToggle={() => togglePanel('code')}
              badge={isRunning && phases.coding === 'active' ? 'streaming…' : null}
            >
              <div className="code-block">
                <pre className={phases.coding === 'active' ? 'code-streaming' : ''}>
                  {code}
                </pre>
              </div>
            </CollapsiblePanel>
          )}

          {/* Execution error */}
          {result?.error && (
            <div className="result-error">
              <div className="result-error-title">⚠ Execution Error</div>
              <div className="result-error-msg">{result.error}</div>
            </div>
          )}

          {/* Figures */}
          {result?.figures?.length > 0 && (
            <div className="result-figures">
              {result.figures.map((b64, i) => (
                <div key={i} className="result-figure">
                  <img
                    src={`data:image/png;base64,${b64}`}
                    alt={`Figure ${i + 1}`}
                  />
                </div>
              ))}
            </div>
          )}

          {/* Text output */}
          {result?.text?.trim() && (
            <div className="result-text">{result.text}</div>
          )}

          {/* HTML tables from `result` variable */}
          {result?.html_tables?.map((html, i) => (
            <div
              key={i}
              className="result-table-wrap"
              dangerouslySetInnerHTML={{ __html: html }}
            />
          ))}

          {/* Explanation */}
          {phaseContent.explaining && (
            <div className="explanation">
              <div className="explanation-label">💡 Insight</div>
              {phaseContent.explaining}
            </div>
          )}

          {/* Connection / runtime error */}
          {cellError && (
            <div className="result-error">
              <div className="result-error-title">⚠ Error</div>
              <div className="result-error-msg">{cellError}</div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

/* ── Phase bar ────────────────────────────────────────────────────────────── */
function PhaseBar({ phases }) {
  return (
    <div className="phase-bar">
      {PHASES.map(({ key, label }, i) => {
        const status = phases[key]
        return (
          <>
            {i > 0 && <span key={`arrow-${key}`} className="phase-arrow">›</span>}
            <span key={key} className={`phase-chip ${status}`}>
              {status === 'active' && <div className="spinner" />}
              {status === 'done'   && '✓ '}
              {label}
            </span>
          </>
        )
      })}
    </div>
  )
}

/* ── Collapsible panel ────────────────────────────────────────────────────── */
function CollapsiblePanel({ label, open, onToggle, children, badge }) {
  return (
    <div className="panel">
      <div className="panel-header" onClick={onToggle}>
        <span className="panel-label">
          {label}
          {badge && (
            <span style={{ fontSize: 10, color: '#c2410c', fontStyle: 'italic' }}>
              {badge}
            </span>
          )}
        </span>
        <span className="panel-toggle">{open ? '▲' : '▼'}</span>
      </div>
      {open && <div className="panel-body">{children}</div>}
    </div>
  )
}
