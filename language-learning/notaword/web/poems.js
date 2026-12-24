// The sixteen worked poems. In the old translations {3:words} ties English words to the third sign of
// the poem (signs are counted 1 to 20 through the whole poem); {3,4:words} ties them to two signs.
// Words outside braces stand in no sign: the translator brought them. Spelling follows the first
// printings; a check against the scans is in tests/.
export const translators = {
  G: { name: "Herbert Giles", year: 1898, book: "Chinese Poetry in English Verse", about: "British consul in China, later professor at Cambridge. He wanted poems that rhyme." },
  F: { name: "W. J. B. Fletcher", year: 1919, book: "Gems of Chinese Verse", about: "Also a consul in China. He translated a whole shelf of Tang poems into rhyme." },
  L: { name: "L. Cranmer-Byng", year: 1909, book: "A Lute of Jade", about: "An English man of letters who made songs of them." },
  A: { name: "Florence Ayscough and Amy Lowell", year: 1921, book: "Fir-Flower Tablets", about: "Ayscough, born in Shanghai, supplied a crib like yours, sign by sign. Lowell, an American poet, made the verse." }
};
export const poems = [
{ id: "night", title: "靜夜思", means: "Thoughts on a quiet night", poet: "Li Bai", lived: "701–762",
  lines: ["床前明月光", "疑是地上霜", "舉頭望明月", "低頭思故鄉"],
  scene: "Someone is awake at night, far from where they grew up.",
  asks: [
    { line: 2, ask: "Is he fooled, or only comparing?", why: "The sign 疑 means to suspect. It can be a real mistake that lasts a second.",
      options: ["For a moment he believes it is frost", "He knows it is moonlight that looks like frost"],
      old: { F: [0, "I thought hoar frost had fallen"], A: [0, "I wonder if that can be frost"], G: [1, "Glittering like hoar-frost"], L: [1, "Like hoar-frost"] } },
    { line: 3, ask: "Who lifts the head?", why: "There is no “I” in these twenty signs. English hardly manages without one.",
      options: ["I", "He, or she", "I keep it out"],
      old: { G: [0, "I raise my head"], F: [0, "I gazed with lifted eyes"], L: [0, "I raise my head"], A: [0, "I lift up my head"] } },
    { line: 4, ask: "What is it that he misses?", why: "故鄉 is “old village”: the place, and everybody in it.",
      options: ["Home", "The place I grew up in", "My country"],
      old: { G: [0, "thoughts of home arise"], F: [0, "full of home's sweet memories"], A: [1, "the home of old days"], L: [2, "My Fatherland"] } } ],
  old: {
    A: "In {2:front of} my {1:bed} the {4:moon}{5:light} is very {3:bright}.\nI {6:wonder if} that can {7:be} {10:frost} {9:on} the {8:floor}?\nI {11:lift up} my {12:head} and {13:look} full at the {14:full} {15:moon}, the {14:dazzling} {15:moon}.\nI {16:drop} my {17:head}, and {18:think of} the {20:home} {19:of old days}.",
    G: "I wake, and {4:moon}{5:beams} play {2:around} my {1:bed},\nGlittering {6,7:like} {10:hoar-frost} to my wondering eyes;\nUp {13:towards} the {14:glorious} {15:moon} I {11:raise} my {12:head},\nThen {16:lay me down}, — and {18:thoughts of} {19,20:home} arise.",
    F: "Seeing the {4:Moon}{5:beams} {2:by} my {1:couch} so {3:bright},\nI {6:thought} {10:hoar frost} had fallen in the night.\nOn the {14:clear} {15:Moon} I {13:gazed} with {11:lifted} {12:eyes} :\nThen {16:hid} them full of {19,20:home}'s sweet {18:memories}.",
    L: "{2:Athwart} the {1:bed}\nI watch the {4:moon}{5:beams} cast a trail\nSo {3:bright}, so cold, so frail,\nThat for a space it gleams\n{6,7:Like} {10:hoar-frost} {9:on} the margin of my dreams.\nI {11:raise} my {12:head}, —\nThe {14:splendid} {15:moon} I {13:see}:\nThen {16:droop} my {17:head},\nAnd sink to {18:dreams of} thee —\nMy {19,20:Fatherland}, of thee!" } },
{ id: "deer", title: "鹿柴", means: "Deer enclosure", poet: "Wang Wei", lived: "about 700–761",
  lines: ["空山不見人", "但聞人語響", "返景入深林", "復照青苔上"],
  scene: "A corner of his estate in the hills, late in the day. Voices, and nobody there. A whole book has been written about nothing but its translations.",
  asks: [
    { line: 1, ask: "What kind of empty is the mountain?", why: "空 is the everyday word for an empty box. It is also what Buddhists say of the whole world, and Wang Wei was one.",
      options: ["Empty", "Lonely", "Still"], old: { F: [1, "So lone seem the hills"] } },
    { line: 1, ask: "Who sees no one?", why: "The signs say only “not see person”.",
      options: ["I see no one", "There is no one to be seen"], old: { F: [1, "there is no one in sight there"] } },
    { line: 4, ask: "What do you do with 復, again?", why: "The light may shine as it did this morning, or come back once more before dark.",
      options: ["It shines again", "It comes back", "I leave it out"], old: { F: [2, "in their reflection green mosses appear"] } } ],
  old: {
    F: "So {1:lone} seem the {2:hills} ; there is {3:no} {5:one} {4:in sight} there.\n{6:But} whence is the {10:echo} of {8,9:voices} I {7:hear}?\nThe {12:rays} of the sunset pierce slanting the {15:forest},\nAnd in their {11:reflection} {18:green} {19:mosses} {17:appear}." } },
{ id: "bamboo", title: "竹里館", means: "The house among the bamboo", poet: "Wang Wei", lived: "about 700–761",
  lines: ["獨坐幽篁裏", "彈琴復長嘯", "深林人不知", "明月來相照"],
  scene: "The same estate, after dark.",
  asks: [
    { line: 1, ask: "Who sits there?", why: "“Alone sit”: the poem starts without anybody.",
      options: ["I", "He, or she", "I keep it out"], old: { G: [0, "alone, I seize my lute"], F: [0, "sitting alone am I"] } },
    { line: 2, ask: "What sound is 嘯?", why: "A drawn-out whistle that hermits practised. English has lost the habit.",
      options: ["Whistling", "Singing or humming", "Something wilder"], old: { G: [1, "sit and croon"], F: [0, "to whistle a while"] } },
    { line: 4, ask: "Whom does the moon shine on?", why: "相 says that it goes from one to another. It may mean “on me” or “on each other”.",
      options: ["On me", "We look at each other", "I leave it open"], old: { G: [0, "No eye to see me, save the moon"], F: [1, "we behold each other"] } } ],
  old: {
    G: "{5:Beneath} the {4:bamboo grove}, {1:alone},\nI {6:seize} my {7:lute} and {2:sit} and {10:croon};\n{14:No} ear to hear me, save mine own;\n{14:No} eye to see me, save the {17:moon}.",
    F: "{5:In} {4:bamboo thicket} {3:hid}, {2:sitting} {1:alone} am I.\nFirst my {7:guitar} I {6:strum} ; {8:then} stop to {10:whistle} {9:a while}.\n{11:Amid} the {12:grove} so {11:thick}, {14:no} {13:mortal} can me {15:spy}.\nBut we {20:behold} {19:each other}, the {16:lucent} {17:Moon} and I." } },
{ id: "dawn", title: "春曉", means: "Spring dawn", poet: "Meng Haoran", lived: "689–740",
  lines: ["春眠不覺曉", "處處聞啼鳥", "夜來風雨聲", "花落知多少"],
  scene: "Schoolchildren in China learn this one by heart. Somebody has slept too long.",
  asks: [
    { line: 1, ask: "Who slept?", why: "Again nobody is named.", options: ["I", "He, or she", "I keep it out"], old: { F: [0, "I heard last night"] } },
    { line: 3, ask: "When did the storm come?", why: "夜來 is “night come”: in the night, or last night.",
      options: ["Last night", "In the night"], old: { F: [0, "last night the rush of wind and rain"] } },
    { line: 4, ask: "Is the last line a question?", why: "“Know many few” may ask how many, or sigh that nobody can tell.",
      options: ["A question", "A sigh: who knows"], old: { F: [0, "How many Flowers have fallen"] } } ],
  old: {
    F: "In {1:Springtide}'s {2:dreams} the {5:dawn} is sweetly drowned ;\nTill {6,7:everywhere} the {9:songs} of {10:birds} {8:resound}.\nI heard {11,12:last night} the {15:rush} of {13:wind} and {14:rain}.\n{19,20:How many} {16:Flowers} have {17:fallen} to the Ground?" } },
{ id: "goodbye", title: "山中送別", means: "A goodbye in the mountains", poet: "Wang Wei", lived: "about 700–761",
  lines: ["山中相送罷", "日暮掩柴扉", "春草明年綠", "王孫歸不歸"],
  scene: "Other poems about parting describe the parting. This one starts when it is over.",
  asks: [
    { line: 1, ask: "Who has been saying goodbye?", why: "“Each other, see off, done.”",
      options: ["We", "I have seen you off", "I keep it out"], old: { G: [0, "We parted at the gorge"] } },
    { line: 4, ask: "What do you call the friend?", why: "“King's grandchild” is flattery or an old quotation. Nobody here is a prince.",
      options: ["Prince", "My friend", "You", "He, or she"], old: { G: [3, "But he may come no more"] } },
    { line: 4, ask: "Does the poem end with a question?", why: "“Return not return” is how Chinese asks yes or no.",
      options: ["Yes: will you come back?", "No: a fear, said aloud"], old: { G: [1, "But he may come no more"] } } ],
  old: {
    G: "We {4:parted} at the {1:gorge} and cried \"Good cheer!\"\nThe {6:sun} was {7:setting} as I {8:closed} my {10:door};\nMethought, the {11:spring} will come again {13:next} {14:year},\nBut {16,17:he} may {18,20:come} {19:no} more." } },
{ id: "plum", title: "雜詩", means: "A poem on nothing in particular", poet: "Wang Wei", lived: "about 700–761",
  lines: ["君自故鄉來", "應知故鄉事", "來日綺窗前", "寒梅著花未"],
  scene: "Far from home you meet somebody who has just come from there. What do you ask first?",
  asks: [
    { line: 1, ask: "How do you address the other one?", why: "君 is polite, and between friends it is warm.",
      options: ["You", "Sir", "My friend"], old: { G: [1, "Sir, from my dear old home you come"] } },
    { line: 3, ask: "Whose window is it?", why: "The signs give a fine window and no owner.",
      options: ["My window", "Her window, or his", "The window"], old: { G: [2, "o'er the window-frame"] } },
    { line: 4, ask: "One plum tree, or several?", why: "Chinese nouns do not say how many.",
      options: ["One", "Several", "Only a branch"], old: { G: [0, "has the winter-plum"] } } ],
  old: {
    G: "{1:Sir}, {2:from} my dear {3:old} {4:home} you {5:come},\nAnd all its {10:glories} you {6:can} {7:name};\nOh tell me, — has the {16:winter}-{17:plum}\n{20:Yet} {18,19:blossomed} {15:o'er} the {14:window-frame}?" } },
{ id: "hermit", title: "尋隱者不遇", means: "Looking for a hermit and not finding him", poet: "Jia Dao", lived: "779–843",
  lines: ["松下問童子", "言師採藥去", "只在此山中", "雲深不知處"],
  scene: "A visitor, a servant boy, a mountain in cloud. Fletcher's book gives the poem to Bai Juyi by mistake.",
  asks: [
    { line: 1, ask: "Do you write down the question?", why: "The poem says that something was asked, and gives only answers.",
      options: ["No, only the answers", "Yes, I add what was asked"], old: { F: [0, "the lad to me replied"] } },
    { line: 3, ask: "Does the boy say it all in one go?", why: "There are no quotation marks. Many readers hear two more questions between the lines.",
      options: ["One answer", "He is asked again and again"], old: { F: [1, "Then, with a pause, he added"] } },
    { line: 4, ask: "Who does not know where?", why: "“Cloud deep not know place.” It is the boy's shrug, or yours.",
      options: ["The boy", "Nobody can know", "I"], old: { F: [1, "he's hidden in the reek"] } } ],
  old: {
    F: "{2:Beneath} the {1:firs} the {4,5:lad} to me {3:replied} :—\n\"My {7:master} has but {10:gone} to {9:simples} {8:seek}.\"\n{6:He said}: \"He climbed {13:this} nearest {14:mountain} side.\"\n(Then, with a pause, he added, gazing wide: — )\n\"The {16:clouds} are {17:dense}; he's {18,19,20:hidden} {15:in} the {16:reek}.\"" } },
{ id: "tower", title: "登鸛雀樓", means: "Climbing Stork Tower", poet: "Wang Zhihuan", lived: "688–742",
  lines: ["白日依山盡", "黃河入海流", "欲窮千里目", "更上一層樓"],
  scene: "A tower above the Yellow River. The last two lines are quoted all over China to this day.",
  asks: [
    { line: 2, ask: "What do you do with 黃河?", why: "“Yellow river” is the river's name, and it really is yellow.",
      options: ["The Yellow River", "The yellow river", "Another name for it"], old: { F: [2, "The Son of Sorrows"] } },
    { line: 3, ask: "Who wants to see further?", why: "“Want use-up thousand mile eye”: nobody is named, so it fits everybody.",
      options: ["You", "I", "We", "Whoever"], old: { F: [2, "would we wish the Farthest Verge to see"] } },
    { line: 4, ask: "Advice, or a plan?", why: "“Further up one storey” is no more than that.",
      options: ["Advice: climb", "A plan: I climb", "Just a fact: there is one more floor"], old: { F: [2, "There still is left to mount One Story more"] } } ],
  old: {
    F: "Round the day-{5:hiding} {4:hill} the {1,2:sunbeams} pour.\n{6,7:The Son of Sorrows} {10:melts} {8:into} the {9:Sea}.\nBut would we {11:wish} the {12,13,14:Farthest Verge} to {15:see},\nThere {16:still} is left to {17:mount} {18:One} {19:Story} more." } },
{ id: "oriole", title: "春怨", means: "A complaint in spring", poet: "Jin Changxu", lived: "Tang dynasty; almost nothing is known of him",
  lines: ["打起黃鶯兒", "莫教枝上啼", "啼時驚妾夢", "不得到遼西"],
  scene: "Why would anybody chase away a songbird? The poem gives its reason last.",
  asks: [
    { line: 1, ask: "One bird or many?", why: "The sign for the bird has no plural.", options: ["One", "Many"], old: { G: [1, "Drive the young orioles away"], F: [1, "drive the golden orioles"] } },
    { line: 3, ask: "How does she say “I”?", why: "妾 is “I” for a wife who makes herself small. English has only one I.",
      options: ["Me, my", "Your wife", "I keep it out"], old: { G: [0, "breaks my slumber through"], F: [0, "My lover smiled to me"] } },
    { line: 4, ask: "What do you do with Liaoxi?", why: "Every reader then knew it as the frontier where the army stood. Hers is there.",
      options: ["Keep the name", "Say what it is: the frontier", "Say who is there: you, or him"], old: { G: [2, "keeps me from my dreams of you"], F: [2, "My lover smiled to me"] } } ],
  old: {
    G: "{1,2:Drive} the {5:young} {3,4:orioles} away,\n{6:Nor} {7:let} them {9:on} the {8:branches} {10:play};\nTheir {11:chirping} {13:breaks} {14:my} {15:slumber} through\nAnd {16,17:keeps me from} my {15:dreams} of you.",
    F: "Oh, {1,2:drive} the {3:golden} {4:orioles}\nFrom off our garden {8:tree} !\nTheir {11:warbling} {13:broke} the {15:dream} wherein\n{14:My} lover smiled to me." } },
{ id: "palace", title: "行宮", means: "The travelling palace", poet: "Yuan Zhen", lived: "779–831",
  lines: ["寥落古行宮", "宮花寂寞紅", "白頭宮女在", "閒坐說玄宗"],
  scene: "A palace nobody visits any more. Someone is still there. Fletcher's book gives the poem to Wang Jian.",
  asks: [
    { line: 3, ask: "How many women are there?", why: "“White head palace woman there.” One, or a row of them: the two old translators could not agree.",
      options: ["One", "Several"], old: { G: [0, "One white-haired dame"], F: [1, "Only some withered dames"] } },
    { line: 4, ask: "What do you do with the emperor's name?", why: "玄宗 is Xuanzong, who reigned when they were young. Taken by itself 玄 means dark, mysterious.",
      options: ["Keep Xuanzong", "“The old emperor”", "Translate the name", "Leave him out"], old: { G: [3, "tells of bygone hours"], F: [2, "mystic monarchs dead"] } } ],
  old: {
    G: "{1,2:Deserted} now the {4,5:Imperial bowers}\nSave by some few poor {8,9:lonely} {7:flowers}\nOne {11:white}-{12:haired} {14:dame},\nAn {13:Emperor's flame},\n{17:Sits} down and {18:tells of} {19,20:bygone hours}.",
    F: "The {3:ancient} {5:Palace} lies in {1,2:desolation} spread.\nThe very {6:garden} {7:flowers} in {8,9:solitude} grow {10:red}.\nOnly some withered {13,14:dames} with {11:whitened} {12:hair} {15:remain},\nWho {17:sit} there {16:idly} {18:talking of} {19:mystic} {20:monarchs} dead." } },
{ id: "autumn", title: "秋夜寄丘員外", means: "Sent to Secretary Qiu on an autumn night", poet: "Wei Yingwu", lived: "about 737–792",
  lines: ["懷君屬秋夜", "散步詠涼天", "空山松子落", "幽人應未眠"],
  scene: "One friend walks about in the city, the other lives on a mountain. The poem is the letter.",
  asks: [
    { line: 3, ask: "How do you know about the pine cones?", why: "The mountain is the friend's. The writer is not there.",
      options: ["I imagine them", "I simply say they fall"], old: { G: [1, "When dropping pine-cones strew the hill"] } },
    { line: 4, ask: "Who is 幽人, the hidden person?", why: "A word for a hermit, and here surely for the friend.",
      options: ["You", "The hermit", "The quiet one"], old: { G: [0, "hast thou waking dreams of me"] } },
    { line: 4, ask: "How sure is the last line?", why: "應 is “should be, must be”: more than a hope, less than knowledge.",
      options: ["I am sure of it", "I ask you"], old: { G: [1, "Say, hast thou waking dreams of me?"] } } ],
  old: {
    G: "In {4:autumn}, when the {5:nights} are {9:chill},\nI {6,7:stroll}, and {8:croon}, and {1:think of} {2:thee}.\nWhen {15:dropping} {13,14:pine-cones} strew the {12:hill}.\nSay, hast {16,17:thou} {19,20:waking} dreams of me?" } },
{ id: "wind", title: "秋風引", means: "Song of the autumn wind", poet: "Liu Yuxi", lived: "772–842",
  lines: ["何處秋風至", "蕭蕭送雁群", "朝來入庭樹", "孤客最先聞"],
  scene: "The first cold wind of the year. Who notices it first?",
  asks: [
    { line: 2, ask: "What does the wind do to the geese?", why: "送 is what you do for a friend at the door: go a little way along.",
      options: ["It sees them off", "It brings them", "It drives them"], old: { G: [1, "With flocks of wild geese hurrying past"], F: [2, "in flocks it hisses forth in scorn"] } },
    { line: 3, ask: "Whose courtyard is it?", why: "“Enter courtyard tree.” The signs give no owner.",
      options: ["The courtyard", "Ours, or mine", "I leave the trees out"], old: { F: [1, "At dawn our garden trees"], G: [2, "when wintry breezes burst"] } },
    { line: 4, ask: "Who is the lonely traveller?", why: "Liu Yuxi spent more than twenty years in banishment.",
      options: ["I am", "Some traveller", "Every traveller"], old: { G: [1, "The lonely traveller hears them first"], F: [1, "The lonely Wanderer hears it first of all"] } } ],
  old: {
    G: "{1,2:Whence} {5:comes} the {3:autumn}'s {6,7:whistling} {4:blast},\nWith {10:flocks} of {9:wild geese} hurrying past?\nAlas, when wintry breezes {13:burst}.\nThe {16:lonely} {17:traveller} {20:hears} them {18,19:first}!",
    F: "The {3:Autumn} {4:Wind} {1,2:from whence} is hither {5:borne}?\nThe {9:geese} in {10:flocks} it {6,7:hisses} {8:forth} in scorn.\nAt {11:dawn} our {14:garden} {15:trees} before it fall.\nThe {16:lonely} {17:Wanderer} {20:hears} it {18,19:first of all}." } },
{ id: "river", title: "絕句", means: "A quatrain", poet: "Du Fu", lived: "712–770",
  lines: ["江碧鳥逾白", "山青花欲燃", "今春看又過", "何日是歸年"],
  scene: "The most beautiful spring, in the wrong place. Du Fu had fled the war and never got home.",
  asks: [
    { line: 2, ask: "Are the flowers on fire?", why: "“Flowers want burn”: about to, or as if they wanted to.",
      options: ["They are about to catch fire", "They seem to burn", "I leave the fire out"], old: { G: [1, "the red flowers seem to burn"], F: [2, "more brightly vie"] } },
    { line: 3, ask: "Who watches the spring go by?", why: "“Now spring look again pass.”",
      options: ["I watch it", "It passes before one's eyes"], old: { G: [0, "I see another spring has died"], F: [1, "In gazing on them all this Spring has slowly passed away"] } },
    { line: 4, ask: "Whose way home?", why: "“What day is return year”: nobody is named, even here.",
      options: ["Mine", "Ours", "I keep it out"], old: { G: [0, "the day of my return"], F: [0, "brings me home again"] } } ],
  old: {
    G: "{5:White} gleam the {3:gulls} across the {2:darkling} {1:tide},\nOn the {7:green} {6:hills} the red {8:flowers} {9:seem to} {10:burn};\nAlas ! I {13:see} {14:another} {12:spring} has {15:died}\n{16:When} {18:will} it come — the {17:day} of my {19:return} ?",
    F: "Upon the {1:river}'s {2:whiteness} the {3:birds} {4:more} {5:clearly} fly.\nAnd with the {7:greenness} of the {6:hills} the {8:flowers} more {9,10:brightly} vie.\nIn {13:gazing} on them all {11:this} {12:Spring} has slowly {15:passed} away.\nThe {17:day} that brings me {19:home} again — {16:how long} will {20:Time} deny?" } },
{ id: "homeward", title: "渡漢江", means: "Crossing the Han river", poet: "Song Zhiwen, or Li Pin", lived: "Tang dynasty; old books disagree on who wrote it",
  lines: ["嶺外音書斷", "經冬復歷春", "近鄉情更怯", "不敢問來人"],
  scene: "After a winter and a spring without a letter somebody is nearly home, and walks more slowly.",
  asks: [
    { line: 3, ask: "Now, or then?", why: "Chinese verbs have no past tense. You decide when it happens.",
      options: ["Now: I dare not", "Then: I dared not"], old: { G: [0, "I tremble as I draw near home"] } },
    { line: 4, ask: "Who is 來人, the coming person?", why: "Somebody walking the other way, who would know.",
      options: ["You", "A passer-by", "People from home"], old: { G: [0, "dare not ask what news you bring"] } } ],
  old: {
    G: "{5:No} {3,4:letters} to the {1,2:frontier} come,\nThe {7:winter} softens into {10:spring}\nI {15:tremble} as I {11:draw near} {12:home},\nAnd {17:dare} {16:not} {18:ask} what news {20:you} {19:bring}." } },
{ id: "anchor", title: "宿建德江", means: "A night on the Jiande river", poet: "Meng Haoran", lived: "689–740",
  lines: ["移舟泊煙渚", "日暮客愁新", "野曠天低樹", "江清月近人"],
  scene: "A boat ties up for the night. The poet has just failed to find a post in the capital.",
  asks: [
    { line: 2, ask: "Who is 客, the traveller?", why: "It means anyone who is not at home. It is the word for a guest as well.",
      options: ["I", "The traveller"], old: { G: [0, "brings me nearer to my fate"] } },
    { line: 3, ask: "What is the sky doing to the trees?", why: "“Sky low tree”: on open land the sky comes down lower than the trees.",
      options: ["It hangs lower than the trees", "It leans down to them"], old: { G: [1, "the sky lean on the trees"] } },
    { line: 4, ask: "Whom is the moon close to?", why: "“Moon near person.” In the water it is within arm's reach.",
      options: ["Me", "Us, people", "I keep it out"], old: { G: [2, "While close to hand the mirrored moon"] } } ],
  old: {
    G: "I {1:steer} my {2:boat} to {3:anchor} by the {4:mist-clad} river {5:eyot},\nAnd {9:mourn} the {6,7:dying day} that brings me nearer to my fate.\nAcross the {11,12:woodland wild} I see the {13:sky} {14:lean} on the {15:trees},\nWhile {19:close} to {20:hand} the mirrored {18:moon} floats on the {17:shining} {16:seas}." } },
{ id: "companions", title: "獨坐敬亭山", means: "Sitting alone with Jingting Mountain", poet: "Li Bai", lived: "701–762",
  lines: ["眾鳥高飛盡", "孤雲獨去閒", "相看兩不厭", "只有敬亭山"],
  scene: "If you have come here through the other fifteen, you know more than half of these signs. Read it before you touch anything.",
  asks: [
    { line: 2, ask: "Is the cloud lonely?", why: "孤 is an orphan's sign, 閒 an idler's. The cloud has both.",
      options: ["Lonely", "At ease", "Both"], old: { G: [1, "has just floated lazily by"] } },
    { line: 3, ask: "Who are the two?", why: "“Each other look, both not tire.” The first half of the answer comes a line later, the second never.",
      options: ["I name both: the mountain and I", "I leave it for the reader to find"], old: { G: [0, "the mountains and I"] } },
    { line: 4, ask: "Do you keep the mountain's name?", why: "Jingting is a small hill in Anhui, known because of this poem.",
      options: ["Yes", "No: “this mountain” will do"], old: { G: [1, "the mountains and I"] } } ],
  old: {
    G: "The {2:birds} have {1,5:all} {4:flown} to their roost in the tree,\nThe last {7:cloud} has just {9:floated} {10:lazily} by ;\nBut {13:we} {14:never} {15:tire} of {11:each other}, not we,\nAs we sit there together, — the {20:mountains} and I." } }
];
