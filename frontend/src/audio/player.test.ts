import { beforeEach, describe, expect, it, vi } from 'vitest'

import { TutorPlayer } from './player'

class FakeAudio {
  src = ''
  playbackRate = 1
  preservesPitch = false
  played: Array<[string, number]> = []
  onended: (() => void) | null = null
  play() { this.played.push([this.src, this.playbackRate]); return Promise.resolve() }
  pause() {}
  end() { this.onended?.() }
}

let n = 0
beforeEach(() => {
  n = 0
  vi.stubGlobal('URL', { createObjectURL: () => `clip${n++}`, revokeObjectURL: () => {} })
})

function setup() {
  const audio = new FakeAudio()
  const speaking: boolean[] = []
  const player = new TutorPlayer((s) => speaking.push(s), audio as unknown as HTMLAudioElement)
  return { audio, speaking, player }
}

describe('TutorPlayer', () => {
  it('plays sentences in order as they arrive, keeping pitch', () => {
    const { audio, speaking, player } = setup()
    player.enqueue(new Blob(['a']))
    player.enqueue(new Blob(['b'])) // arrives while the first is playing
    audio.end()
    audio.end()
    player.endReply()
    expect(audio.played).toEqual([['clip0', 1], ['clip1', 1]])
    expect(audio.preservesPitch).toBe(true)
    expect(speaking).toEqual([true, false])
  })

  it('keeps speaking through the gap while the next sentence is synthesised', () => {
    const { audio, speaking, player } = setup()
    player.enqueue(new Blob(['a']))
    audio.end() // gap: sentence 2 not here yet
    expect(speaking).toEqual([true])
    player.enqueue(new Blob(['b']))
    player.endReply()
    expect(speaking).toEqual([true])
    audio.end()
    expect(audio.played.map(([src]) => src)).toEqual(['clip0', 'clip1'])
    expect(speaking).toEqual([true, false])
  })

  it('stopping ends speaking at once, even with sentences still coming', () => {
    const { speaking, player } = setup()
    player.enqueue(new Blob(['a']))
    player.stop()
    expect(speaking).toEqual([true, false])
  })

  it('replays the whole last reply at 0.75x', () => {
    const { audio, player } = setup()
    player.enqueue(new Blob(['a']))
    player.enqueue(new Blob(['b']))
    audio.end(); audio.end()
    player.replay(0.75)
    audio.end()
    expect(audio.played.slice(2)).toEqual([['clip0', 0.75], ['clip1', 0.75]])
  })

  it('a stopped reply stays stopped and a new reply plays at normal speed', () => {
    const { audio, player } = setup()
    player.enqueue(new Blob(['a']))
    player.replay(0.75)
    player.stop()
    player.enqueue(new Blob(['late'])) // late sentence of the stopped reply
    expect(audio.played.at(-1)).toEqual(['clip0', 0.75])
    player.newReply()
    player.enqueue(new Blob(['c']))
    expect(audio.played.at(-1)).toEqual(['clip2', 1])
  })
})
