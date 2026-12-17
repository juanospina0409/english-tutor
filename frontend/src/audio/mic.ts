export type FrameHandler = (pcm16: ArrayBuffer) => void
export type StopMic = () => void

/**
 * Opens the microphone as 16 kHz mono PCM16 frames of 512 samples.
 * The browser resamples to the 16 kHz context (Edge/Chrome); echo cancellation keeps
 * the tutor's voice out of the mic as much as the browser can.
 */
export async function openMic(onFrame: FrameHandler): Promise<StopMic> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  })
  const context = new AudioContext({ sampleRate: 16000 })
  await context.audioWorklet.addModule('/pcm-worklet.js')
  const source = context.createMediaStreamSource(stream)
  const node = new AudioWorkletNode(context, 'pcm-capture')
  node.port.onmessage = (event: MessageEvent<ArrayBuffer>) => onFrame(event.data)
  source.connect(node)
  node.connect(context.destination) // keeps the graph running; the node outputs silence
  return () => {
    node.port.onmessage = null
    source.disconnect()
    node.disconnect()
    stream.getTracks().forEach((track) => track.stop())
    void context.close()
  }
}
