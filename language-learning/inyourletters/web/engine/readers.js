// The readers: whose spelling rules are known, and the pieces their spelling is built from.
// `voice` is the machine's name for the language, `dict` its data file, `greet` the line above a
// name on a sign, `apart` is true when readers take a name syllable by syllable (Shaw-vahn), `fix`
// mends what the machine transcribes too literally, `accents` how many accents a word may carry without looking
// odd and `accent` the letters that carry it, `foreign` is true when Latin letters are not what these readers read at home.
const w = (text) => text.normalize('NFC').split(' ');
const latin = (onsets, vowels, codas) => ({ onsets: w(onsets), vowels: w(vowels), codas: w(codas ?? onsets) });

function japanese() {
  const single = 'アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワガギグゲゴザジズゼゾダデドバビブベボパピプペポンッー';
  const pairs = w('キャ キュ キョ シャ シュ ショ シェ チャ チュ チョ チェ ニャ ニュ ニョ ヒャ ヒュ ヒョ ミャ ミュ ミョ '
    + 'リャ リュ リョ ギャ ギュ ギョ ジャ ジュ ジョ ジェ ビャ ビュ ビョ ピャ ピュ ピョ ファ フィ フェ フォ ヴァ ヴィ ヴェ ヴォ ウィ ウェ ウォ '
    + 'ティ ディ ツァ ツォ');
  return { units: [...single, ...pairs] };
}

function korean() {
  // Syllable blocks: 14 first letters, 21 vowels, and the endings that names from abroad need.
  const units = [];
  // Doubled letters are left out, as the Korean rules for foreign words ask.
  for (const first of [0, 2, 3, 5, 6, 7, 9, 11, 12, 14, 15, 16, 17, 18]) {
    for (let vowel = 0; vowel < 21; vowel++) {
      for (const end of [0, 1, 4, 8, 16, 17, 19, 21]) {
        units.push(String.fromCharCode(0xac00 + (first * 21 + vowel) * 28 + end));
      }
    }
  }
  return { units };
}

function hindi() {
  const consonants = [...'कखगघचछजझटडतथदधनपफबभमयरलवशसह', 'ज़', 'फ़'];
  const signs = ['', 'ा', 'ि', 'ी', 'ु', 'ू', 'े', 'ै', 'ो', 'ौ', '्'];
  return { units: [...'अआइईउऊएऐओऔ', ...consonants.flatMap((c) => signs.map((s) => c + s))] };
}

// English "oh" and "ay" glide a little; next to the plain vowels of other languages they are those.
const english = (ipa) => ipa.replace(/ɚ|ɜː/g, 'ə_ɹ').replace(/[oə]ʊ/g, 'oː').replace(/eɪ/g, 'eː');

const CYRILLIC = 'б в г д ж з к л м н п р с т ф х ц ч ш';

export const READERS = {
  en: { voice: 'en-us', name: 'English', greet: 'My name is', apart: true,
    fix: english,
    ...latin('b ch d f g gh h j k l m n p r s sh t th v w y z zh ts kw ny kh',
      'a ah ay e ee eh i ih oh oo ow oy uh aw eye er ar or air',
      'b ch d f g k ck l ll m n p r s ss sh t th v z zh ts ng ks nd nt') },
  de: { voice: 'de', name: 'German', greet: 'Ich heiße',
    ...latin('b d f g h j k l m n p r s sch t tsch w z dsch ch ß ss ts',
      'a ah e eh ä äh i ie o oh ö öh u uh ü üh ei eu au',
      'b ch ck d f ff g k l ll m mm n nn ng p pp r s ss ß sch t tt tsch z ts ks w') },
  fr: { voice: 'fr', name: 'French', greet: 'Je m’appelle',
    ...latin('b ch d f g gu j k qu l m n gn p r s ss t v z ts tch dj w y',
      'a â e é è i ï o ô ou u eu an on in oi ai au ay',
      'b be ch che c d de f fe g gue j ge k que l le lle m me mme n ne nne gn gne p pe r re s se sse t te v ve z ze tch tche dj dje x') },
  es: { voice: 'es', name: 'Spanish', greet: 'Me llamo', accents: 1, accent: 'áéíóú',
    ...latin('b ch d f g gu j c qu k l ll m n ñ p r rr s t v y z ts sh hu',
      'a e i o u á é í ó ú ai ei oi au', 'b d f g j k l m n r s t z ch x') },
  it: { voice: 'it', name: 'Italian', greet: 'Mi chiamo', accents: 1, accent: 'àèìòù',
    ...latin('b c ci ch d f g gi gh gn gl gli l m n p r s ss sc sci t v z zz tt',
      'a e i o u à è é ì ò ù ai ei oi au', 'b c ch d f g l m n p r s t v z sc') },
  pt: { voice: 'pt-br', name: 'Portuguese', greet: 'Meu nome é',
    accents: 1, accent: 'áéíóú',
    ...latin('b c qu k d f g gu j l lh m n nh p r rr s ss ch x t v z tch dj ts',
      'a á â ã e é ê i í o ó ô u ú ai ei oi au an am en em in im on om un um', 'b d f g k l m n r s t v z x ch') },
  nl: { voice: 'nl', name: 'Dutch', greet: 'Ik heet',
    ...latin('b d f g h j k l m n p r s sj t tj v w z zj dzj ts ch',
      'a aa e ee i ie o oo u uu oe eu ei ui ou', 'b ch d f g k l ll m n nn ng p r s ss sj t ts tsj w v z zj') },
  sv: { voice: 'sv', name: 'Swedish', greet: 'Jag heter',
    ...latin('b d f g h j k l m n p r s sj sch t tj v ts dj', 'a e i o u y å ä ö',
      'b ck d f g k l ll m mm n nn ng p r s ss sch t tt v ts') },
  fi: { voice: 'fi', name: 'Finnish', greet: 'Nimeni on',
    ...latin('b d f g h j k l m n p r s š t v ts tš ž z',
      'a aa e ee i ii o oo u uu y yy ä ää ö öö ai ei oi au', 'b d f g h k l m n p r s š t v ts') },
  pl: { voice: 'pl', name: 'Polish', greet: 'Mam na imię',
    ...latin('b c ch cz ć ci d dz dż dź f g h j k l ł m n ń ni p r s sz si t w z ż zi', 'a e i o u y ó ę ą',
      'b c ch cz ć d dz dż dź f g j k l ł m n ń p r s sz ś t w z ż ź') },
  cs: { voice: 'cs', name: 'Czech', greet: 'Jmenuji se',
    ...latin('b c č d ď f g h ch j k l m n ň p r ř s š t ť v z ž dž', 'a á e é ě i í o ó u ú y ý ou au') },
  hu: { voice: 'hu', name: 'Hungarian', greet: 'A nevem',
    ...latin('b c cs d dzs f g gy h j k l m n ny p r s sz t ty v z zs', 'a á e é i í o ó ö ő u ú ü ű') },
  hr: { voice: 'hr', name: 'Croatian', greet: 'Zovem se',
    ...latin('b c č ć d dž đ f g h j k l lj m n nj p r s š t v z ž', 'a e i o u') },
  ro: { voice: 'ro', name: 'Romanian', greet: 'Mă numesc',
    ...latin('b c ci ch d f g gi gh h j k l m n p r s ș t ț v z', 'a ă â e i o u ai ei oi au',
      'b c d f g h j k l m n p r s ș t ț v z') },
  tr: { voice: 'tr', name: 'Turkish', greet: 'Benim adım',
    ...latin('b c ç d f g h j k l m n p r s ş t v y z', 'a e ı i o ö u ü ay ey oy') },
  id: { voice: 'id', name: 'Indonesian', greet: 'Nama saya',
    ...latin('b c d f g h j k kh l m n ng ny p r s sy t v w y z', 'a e é i o u ai au',
      'b d f g h k kh l m n ng p r s sy t') },
  sw: { voice: 'sw', name: 'Swahili', greet: 'Jina langu ni',
    ...latin('b ch d dh f g gh h j k l m n ng ny p r s sh t th v w y z', 'a e i o u') },
  ru: { voice: 'ru', name: 'Russian', greet: 'Меня зовут', foreign: true, lead: 'т', open: 'а',
    ...latin(CYRILLIC + ' щ й', 'а я е э ё и ы о у ю ай ей ой', CYRILLIC + ' щ й ль нь ть сь') },
  uk: { voice: 'uk', name: 'Ukrainian', fix: (ipa) => ipa.replace(/β/g, 'ʋ'), greet: 'Мене звати', foreign: true, lead: 'т', open: 'а',
    ...latin(CYRILLIC + ' щ й ґ дж дз', 'а я е є и і ї о у ю ай ей ой', CYRILLIC + ' щ й ґ дж дз ль нь ть сь') },
  bg: { voice: 'bg', name: 'Bulgarian', greet: 'Казвам се', foreign: true, lead: 'т', open: 'а',
    ...latin(CYRILLIC + ' щ й дж', 'а я е и о у ю ъ ай ей ой', CYRILLIC + ' щ й дж') },
  sr: { voice: 'sr', name: 'Serbian', greet: 'Зовем се', foreign: true, lead: 'т', open: 'а',
    ...latin(CYRILLIC + ' ј љ њ ћ ђ џ', 'а е и о у') },
  el: { voice: 'el', name: 'Greek', greet: 'Με λένε', foreign: true, lead: 'τ', open: 'α', accents: 1, accent: 'άέίόύήώ',
    ...latin('β γ γκ δ ζ θ κ λ μ μπ ν ντ ξ π ρ σ τ τζ τσ φ χ ψ γι',
      'α ε η ι ο ου ά έ ή ί ό ώ ού άι έι όι', 'ς ν ρ λ κ μ τ π φ χ θ ξ β ζ δ γ σ μπ ντ γκ τς τζ') },
  ka: { voice: 'ka', name: 'Georgian', greet: 'მე მქვია', foreign: true, lead: 'ტ', open: 'ა',
    ...latin('ბ გ დ ვ ზ თ კ ლ მ ნ პ ჟ რ ს ტ ფ ქ ღ ყ შ ჩ ც ძ წ ჭ ხ ჯ ჰ', 'ა ე ი ო უ') },
  hy: { voice: 'hy', name: 'Armenian', greet: 'Իմ անունն է՝', foreign: true, lead: 'տ', open: 'ա',
    ...latin('բ գ դ զ թ ժ լ խ ծ կ հ ձ ղ ճ մ յ ն շ չ պ ջ ռ ս վ տ ր ց փ ք ֆ', 'ա ե է ը ի ո օ ու') },
  hi: { voice: 'hi', name: 'Hindi', greet: 'मेरा नाम है', foreign: true, ...hindi() },
  ja: { voice: 'ja', name: 'Japanese', greet: 'わたしの なまえは', foreign: true, ...japanese() },
  ko: { voice: 'ko', name: 'Korean', greet: '제 이름은', foreign: true,
    fix: (ipa) => ipa.replace(/([ptk])_?h/g, '$1').replace(/s_j_/g, 'ɕ_').replace(/s_(ˈ?ˌ?i)/g, 'ɕ_$1'), ...korean() },
};
for (const [code, reader] of Object.entries(READERS)) reader.dict = code;

// Languages a name can come from: every reader's, and these.
export const SPEAKERS = {
  ...Object.fromEntries(Object.entries(READERS).map(([code, { voice, dict, name }]) => [code, { voice, dict, name }])),
  'en-gb': { voice: 'en-gb-x-rp', dict: 'en', fix: english, name: 'English (British)' },
  'pt-pt': { voice: 'pt', dict: 'pt', name: 'Portuguese (Portugal)' },
  sq: { voice: 'sq', dict: 'sq', name: 'Albanian' },
  eu: { voice: 'eu', dict: 'eu', name: 'Basque' },
  ca: { voice: 'ca', dict: 'ca', name: 'Catalan' },
  zh: { voice: 'cmn-latn-pinyin', dict: 'cmn', name: 'Chinese (typed as xiao3 ming2)' },
  da: { voice: 'da', dict: 'da', name: 'Danish' },
  et: { voice: 'et', dict: 'et', name: 'Estonian' },
  is: { voice: 'is', dict: 'is', name: 'Icelandic' },
  ga: { voice: 'ga', dict: 'ga', name: 'Irish' },
  lv: { voice: 'lv', dict: 'lv', name: 'Latvian' },
  lt: { voice: 'lt', dict: 'lt', name: 'Lithuanian' },
  nb: { voice: 'nb', dict: 'no', name: 'Norwegian' },
  sk: { voice: 'sk', dict: 'sk', name: 'Slovak' },
  sl: { voice: 'sl', dict: 'sl', name: 'Slovenian' },
  vi: { voice: 'vi', dict: 'vi', name: 'Vietnamese' },
  cy: { voice: 'cy', dict: 'cy', name: 'Welsh' },
};
