import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Provider } from 'react-redux'

import App from './App'
import { rememberAndroidApp } from './android'
import { AuthGate } from './components/AuthGate'
import { StartupGate } from './components/StartupGate'
import { makeStore } from './store'
import './styles.css'
import { initTheme } from './theme'

initTheme()
rememberAndroidApp()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Provider store={makeStore()}>
      <AuthGate>
        <StartupGate>
          <App />
        </StartupGate>
      </AuthGate>
    </Provider>
  </StrictMode>,
)
