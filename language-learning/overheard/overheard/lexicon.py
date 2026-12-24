"""What the towns are made of: names, places and things, with the words that count as saying them.

A word is written as the beginning of what must be said, so "bibliot" also finds "bibliotecas".
Changing anything here changes the rules and ends every ledger.
"""

LANGUAGES = {"es": "Spanish", "fr": "French", "de": "German", "it": "Italian", "pt": "Portuguese", "en": "English"}
ORDER = list(LANGUAGES)
TOWNS = {"es": "Valdelomas", "fr": "Montrivel", "de": "Lindenau an der Furt", "it": "Borgoverde",
         "pt": "Vila das Pontes", "en": "Harrowby Bridge"}

DAYS = {
    "mon": "lunes;lundi;montag;luned;segunda;monday", "tue": "martes;mardi;dienstag;marted;terça;tuesday",
    "wed": "miércoles;mercredi;mittwoch;mercoled;quarta;wednesday",
    "thu": "jueves;jeudi;donnerstag;gioved;quinta;thursday",
    "fri": "viernes;vendredi;freitag;venerd;sexta;friday",
    "sat": "sábado;samedi;samstag|sonnabend;sabato;sábado;saturday",
    "sun": "domingo;dimanche;sonntag;domenica;domingo;sunday"}
HOURS = {
    9: "nueve;neuf;neun;nove;nove;nine", 10: "diez;dix;zehn;dieci;dez;ten", 11: "once;onze;elf;undici;onze;eleven",
    12: "doce|mediodía;douze|midi;zwölf|mittag;dodici|mezzogiorno;doze|meio-dia|meio dia;twelve|noon|midday",
    13: "una|trece;une heure|treize;eins|ein uhr|dreizehn;una|tredici;uma|treze;one|thirteen",
    14: "dos|catorce;deux|quatorze;zwei|vierzehn;due|quattordici;duas|catorze|quatorze;two|fourteen",
    15: "tres|quince;trois|quinze;drei|fünfzehn;tre|quindici;três|quinze;three|fifteen",
    16: "cuatro|dieciséis;quatre|seize;vier|sechzehn;quattro|sedici;quatro|dezesseis|dezasseis;four|sixteen",
    17: "cinco|diecisiete;cinq|dix-sept;fünf|siebzehn;cinque|diciassette;cinco|dezessete|dezassete;five|seventeen",
    18: "seis|dieciocho;six|dix-huit;sechs|achtzehn;sei|diciotto;seis|dezoito;six|eighteen",
    19: "siete|diecinueve;sept|dix-neuf;sieben|neunzehn;sette|diciannove;sete|dezenove|dezanove;seven|nineteen",
    20: "ocho|veinte;huit|vingt;acht|zwanzig;otto|venti;oito|vinte;eight|twenty"}
PLACES = {
    "bakery": "panader;boulanger;bäcker;panetter|panific|forno;padaria;baker", "market": "mercado;marché;markt;mercato;mercado;market",
    "library": "bibliotec;bibliothèque;bibliothek|bücherei;bibliotec;bibliotec;library",
    "station": "estación;gare;bahnhof;stazione;estação;station", "café": "café|cafetería;café;café|cafe;caffè|bar;café;café|cafe",
    "post office": "correos;poste;post;posta|poste;correio;post office", "pharmacy": "farmacia;pharmacie;apotheke;farmacia;farmácia;pharmacy|chemist",
    "school": "escuela|colegio;école;schule;scuola;escola;school", "park": "parque;parc;park;parco;parque;park",
    "bridge": "puente;pont;brücke;ponte;ponte;bridge", "church": "iglesia;église;kirche;chiesa;igreja;church",
    "harbour": "puerto;port;hafen;porto;porto;harbour|harbor"}
GIFTS = {
    "cake": "pastel|tarta|bizcocho;gâteau;kuchen|torte;torta;bolo;cake", "eggs": "huevo;œuf|oeuf;ei;uov;ovo;egg",
    "flowers": "flor;fleur;blume;fior;flor;flower", "wine": "vino;vin;wein;vino;vinho;wine",
    "jam": "mermelada;confiture;marmelade|konfitüre;marmellata;compota|geleia|doce;jam", "bread": "pan;pain;brot;pane;pão|pães;bread|loaf",
    "apples": "manzana;pomme;apfel|äpfel;mel;maç;apple", "coffee": "café;café;kaffee;caffè;café;coffee",
    "cheese": "queso;fromage;käse;formaggi;queijo;cheese", "chocolate": "chocolate;chocolat;schokolade;cioccolat;chocolate;chocolate",
    "honey": "miel;miel;honig;miele;mel;honey", "soup": "sopa;soupe;suppe;zuppa|minestra;sopa;soup"}
THINGS = {
    "ladder": "escalera;échelle;leiter;scala;escada;ladder", "umbrella": "paraguas;parapluie;regenschirm|schirm;ombrello;guarda-chuva;umbrella",
    "guitar": "guitarra;guitare;gitarre;chitarra;guitarra|violão;guitar", "bicycle": "bici;vélo|bicyclette;fahrrad|rad;bici;bici;bicycle|bike",
    "suitcase": "maleta;valise;koffer;valigia;mala;suitcase", "tent": "tienda;tente;zelt;tenda;tenda|barraca;tent",
    "dictionary": "diccionario;dictionnaire;wörterbuch;dizionario;dicionário;dictionary", "hammer": "martillo;marteau;hammer;martello;martelo;hammer",
    "camera": "cámara;appareil|caméra;kamera;macchina fotografica|fotocamera;câmera|câmara|máquina;camera",
    "lamp": "lámpara;lampe;lampe;lampada;lâmpada|candeeiro;lamp", "radio": "radio;radio;radio;radio;rádio;radio",
    "clock": "reloj;horloge|pendule|réveil;uhr|wecker;orologio;relógio;clock", "telescope": "telescopio;télescope;fernrohr|teleskop;telescopio;telescópio;telescope",
    "chessboard": "ajedrez;échec;schach;scacch;xadrez;chess"}
CLUES = {
    "glove": "guante;gant;handschuh;guant;luva;glove", "key": "llave;clé|clef;schlüssel;chiave;chave;key", "hat": "sombrero;chapeau;hut;cappello;chapéu;hat",
    "letter": "carta;lettre;brief;lettera;carta;letter", "spoon": "cuchara;cuill;löffel;cucchia;colher;spoon", "scarf": "bufanda;écharpe;schal;sciarpa;cachecol;scarf",
    "shoe": "zapato;chaussure;schuh;scarpa;sapato;shoe", "ticket": "billete|boleto|entrada;billet|ticket;karte|fahrkarte|ticket;biglietto;bilhete;ticket"}

# What happened, and beginnings of words that nobody can do without when talking about it.
EVENTS = {
    "somebody painted the bench in front of the church bright blue": "banco|pint|azul;banc|pein|bleu;bank|gestrichen|blau;panchina|dipin|blu;banco|pint|azul;bench|paint|blue",
    "somebody ate the whole birthday cake before the party": "pastel|tarta|cumple;gâteau|anniversaire;kuchen|torte|geburtstag;torta|compleanno;bolo|anivers;cake|birthday",
    "somebody let the parrot of the school out of its cage": "loro|jaula;perroquet|cage;papagei|käfig;pappagallo|gabbia;papagaio|gaiola;parrot|cage",
    "somebody moved the hands of the station clock forward by an hour": "reloj|aguja;horloge|aiguille;uhr|zeiger;orologio|lancett;relógio|ponteiro;clock|hands",
    "somebody left forty tomatoes on the library steps": "tomate|escalera;tomate|marche;tomate|treppe;pomodor|scal;tomate|escada;tomato|steps",
    "somebody rang the church bell for no reason at all": "campana|tocó|sonó;cloche|sonn;glocke|läut;campan|suon;sino|tocou;bell|rang",
    "somebody took all the left boots from the theatre wardrobe": "bota|teatro;botte|théâtre;stiefel|theater;stival|teatro;bota|teatro;boot|theatre",
    "somebody wrote a love poem on the window of the pharmacy": "poema|escaparate|ventana;poème|vitrine;gedicht|fenster|liebes;poesi|vetrina;poema|vitrine|janela;poem|window",
    "somebody planted potatoes in the football field": "patata|plant;patate|pomme|plant;kartoffel|gepflanzt;patat|piant;batata|plant;potato|plant",
    "somebody put a goat in the waiting room of the station": "cabra;chèvre;ziege;capra;cabra;goat",
    "somebody swapped all the signs at the market": "cartel|letrero;panneau|pancarte;schild;cartell;placa|letreiro;sign",
    "somebody drove the baker's van into the pond": "furgoneta|estanque;camionnette|étang;lieferwagen|teich;furgon|stagno;carrinha|furgão|lago;van|pond",
    "somebody cut the hedge in the park into the shape of a duck": "seto|pato;haie|canard;hecke|ente;siepe|anatra|papera;sebe|pato;hedge|duck",
    "somebody returned a library book that was ninety years late, without a word": "libro|devol|devuel;livre|rendu|rapport;buch|zurück;libro|restitui;livro|devol;book|return"}
MOODS = ["You are in a hurry.", "You are in a very good mood and make small jokes.", "You slept badly.",
         "You like to complain about the weather.", "You are a little hard of hearing and like to ask again.",
         "You are cooking while you talk.", "You are curious and ask one question too many.", "You are shy at first.",
         "You are proud of your garden.", "You have a cold.", "You always tell what your cat did.",
         "You are very polite.", "You speak in short sentences.", "You worry about everything.",
         "You just came back from a journey.", "You are trying to eat less sugar.", "You are packing boxes.",
         "You believe everything was better in the past.", "You have just won a small prize.", "You are waiting for a visitor."]
PASSING = ["a noise in your roof", "the new neighbour's dog", "a song you cannot get out of your head", "your grandmother's advice",
           "a film you saw", "the price of tomatoes", "a letter that never came", "your knees", "the swallows are back",
           "a strange dream", "the bus that is always late", "a book you cannot finish", "your brother's wedding", "a broken heater",
           "learning to swim", "the smell of rain", "a lost button", "the football match", "a cake that went wrong", "the moon last night",
           "your first job", "a tree that must be cut", "a phone that rings at night", "the mayor's new hat"]
JOBS = ["baker", "teacher", "nurse", "fisher", "librarian", "mechanic", "gardener", "musician", "carpenter", "postal worker",
        "retired sailor", "student", "cook", "tailor", "beekeeper", "photographer", "bus driver", "vet", "painter", "watchmaker"]
FIRST = {
    "es": "Lucía Mateo Carmen Diego Elena Javier Pilar Tomás Inés Rafael Marta Andrés Rosa Pablo Teresa Hugo Clara Sergio Nuria Manuel Alicia Bruno Beatriz Óscar Silvia Ramón Julia Víctor Irene Gonzalo",
    "fr": "Camille Étienne Louise Mathieu Hélène Antoine Margot Julien Odile Pascal Claire Bastien Noémie Gérard Sylvie Lucas Agathe Denis Juliette Thierry Colette Maxime Élodie Yves Manon Olivier Solange Rémi Brigitte Fabien",
    "de": "Greta Jonas Helga Lukas Ingrid Matthias Ute Felix Sabine Karl Hannah Dieter Lena Otto Birgit Moritz Frieda Jürgen Clara Bernd Annika Ludwig Petra Emil Renate Tobias Marlene Stefan Gisela Anton",
    "it": "Giulia Marco Chiara Lorenzo Elena Paolo Francesca Davide Rosa Matteo Silvia Antonio Lucia Pietro Caterina Enrico Bianca Stefano Teresa Giorgio Alice Bruno Marta Vincenzo Irene Tommaso Nora Fabio Agnese Riccardo",
    "pt": "Inês Tiago Beatriz Rui Marta João Helena Duarte Teresa Nuno Clara Miguel Rosa Pedro Sofia Artur Leonor Vasco Alice Bruno Catarina Henrique Joana Luís Matilde Sérgio Amélia Gonçalo Lídia Fernando",
    "en": "Alice Oliver Maggie Thomas Ruth Henry Grace Walter Nora Simon Hazel George Lucy Arthur Edith Jack Molly Peter Iris Daniel Rose Edward Martha Leo Agnes Victor Daisy Hugh Clara Samuel"}
LAST = {
    "es": "Romero Vidal Ortega Campos Navarro Soler Ibáñez Prieto Luna Márquez Herrera Bravo",
    "fr": "Marchand Delacour Perrin Lemaire Rousselle Garnier Vasseur Collin Bertin Moreau Duval Fabre",
    "de": "Brandt Keller Vogel Lorenz Sommer Winkler Pfeiffer Arnold Busch Krämer Engel Seidel",
    "it": "Ferri Bellini Marchetti Sala Conti Gallo Rinaldi Moretti Fontana Serra Villa Greco",
    "pt": "Almeida Teixeira Moura Pinto Carvalho Nogueira Rocha Barros Vieira Lopes Matos Cardoso",
    "en": "Whitby Marlow Ashford Pike Holloway Finch Barlow Thorne Webb Carter Lacey Moss"}


def said(kind, code, lang):
    """The ways to say one thing in one language."""
    table = {"day": DAYS, "hour": HOURS, "place": PLACES, "gift": GIFTS, "thing": THINGS, "clue": CLUES, "event": EVENTS}[kind]
    return table[code].split(";")[ORDER.index(lang)].split("|")
