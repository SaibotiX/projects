// How it works, in plain words, and the sources.
import { h } from './common.js';

const link = (href, text) => h('a', { href, rel: 'noreferrer', target: '_blank' }, text);

export function showAbout(main) {
  main.append(h('h1', {}, 'How it works'),
    h('p', {}, 'A dictionary wants the spelling, and the spelling is just what you do not have. Earwitness turns the question round. It takes your scribble as the statement of a witness: honest, but heard through ears that grew up with another language.'),
    h('p', {}, 'It reads your letters the way somebody from your country would mean them, weighs how easily each sound is taken for another, and searches for words that together could have sounded like that, wherever one ends and the next begins. Of all that fits it prefers what people often say.'),
    h('p', {}, 'When you confirm a line, it remembers which letters you used for which sounds. That is all it learns, it stays in this browser, and it makes the next answer better.'),
    h('h2', {}, 'What it cannot do'),
    h('p', {}, 'It knows about 35,000 to 45,000 words a language and few names of people and places. Dialects are beyond it. The longer the stretch you remember, the better the answer; a single short word is often a toss-up. It never says no: when what you heard was another language, it still finds something. For a doctor, a contract or a court, ask the person to write it down.'),
    h('p', {}, 'The meanings of single words are dictionary entries, not a translation of the sentence. A translated sentence appears only when somebody has translated exactly that one.'),
    h('h2', {}, 'Whose work it stands on'),
    h('ul', {},
      h('li', {}, 'Sentences, translations and recordings: ', link('https://tatoeba.org', 'Tatoeba'), ', by its contributors, CC BY 2.0 France for the texts; each recording names its speaker and licence. Which words follow which was counted from them.'),
      h('li', {}, 'Meanings: ', link('https://en.wiktionary.org', 'English Wiktionary'), ', by its contributors, CC BY-SA 4.0, extracted by ', link('https://kaikki.org', 'kaikki.org'), ' and shortened here.'),
      h('li', {}, 'The speaking voice, and the sounds of each word: ', link('https://github.com/espeak-ng/espeak-ng', 'eSpeak NG'), ', GPL 3, in the packaging of the Echogarden project.'),
      h('li', {}, 'Typefaces: Atkinson Hyperlegible and Shantell Sans, SIL Open Font License.')));
}
