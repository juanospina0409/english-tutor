import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { ModeBadge } from './ModeBadge'

const groq = (cooldown_s = 0) => ({ name: 'groq', is_local: false, cooldown_s })
const ollama = { name: 'ollama', is_local: true, cooldown_s: 0 }

describe('ModeBadge', () => {
  it('shows cloud mode with the provider that answered', () => {
    render(<ModeBadge provider={{ name: 'groq', isLocal: false }} status={[groq(), ollama]} />)
    expect(screen.getByRole('status')).toHaveTextContent('☁️ Nube · groq')
  })

  it('shows local mode and when the cloud comes back', () => {
    render(<ModeBadge provider={{ name: 'ollama', isLocal: true }} status={[groq(42.3), ollama]} />)
    expect(screen.getByRole('status')).toHaveTextContent('💻 Local · ollama · nube en pausa, vuelve en 43 s')
  })

  it('explains local mode when no cloud keys are configured', () => {
    render(<ModeBadge provider={null} status={[ollama]} />)
    expect(screen.getByRole('status')).toHaveTextContent('💻 Local · sin claves de nube')
  })
})
