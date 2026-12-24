// The reading machine: eSpeak NG, which knows the spelling rules of about 100 languages. It turns
// written text into the sounds a reader of one language would make, and can say them.
import start from './voice/espeak-ng.js';

// `fetchFile(name)` returns the bytes of a file of ../voice. The package expects one buffer with
// all its files; it gets an empty one in which only the languages in use are filled in. Its files
// are views into that buffer, so the long Russian word list can be put in later.
export async function openVoice(index, fetchFile) {
  const all = new Uint8Array(index.size);
  const bundle = await fetchFile('bundle.bin');
  let at = 0;
  for (const [begin, length] of index.pieces) {
    all.set(bundle.subarray(at, at + length), begin);
    at += length;
  }
  const module = await start({ getPreloadedPackage: () => all.buffer, print() {}, printErr() {} });
  const worker = new module.eSpeakNGWorker();
  const decoder = new TextDecoder();
  let current = '';
  let russian;

  const use = (code) => {
    if (code === current) return;
    if (worker.set_voice(code, '', 0, 0, 0) !== 0) throw new Error('no voice for ' + code);
    current = code;
  };

  return {
    rate: worker.get_samplerate(),
    /** Loads the 5 MB that know where Russian names are stressed. */
    knowRussian() {
      russian ??= fetchFile('russian.bin').then((bytes) => {
        all.set(bytes, index.russian);
        current = '';
      });
      return russian;
    },
    /** The sounds a reader of `code` makes of `text`, one name, as IPA with _ between sounds. */
    read(code, text) {
      use(code);
      const from = worker.convert_to_phonemes(text, true).ptr;
      let to = from;
      while (module.HEAPU8[to]) to++;
      return decoder.decode(module.HEAPU8.slice(from, to));
    },
    /** The same as sound: 16-bit samples. */
    say(code, text, rate = 130) {
      use(code);
      worker.set_rate(rate);
      const parts = [];
      worker.synthesize(text, (samples) => { if (samples) parts.push(samples); });
      const whole = new Int16Array(parts.reduce((n, p) => n + p.length, 0));
      let offset = 0;
      for (const part of parts) { whole.set(part, offset); offset += part.length; }
      return whole;
    },
  };
}
