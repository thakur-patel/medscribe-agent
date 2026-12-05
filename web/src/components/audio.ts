/**
 * Decode any audio the browser can play (webm/opus from Chrome, mp4 from Safari, mp3, ogg...)
 * and re-encode it as 16 kHz mono 16-bit WAV, which the transcription model accepts.
 * A 5-minute consultation is about 10 MB.
 */
export async function decodeAudio(source: Blob): Promise<AudioBuffer> {
  const ctx = new AudioContext();
  try {
    return await ctx.decodeAudioData(await source.arrayBuffer());
  } finally {
    void ctx.close();
  }
}

/** Cut [start, end) seconds out of a decoded recording as 16 kHz mono WAV, with its loudness. */
export async function sliceWav16k(decoded: AudioBuffer, start = 0, end = decoded.duration): Promise<Blob> {
  return (await sliceWithLevel(decoded, start, end)).blob;
}

/** Root-mean-square level, 0 to 1. Room noise is around 0.002 to 0.008; speech is above 0.01. */
export async function sliceWithLevel(
  decoded: AudioBuffer,
  start: number,
  end: number,
): Promise<{ blob: Blob; rms: number }> {
  const rate = 16000;
  const length = Math.max(1, Math.ceil((end - start) * rate));
  const offline = new OfflineAudioContext(1, length, rate);
  const node = offline.createBufferSource();
  node.buffer = decoded;
  node.connect(offline.destination); // mixing down to mono happens here
  node.start(0, start, end - start);
  const samples = (await offline.startRendering()).getChannelData(0);

  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const text = (offset: number, s: string) => [...s].forEach((c, i) => view.setUint8(offset + i, c.charCodeAt(0)));
  text(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  text(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  text(36, "data");
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((s, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 0x7fff, true));
  let sum = 0;
  samples.forEach((v) => (sum += v * v));
  return { blob: new Blob([buffer], { type: "audio/wav" }), rms: Math.sqrt(sum / samples.length) };
}

export async function toWav16k(source: Blob): Promise<Blob> {
  return sliceWav16k(await decodeAudio(source));
}
