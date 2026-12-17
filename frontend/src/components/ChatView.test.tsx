import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { ChatView } from './ChatView'

describe('ChatView', () => {
  afterEach(() => {
    delete (Element.prototype as Partial<Element>).scrollIntoView
  })

  it('survives a scrollIntoView that returns a Promise (as current Edge does)', () => {
    const scroll = vi.fn(() => Promise.resolve())
    Element.prototype.scrollIntoView = scroll as unknown as Element['scrollIntoView']
    const { rerender, unmount } = render(<ChatView messages={[]} thinking={false} />)
    rerender(<ChatView messages={[{ id: 1, role: 'user', text: 'Hi' }]} thinking />)
    expect(screen.getByText('Hi')).toBeInTheDocument()
    expect(scroll).toHaveBeenCalled()
    expect(() => unmount()).not.toThrow()
  })
})
