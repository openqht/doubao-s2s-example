/**
 * AudioWorklet processor: captures microphone PCM, resamples from the
 * browser's native rate (typically 48 kHz) down to 16 kHz, converts
 * Float32 -> Int16 little-endian, and posts the result to the main thread.
 *
 * Also computes an RMS volume level (~10 Hz) for the UI meter.
 */
class AudioCaptureProcessor extends AudioWorkletProcessor {
  constructor(options) {
    super();
    this.inputRate = options.processorOptions?.sampleRate || 48000;
    this.outputRate = 16000;
    this.ratio = this.inputRate / this.outputRate;
    this.resampleIdx = 0;
    this.volumeAccum = 0;
    this.volumeCount = 0;
    this.volumeTimer = 0;
  }

  process(inputs) {
    const chan = inputs[0]?.[0];
    if (!chan || chan.length === 0) return true;

    const resampled = [];
    for (let i = 0; i < chan.length; i++) {
      this.volumeAccum += chan[i] * chan[i];
      this.volumeCount++;
    }

    /* nearest-neighbour resample to 16 kHz */
    while (this.resampleIdx < chan.length) {
      const idx = Math.min(Math.floor(this.resampleIdx), chan.length - 1);
      resampled.push(chan[idx]);
      this.resampleIdx += this.ratio;
    }
    this.resampleIdx -= chan.length;

    if (resampled.length > 0) {
      const buf = new ArrayBuffer(resampled.length * 2);
      const view = new DataView(buf);
      for (let i = 0; i < resampled.length; i++) {
        const s = Math.max(-1, Math.min(1, resampled[i]));
        view.setInt16(i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
      }
      this.port.postMessage({ type: "audio", buffer: buf }, [buf]);
    }

    this.volumeTimer += chan.length;
    if (this.volumeTimer >= this.inputRate / 10) {
      const rms = this.volumeCount > 0
        ? Math.sqrt(this.volumeAccum / this.volumeCount)
        : 0;
      this.port.postMessage({ type: "volume", level: rms });
      this.volumeAccum = 0;
      this.volumeCount = 0;
      this.volumeTimer = 0;
    }

    return true;
  }
}

registerProcessor("audio-capture-processor", AudioCaptureProcessor);
