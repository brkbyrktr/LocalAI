/* Anti-aliased AudioWorkletProcessor capturing clean 16 kHz mono PCM16 off the main UI thread.
 * Uses boxcar low-pass averaging across each 48k->16k (or 44.1k->16k) input bucket so high-frequency
 * Turkish sibilants (s, ş, z, ç, k, t) do not alias back into the speech band as distortion.
 */

class LocalAIPCMProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this._targetRate = 16000;
    this._frameSamples = 320; // 20 ms @ 16 kHz
    this._out = new Int16Array(this._frameSamples);
    this._outIdx = 0;
    this._ratio = sampleRate / this._targetRate;
    this._bucketSum = 0;
    this._bucketCount = 0;
    this._phase = 0;
    this._prevHpIn = 0;
    this._prevHpOut = 0;
  }

  process(inputs) {
    const input = inputs[0];
    if (!input || !input[0] || !input[0].length) return true;
    const chan = input[0];

    let sq = 0;
    for (let i = 0; i < chan.length; i++) {
      const x = chan[i];
      sq += x * x;
      // Gentle 1-pole DC blocker (~30 Hz high-pass) to keep quiet laptop mics centered
      const y = x - this._prevHpIn + 0.995 * this._prevHpOut;
      this._prevHpIn = x;
      this._prevHpOut = y;

      this._bucketSum += y;
      this._bucketCount += 1;
      this._phase += 1;

      if (this._phase >= this._ratio) {
        this._phase -= this._ratio;
        const avg = this._bucketCount > 0 ? this._bucketSum / this._bucketCount : y;
        this._bucketSum = 0;
        this._bucketCount = 0;
        const clamped = Math.max(-1, Math.min(1, avg));
        this._out[this._outIdx++] = clamped < 0 ? Math.round(clamped * 0x8000) : Math.round(clamped * 0x7fff);
        if (this._outIdx >= this._frameSamples) {
          const copy = this._out.slice();
          this._outIdx = 0;
          const rms = Math.sqrt(sq / chan.length);
          this.port.postMessage({ pcm: copy.buffer, rms }, [copy.buffer]);
        }
      }
    }
    return true;
  }
}

registerProcessor("localai-pcm-processor", LocalAIPCMProcessor);
