import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Provider } from 'react-redux'

import App from './App'
import { StartupGate } from './components/StartupGate'
import { makeStore } from './store'
import './styles.css'
import { initTheme } from './theme'

initTheme()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Provider store={makeStore()}>
      <StartupGate>
        <App />
      </StartupGate>
    </Provider>
  </StrictMode>,
)
