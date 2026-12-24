// The sheets one can start from. Every rule is written the way people write it, gaps included.
const H = 60, ALL = 'all', SCHOOL = [0, 1, 2, 3, 4];
const base = { v: 1, scale: 'hours', day: 0, life: [], duties: [], sleep: [23 * H, 7 * H] };
const limit = (amount, per = 'day', more) => ({ t: 'limit', what: null, amount, per, days: ALL, ...more });
const curfew = (from, more) => ({ t: 'curfew', what: null, from: from * H, until: null, days: ALL, ...more });
const after = (duty, more) => ({ t: 'after', what: null, duty, amount: null, each: false, ...more });
const sitting = (amount, more) => ({ t: 'sitting', what: null, amount, gap: null, ...more });

export const SCENES = [
  { ...base, scene: 'screens', title: 'Screens', about: 'A child, a phone, a tablet and a television.',
    noun: 'screens', kinds: ['the phone', 'the tablet', 'the television'],
    words: ['screen', 'screen time', 'devices', 'gaming', 'games', 'tv'],
    duties: [{ id: 'homework', name: 'homework', min: 60, days: SCHOOL }, { id: 'reading', name: 'reading', min: 30, days: ALL },
      { id: 'yes', name: 'a yes from a parent', ask: true, days: ALL }],
    life: [{ name: 'school', days: SCHOOL, from: 8 * H, to: 14 * H }], sleep: [21 * H, 7 * H],
    rules: [limit(120), curfew(21), after('homework')] },
  { ...base, scene: 'guests', title: 'Overnight guests', about: 'A shared flat, and somebody’s Kim who seems to live there.',
    noun: 'overnight guests', kinds: ['Kim', 'Kim’s brother'], words: ['guest', 'visitors', 'guests'], scale: 'nights',
    rules: [limit(3 * 1440, 'week', { what: 0 })] },
  { ...base, scene: 'home', title: 'Working from home', about: 'An office that would like to see everybody now and then.',
    noun: 'working from home', kinds: ['working from home'], words: ['home office', 'from home', 'home days'], scale: 'nights',
    life: [{ name: 'weekend', days: [5, 6], from: 0, to: 1440 }],
    rules: [limit(2 * 1440, 'week')] },
  { ...base, scene: 'noise', title: 'Noise', about: 'Thin walls, a drum kit, and a landlord’s note in the hall.',
    noun: 'noise', kinds: ['the drums', 'the drill', 'the stereo'], words: ['music', 'loud music', 'drumming', 'drilling'],
    life: [{ name: 'work', days: SCHOOL, from: 9 * H, to: 17 * H }],
    rules: [limit(120, 'day', { what: 0 }), curfew(22)] },
  { ...base, scene: 'me', title: 'Me and my phone', about: 'Rules you gave yourself. The fox is you at 23:50.',
    noun: 'scrolling', kinds: ['the phone', 'the laptop'], words: ['social media', 'the feed', 'news', 'feeds'],
    duties: [{ id: 'walk', name: 'walking', min: 30, days: ALL }, { id: 'reading', name: 'reading a book', min: 30, days: ALL }],
    life: [{ name: 'work', days: SCHOOL, from: 9 * H, to: 17 * H }],
    rules: [limit(60), sitting(30), after('walk')] },
  { ...base, scene: 'parking', title: 'A parking sign', about: 'Two hours at a time, says the sign. The fox has read the sign.',
    noun: 'parking', kinds: ['this bay', 'the bay beside it'], words: ['the car', 'stay', 'cars', 'standing'], gapHint: 60,
    rules: [sitting(120)] },
  { ...base, scene: 'own', title: 'Something else', about: 'An empty sheet. Name the thing your rules are about.',
    noun: 'trampolining', kinds: ['trampolining'], words: [], blank: true,
    duties: [{ id: 'duty', name: 'the washing-up', min: 30, days: ALL }], rules: [] },
];
