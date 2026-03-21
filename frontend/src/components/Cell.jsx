import { useState, useRef, useCallback } from 'react'

const PHASES = [
  { key: 'understanding', label: '🧠 Understanding' },
  { key: 'coding',        label: '✍️ Coding'        },
  { key: 'executing',     label: '⚙️ Executing'     },
  { key: 'insights',      label: '💡 Insights'      },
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
  isLast,
  onDone,
}) {
  const [phases,        setPhases]        = useState(initialPhaseState)
  const [understanding, setUnderstanding] = useState('')
  const [code,          setCode]          = useState('')
  const [insight,       setInsight]       = useState('')
  const [result,        setResult]        = useState(null)
  const [isRunning,     setIsRunning]     = useState(false)
  const [isDone,        setIsDone]        = useState(false)
  const [cellError,     setCellError]     = useState(null)
  const [openPanels,    setOpenPanels]    = useState({ understanding: true, code: false })

  const wsRef = useRef(null)

  const reset = () => {
    setPhases(initialPhaseState())
    setUnderstanding('')
    setCode('')
    setInsight('')
    setResult(null)
    setIsDone(false)
    setCellError(null)
    setOpenPanels({ understanding: true, code: false })
  }

  const run = useCallback(() => {
    if (!question.trim() || isRunning) return
    reset()
    setIsRunning(true)

    const ws = new WebSocket(`ws://${location.host}/ws/${fileId}`)
    wsRef.current = ws

    ws.onopen = () => {
      ws.send(JSON.stringify({ question }))
    }

    ws.onmessage = (event) => {
      const msg = JSON.parse(event.data)

      switch (msg.type) {
        case 'phase':
          setPhases((prev) => ({ ...prev, [msg.phase]: msg.status }))
          // Auto-collapse understanding panel once done
          if (msg.phase === 'understanding' && msg.status === 'done') {
            setOpenPanels((prev) => ({ ...prev, understanding: false }))
          }
          break

        case 'understanding_delta':
          setUnderstanding((prev) => prev + msg.content)
          break

        case 'code_delta':
          setCode((prev) => prev + msg.content)
          break

        case 'insight_delta':
          setInsight((prev) => prev + msg.content)
          break

        case 'result':
          setResult(msg)
          break

        case 'done':
          setIsDone(true)
          setIsRunning(false)
          ws.close()
          if (isLast) onDone()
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
  }, [question, fileId, isRunning, isLast, onDone])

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
      {(understanding || code || result || insight || cellError) && (
        <div className="cell-output">

          {/* Understanding panel */}
          {understanding && (
            <CollapsiblePanel
              label="🧠 Analysis Plan"
              open={openPanels.understanding}
              onToggle={() => togglePanel('understanding')}
              badge={isRunning && phases.understanding === 'active' ? 'thinking…' : null}
            >
              <div className="understanding-text">{understanding}</div>
            </CollapsiblePanel>
          )}

          {/* Code panel */}
          {code && (
            <CollapsiblePanel
              label="📝 Generated Code"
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

          {/* Insights */}
          {insight && (
            <div className="explanation">
              <div className="explanation-label">
                💡 {result?.error ? 'Guidance' : 'Insights'}
              </div>
              <div>{insight}</div>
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
