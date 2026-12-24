// Two knocks on wood, made on the spot: paint sounds hollow, a house sounds full.

let context;

function knock(at, solid) {
  const c = context, gain = c.createGain(), tone = c.createOscillator();
  tone.frequency.setValueAtTime(solid ? 130 : 420, at);
  tone.frequency.exponentialRampToValueAtTime(solid ? 62 : 290, at + 0.08);
  gain.gain.setValueAtTime(solid ? 0.8 : 0.28, at);
  gain.gain.exponentialRampToValueAtTime(0.001, at + (solid ? 0.2 : 0.09));
  tone.connect(gain).connect(c.destination);
  tone.start(at); tone.stop(at + 0.25);
  const noise = c.createBufferSource(), band = c.createBiquadFilter(), touch = c.createGain();
  noise.buffer = c.createBuffer(1, c.sampleRate * 0.03, c.sampleRate);
  noise.buffer.getChannelData(0).forEach((_, i, d) => { d[i] = (Math.random() * 2 - 1) * (1 - i / d.length); });
  band.type = 'bandpass'; band.frequency.value = solid ? 300 : 1300;
  touch.gain.value = solid ? 0.5 : 0.35;
  noise.connect(band).connect(touch).connect(c.destination);
  noise.start(at);
}

export function knockTwice(solid) {
  try {
    context ??= new AudioContext();
    context.resume();
    knock(context.currentTime + 0.01, solid);
    knock(context.currentTime + 0.17, solid);
  } catch { /* a browser without sound still shows everything */ }
}
