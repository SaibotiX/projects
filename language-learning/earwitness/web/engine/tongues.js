// The languages that can be heard: how people really say what the dictionary spells out.
// Each entry of `run`: the words | their sounds when said fast, one or more ways, in the signs of
// sounds.js | what to tell the reader (optional). `also` makes a further way to say a word.

const list = (text) => text.trim().split('\n').map((line) => {
  const [words, sounds, note] = line.split('|').map((x) => x.trim());
  return { words: words.split(' '), sounds: sounds.split(' ').map((s) => (s === '-' ? '' : s)), note: note ?? '' };
});

export const tongues = {
  fr: {
    name: 'French', own: 'français', voice: 'fr', ask: 'C’est ça que vous avez dit ?', yes: 'Oui', no: 'Non',
    // Consonants that are written, silent, and wake up before a vowel: les amis = lay-zah-mee.
    linking: { s: 'z', x: 'z', z: 'z', t: 't', d: 't', n: 'n' },
    // Words often left out in speech, though a correct sentence has them.
    dropped: ['ne', "n'"],
    unwritten: { ə: 0.5, r: 1.6, l: 2.2, ɥ: 2, j: 2.4 },
    also: [[/(.)[rl]ə?$/, (s) => s.replace(/([ptkbdɡfv])[rl]ə?$/, '$1'), 0.8]],
    fixed: { "j'": 'ʒ', "l'": 'l', "d'": 'd', "m'": 'm', "t'": 't', "s'": 's', "n'": 'n', "c'": 's', "qu'": 'k', "lorsqu'": 'lɔrsk', "jusqu'": 'ʒysk', "puisqu'": 'pɥisk',
      t: 't', et: 'e', est: 'ɛ', je: 'ʒə', le: 'lə', de: 'də', ne: 'nə', me: 'mə', te: 'tə', se: 'sə', ce: 'sə', que: 'kə', les: 'le', des: 'de', ces: 'se', mes: 'me', tes: 'te', ses: 'se',
      huit: 'ɥit', oui: 'wi', monsieur: 'məsjø', plus: 'ply', tous: 'tu', femme: 'fam', eu: 'y', ai: 'e' },
    run: list(`
je vous | ʒvu ʃvu ʒu
tu reprends | trəpr1
ben | b2 bɛ ba
eh ben | eb2 bɛ
je suis | ʃɥi ʃy | “Je suis” is said “chui”, one short push of air.
je sais | ʃɛ ʃe | “Je sais” shrinks to one syllable: “ché”.
je sais pas | ʃɛpa ʃepa | “Je ne sais pas” loses its “ne” and most of its “je”: “chépa”.
je peux | ʃpø | “Je” before p, t, c, f or s is only a “sh”.
je pense | ʃp1s
je crois | ʃkrwa
je fais | ʃfɛ
je te | ʃtə ʒtə
je me | ʒmə
je le | ʒlə
je ne | ʒnə ʒən
il y a | ja ilja | “Il y a” is said “ya”.
il y en a | j1na ilj1na | “Il y en a” is said “yan-na”.
il n'y a | ja ɲa nja | “Il n'y a pas” is said “ya pas”.
il y avait | javɛ
il faut | fo ifo | “Il faut” is often only “faut”.
tu as | ta | “Tu” loses its u before a vowel: “t'as”.
tu es | tɛ te
tu avais | tavɛ
tu étais | tetɛ
tu aimes | tɛm
parce que | paskə pask | “Parce que” loses its r: “paske”.
peut -être | ptɛt pøtɛt | “Peut-être” is said “p'têt”.
petit | pti
petite | ptit
puis | pi
il | i | “Il” before a consonant is only “i”.
ils | i
elle | ɛ
quelque chose | kɛkʃoz | “Quelque chose” loses its l: “kekchose”.
quelque | kɛk kɛlk
quelqu'un | kɛk2
quelques | kɛk kɛlk
être | ɛt
autre | ot
autres | ot
quatre | kat
notre | nɔt
votre | vɔt
maintenant | m2n1
enfin | f2
déjà | dʒa
voilà | vla
ce que | skə sk
ce qui | ski
de la | dla
qu'est -ce que | kɛskə kɛs | “Qu'est-ce que” is one word to the ear: “kess-kuh”.
est -ce que | ɛskə ɛsk
s'il te plaît | stəplɛ stəple siplɛ
s'il vous plaît | sivuplɛ svuplɛ sivuple
tout à l'heure | tutalœr
tout de suite | tutsɥit tudsɥit | “Tout de suite” runs together: “toot-sweet”.
cet après | stapre
celui | sɥi
et puis | epi
bien | b2
plus | plys
tous | tus`),
  },
  de: {
    name: 'German', own: 'Deutsch', voice: 'de', ask: 'Haben Sie das gesagt?', yes: 'Ja', no: 'Nein',
    linking: {}, dropped: [], unwritten: { ə: 0.5, t: 1.8, h: 1.5, r: 1.5, ɐ: 2 },
    also: [[/[pb]ən$/, (s) => s.replace(/ən$/, 'm'), 0.3], [/[kɡ]ən$/, (s) => s.replace(/ən$/, 'ŋ'), 0.3], [/ən$/, (s) => s.replace(/ən$/, 'n'), 0.2],
      [/əl$/, (s) => s.replace(/əl$/, 'l'), 0.2], [/ç$/, (s) => s.replace(/ç$/, 'ʃ'), 0.8], [/ç$/, (s) => s.replace(/ç$/, 'k'), 1.2]],
    fixed: {},
    run: list(`
haben | ham habm | “Haben” is said “ham”.
haben wir | hamvɐ hamɐ | “Haben wir” melts into “hamwa”.
haben sie | hamzə hamzi
hast du | hastə | “Du” after a verb becomes a short “-te”: “haste”, “kannste”, “biste”.
kannst du | kanstə
willst du | vɪlstə
bist du | bɪstə
musst du | mʊstə
weißt du | vIstə
siehst du | zistə
gehst du | ɡestə
machst du | maxstə
nicht | nɪç nɪʃ nɪ | The t of “nicht” is seldom heard.
ist | ɪs s | “Ist” loses its t: “is”.
und | ʊn n | “Und” is said “un”.
ein | n In | “Ein” shrinks to “’n”.
eine | nə | “Eine” shrinks to “’ne”.
einen | nən n Inn
einem | nəm m
einer | nɐ
es | s | “Es” is often only an s stuck to its neighbour.
das | s das
hab | hap
habe | hap
gibt es | ɡɪps ɡipts | “Gibt es” is said “gibs”.
geht es | ɡets
geht's | ɡets
mal | ma | “Mal” loses its l.
einmal | Ima ma
auch | ax Wx Wç
jetzt | jɛts jɛT ɪTt
schon | ʃɔn ʃo
wir | vɐ mɐ
mir | mɐ
dir | dɐ
ihr | ɐ iɐ
er | ɐ
sie | zə
noch einmal | nɔxma nɔxnma
so etwas | zovas | “So etwas” becomes “sowas”.
etwas | vas
ich | ɪ ɪʃ ɪk
auf dem | Wfm
in dem | ɪm
mit dem | mɪtm
guten morgen | morɡŋ mɔrjn ɡutnmɔrɡŋ
guten tag | tax ɡutntax
nein | nə ne
sind | zɪn
sonst | zɔns
nichts | nɪks nɪçs | “Nichts” is often “nix”.`),
  },
  it: {
    name: 'Italian', own: 'italiano', voice: 'it', ask: 'Ha detto questo?', yes: 'Sì', no: 'No',
    linking: {}, dropped: [], unwritten: { j: 1.8, w: 2, l: 2.4 }, also: [], fixed: { è: 'ɛ', e: 'e', "l'": 'l', "un'": 'un', "c'": 'C', "dell'": 'dell', "all'": 'all', "nell'": 'nell', "sull'": 'sull', "dall'": 'dall', "d'": 'd', "s'": 's', "m'": 'm', "t'": 't', "v'": 'v', "cos'": 'kɔz', "dov'": 'dov', "com'": 'kom', "quell'": 'kwell', "quest'": 'kwest' },
    run: list(`
questo | sto | “Questo” is cut to “’sto”.
questa | sta | “Questa” is cut to “’sta”.
queste | ste
questi | sti
non è | nɛ | “Non è” closes up to “nè”.
che è | kɛ
sono | so
andiamo | namo | In Rome “andiamo” is “namo”.
un poco | unpɔ
per il | pel
bene | bɛ
va bene | vabbɛ vabbɛne
insomma | nsɔmma
allora | alɔ`),
  },
  es: {
    name: 'Spanish', own: 'español', voice: 'es', ask: '¿Ha dicho esto?', yes: 'Sí', no: 'No',
    linking: {}, dropped: [], unwritten: { d: 1.4, ɡ: 1.8, s: 1.6, r: 2.2, h: 1 },
    also: [[/ado$/, (s) => s.replace(/ado$/, 'ao'), 0.3], [/ados$/, (s) => s.replace(/ados$/, 'aos'), 0.4], [/s$/, (s) => s.slice(0, -1), 1], [/.d$/, (s) => s.slice(0, -1), 0.3],
      [/s[ptkmnl]/, (s) => s.replace(/s(?=[ptkmnl])/g, 'h'), 0.6], [/θ/, (s) => s.replace(/θ/g, 's'), 0.1], [/ʎ/, (s) => s.replace(/ʎ/g, 'j'), 0.1]],
    fixed: { y: 'i' },
    run: list(`
para | pa | “Para” is said “pa”.
para el | pal
está | ta | “Está” loses its beginning: “tá”.
estás | tas
estoy | toI
están | tan
nada | na | “Nada” is said “na”: a d between two vowels melts away.
todo | to
todos | tos
vamos a | bamoa bama
donde | onde
adónde | onde
usted | uste
entonces | entonse tonse
pues | pwe pos ps
muy | mwi mu
hasta luego | taluwo talweɡo astalwo | “Hasta luego” is often only “ta luego”.
verdad | berda
de el | del
me ha | ma
te ha | ta
lo has | loas`),
  },
  en: {
    name: 'English', own: 'English', voice: 'en-us', ask: 'Is this what you said?', yes: 'Yes', no: 'No',
    linking: {}, dropped: [], unwritten: { r: 0.6, ə: 0.8, h: 1, t: 1.4, d: 1.6, ɾ: 1.4, j: 2, l: 2 },
    also: [[/ɾ/, (s) => s.replace(/ɾ/g, 't'), 0.1], [/ɪŋ$/, (s) => s.replace(/ɪŋ$/, 'ɪn'), 0.3], [/[ɑæ]/, (s) => s.replace(/ɑ/g, 'ɔ'), 0.5], [/æ/, (s) => s.replace(/æ/g, 'ɑ'), 0.8]],
    fixed: { a: 'ə', the: 'ðə', to: 'tə', i: 'I', and: 'ænd', you: 'ju', for: 'fɔr', of: 'ʌv', was: 'wʌz', can: 'kæn', at: 'æt', from: 'frʌm' },
    run: list(`
going to | ɡənə ɡɔnə | “Going to” before a verb is “gonna”.
want to | wɑnə wɔnə | “Want to” is said “wanna”.
got to | ɡɑɾə ɡɑtə | “Got to” is said “gotta”.
have to | hæftə
has to | hæstə
used to | justə
don't know | dənO dəno | “Don't know” is said “dunno”.
let me | lɛmi | “Let me” is said “lemme”.
give me | ɡɪmi | “Give me” is said “gimme”.
what are you | wʌCə wɑCə wʌɾəjə wɑɾəjə | “What are you” melts into “whatcha”.
what do you | wʌCə wɑCə wʌdəjə wɑdəju wʌɾəjə | “What do you” sounds just like “what are you”.
did you | dɪJə Jə dɪJu | t or d before “you” turns into “ch” or “j”: “didja”.
do you | dʒə Jə djə
would you | wʊJə wʊJu
could you | kʊJə kʊJu
don't you | dOnCə dOnCu
got you | ɡɑCə
meet you | miCu miCə
how are you | hWərjə hWɑrjə
and | n ən ɛn | “And” is often only an n.
of | ə əv
to | tu ɾə
you | jə ju
your | jɚ jər
for | fɚ fə
can | kən kɪn
them | əm ðəm
him | ɪm
her | ɚ ə
his | ɪz
he | i
are | ɚ ə r
because | kəz kʌz | “Because” loses its first half: “cuz”.
about | bWt
kind of | kIndə
sort of | sɔrtə
lot of | lɑɾə lɔtə
out of | Wɾə Wtə
cup of | kʌpə
should have | ʃʊdə ʃʊdəv | “Should have” sounds like “should of” or “shoulda”.
could have | kʊdə kʊdəv
would have | wʊdə wʊdəv
isn't it | ɪnɪt ɪznɪt | “Isn't it” is said “innit” in much of Britain.
trying to | trInə
have | əv v
is | z s
it's | s ts
at | ət
that | ðət
was | wəz
a | ə
the | ði ə
just | Jəs Jʌs
probably | prɑbli prɑli
suppose | spOz
i am | Im
i'm going to | Imənə ImənO | “I'm going to” can shrink to “I'mma”.
all right | ɔrIt
come on | kəmɑn kmɑn
had | əd`),
  },
};
