/**
 * Plays the tutor's reply sentence by sentence as the clips arrive, and can replay the
 * whole last reply at normal speed or slower (pitch is preserved by the browser).
 *
 * "Speaking" lasts from the first sentence until the reply is complete (endReply) and its
 * last clip has played, so short gaps while the next sentence is synthesised do not count
 * as the tutor having finished.
 */
export class TutorPlayer {
  private clips: string[] = []
  private next = 0
  private playing = false
  private awaitingMore = false // the server is still sending sentences of this reply
  private stopped = false // stopped by the learner: late sentences of this reply stay silent
  private speaking = false
  private rate = 1
  private readonly audio: HTMLAudioElement

  constructor(
    private readonly onSpeaking: (speaking: boolean) => void = () => {},
    audio?: HTMLAudioElement,
  ) {
    this.audio = audio ?? new Audio()
    this.audio.preservesPitch = true
    this.audio.onended = () => this.playFrom(this.next)
  }

  get hasReply(): boolean {
    return this.clips.length > 0
  }

  newReply(): void {
    this.stop()
    this.clips.forEach((url) => URL.revokeObjectURL(url))
    this.clips = []
    this.next = 0
    this.rate = 1
    this.stopped = false
  }

  enqueue(wav: Blob): void {
    this.clips.push(URL.createObjectURL(wav))
    if (this.stopped) return
    this.awaitingMore = true
    if (!this.playing) this.playFrom(this.next)
  }

  /** The server sent the last sentence of this reply. */
  endReply(): void {
    this.awaitingMore = false
    this.update()
  }

  replay(rate: number): void {
    if (!this.hasReply) return
    this.stop()
    this.stopped = false
    this.rate = rate
    this.playFrom(0)
  }

  stop(): void {
    this.audio.pause()
    this.stopped = true
    this.playing = false
    this.awaitingMore = false
    this.update()
  }

  private playFrom(index: number): void {
    if (index >= this.clips.length) {
      this.playing = false
      this.update()
      return
    }
    this.next = index + 1
    this.audio.src = this.clips[index]
    this.audio.playbackRate = this.rate
    this.playing = true
    this.update()
    this.audio.play().catch(() => {
      this.playing = false
      this.update()
    })
  }

  private update(): void {
    const speaking = this.playing || (this.awaitingMore && !this.stopped)
    if (speaking === this.speaking) return
    this.speaking = speaking
    this.onSpeaking(speaking)
  }
}
