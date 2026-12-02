import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import { backendAnalysis } from './live/backendService'
import './styles.css'
import './components/primitives/controls.css'
import './components/workspace.css'

const root = document.getElementById('root')
if (!root) throw new Error('CekDulu tidak dapat dimuat.')

createRoot(root).render(<StrictMode><App service={backendAnalysis} /></StrictMode>)
