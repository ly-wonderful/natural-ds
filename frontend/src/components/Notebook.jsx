import { useState, useCallback } from 'react'
import Cell from './Cell'

let nextId = 1

function makeCell() {
  return { id: nextId++, question: '' }
}

export default function Notebook({ fileId }) {
  const [cells, setCells] = useState([makeCell()])

  const addCell = useCallback(() => {
    setCells((prev) => [...prev, makeCell()])
  }, [])

  const deleteCell = useCallback((id) => {
    setCells((prev) => prev.length > 1 ? prev.filter((c) => c.id !== id) : prev)
  }, [])

  const appendCell = useCallback(() => {
    setCells((prev) => [...prev, makeCell()])
  }, [])

  const updateQuestion = useCallback((id, question) => {
    setCells((prev) => prev.map((c) => c.id === id ? { ...c, question } : c))
  }, [])

  return (
    <div className="notebook">
      <div className="notebook-toolbar">
        <div className="notebook-title">Notebook</div>
        <button className="btn-add-cell" onClick={addCell}>
          + Add Cell
        </button>
      </div>

      {cells.map((cell, index) => (
        <Cell
          key={cell.id}
          cellNum={index + 1}
          fileId={fileId}
          question={cell.question}
          onQuestionChange={(q) => updateQuestion(cell.id, q)}
          onDelete={() => deleteCell(cell.id)}
          canDelete={cells.length > 1}
          isLast={index === cells.length - 1}
          onDone={appendCell}
        />
      ))}
    </div>
  )
}
