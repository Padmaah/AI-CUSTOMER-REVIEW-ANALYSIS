"""
nlp_engine.py
-------------
Multilingual sentiment & meaning analyzer for English, Tamil, and Thanglish.
Zero external paid APIs: combines VADER with curated Tamil/Thanglish lexicons,
negation handling, clause-level praise/complaint separation, ambiguity/sarcasm
flagging, and context-aware review reply draft generation.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

_VADER = SentimentIntensityAnalyzer()

# Unicode range for Tamil script: U+0B80 .. U+0BFF
_TAMIL_CHAR_RE = re.compile(r"[\u0B80-\u0BFF]")
_LATIN_WORD_RE = re.compile(r"[a-zA-Z]+(?:'[a-zA-Z]+)?")
_TAMIL_WORD_RE = re.compile(r"[\u0B80-\u0BFF]+")
_EMOJI_OR_SYMBOL_RE = re.compile(r"^[\W\d_]+$", re.UNICODE)

# Markers that reliably indicate Thanglish (romanized Tamil)
THANGLISH_MARKERS = {
    "romba", "nalla", "nallaa", "nallaruku", "nallarukku", "iruku", "irukku",
    "irundhuchu", "irundhadhu", "irundha", "illa", "illai", "illama", "illaama",
    "aana", "aanal", "aanaa", "sema", "semma", "mokka", "mokkai", "mosam",
    "mosama", "mosamaa", "kashtam", "kaduppu", "kodumai", "kuppai", "tharam",
    "tharamana", "arpudham", "arputham", "sirappu", "sirandhadhu", "migavum",
    "mika", "konjam", "nandri", "vanakkam", "vanthuchu", "vandhuchu", "varala",
    "varla", "pogala", "poiduchu", "poitu", "poyiduchu", "panna", "pannanga",
    "panranga", "pannunen", "panninom", "paathanga", "paathen", "solra",
    "solla", "sollunga", "sonnanga", "kudukka", "kodukkala", "kedaikala",
    "kedaichadhu", "mudiyala", "mudila", "aagala", "aagudhu", "aachu",
    "theriyala", "therla", "theriyum", "pudikkala", "pidikala", "pidikkala",
    "pidichiruku", "pidichirukku", "pidichadhu", "sari", "seri", "sarila",
    "serila", "thappa", "thappu", "thavaru", "unga", "enga", "naan", "naanga",
    "neenga", "idhu", "adhu", "idhula", "adhula", "ella", "ellam", "ellaame",
    "dhan", "thaan", "kooda", "maaten", "maataanga", "venum", "vena",
    "vendam", "vendaam", "paaka", "keka", "ketka", "neram", "paisa", "selavu",
    "athigam", "adhigam", "kuraivu", "marubadiyum", "mudhal", "kadasila",
    "kadasil", "thollai", "kovam", "santhosham", "sandhosham", "kuzhappam",
    "nambikkai", "nambika", "suthama", "sutham", "asuttam", "azhukku",
    "azhugga", "alukku", "sogam", "bayam", "valai", "velai", "vela", "nalla",
    "vera", "ketta", "kettadhu", "kettadha", "porumai", "porumaiya",
    "arivu", "thelivu", "thelivaga", "ulagam", "naal", "oru", "rendu",
    "moonu", "innaiku", "nethu", "naalaiku", "rombaa", "rombo", "superaa",
    "supera", "worthu", "westu", "wastu", "bayangaram", "bayangarama",
    "kattanam", "marundhu", "maruthuvam", "maruthuvar", "valikkudhu",
    "kattidam", "vagu", "padippu", "paadam", "aasiyar", "velai", "seitha",
    "seiranga", "seiyala", "nallaeruku", "nallaerukku", "nallailla",
}

# Multi-word phrase sentiment overrides (checked BEFORE individual tokens)
# Values are on roughly [-1.0, +1.0] scale.
MULTILINGUAL_PHRASE_SCORES: List[Tuple[str, float]] = [
    # Thanglish / Tanglish negative phrases
    ("nalla illa", -0.78),
    ("nalla illai", -0.78),
    ("nallailla", -0.78),
    ("nallaa illa", -0.78),
    ("sari illa", -0.72),
    ("sari illai", -0.72),
    ("seri illa", -0.72),
    ("worth illa", -0.75),
    ("worthu illa", -0.75),
    ("worth less", -0.80),
    ("time waste", -0.78),
    ("paisa waste", -0.85),
    ("money waste", -0.82),
    ("romba mosam", -0.90),
    ("romba late", -0.72),
    ("romba neram", -0.58),
    ("romba costly", -0.68),
    ("romba expensive", -0.68),
    ("romba kashtam", -0.72),
    ("romba kaduppu", -0.80),
    ("romba slow", -0.68),
    ("romba worst", -0.92),
    ("romba dirty", -0.80),
    ("romba crowd", -0.45),
    ("response illa", -0.74),
    ("response ille", -0.74),
    ("reply illa", -0.72),
    ("support illa", -0.72),
    ("respect illa", -0.82),
    ("maryadhai illa", -0.82),
    ("clean illa", -0.72),
    ("sutham illa", -0.76),
    ("clarity illa", -0.60),
    ("placement illa", -0.75),
    ("useful illa", -0.68),
    ("help illa", -0.65),
    ("correct illa", -0.65),
    ("proper illa", -0.65),
    ("work aagala", -0.72),
    ("solve aagala", -0.70),
    ("mudiyala", -0.50),
    ("pudikkala", -0.70),
    ("pidikala", -0.70),
    ("pidikkala", -0.70),
    ("care illa", -0.76),
    ("no proper", -0.62),
    ("not clean", -0.68),
    ("not good", -0.68),
    ("not helpful", -0.66),
    ("not worth", -0.72),
    ("not satisfied", -0.74),
    ("not recommended", -0.80),
    ("dont recommend", -0.80),
    ("don't recommend", -0.80),
    ("never visit", -0.82),
    ("never join", -0.82),
    ("worst experience", -0.90),
    ("bad experience", -0.75),
    ("waste of time", -0.82),
    ("waste of money", -0.85),
    ("over priced", -0.65),
    ("hidden charges", -0.72),
    ("extra charges", -0.62),
    ("waiting time", -0.30),
    ("long wait", -0.62),
    ("delayed response", -0.62),
    ("poor hygiene", -0.76),
    ("rude staff", -0.82),
    ("rude behavior", -0.84),
    ("no response", -0.72),
    ("no parking", -0.42),
    ("no follow up", -0.58),
    # Thanglish positive phrases
    ("vera level", 0.88),
    ("romba nalla", 0.82),
    ("romba nallaruku", 0.86),
    ("romba nallarukku", 0.86),
    ("nalla iruku", 0.72),
    ("nalla irukku", 0.72),
    ("nalla irundhuchu", 0.72),
    ("nalla irundhadhu", 0.72),
    ("super aa", 0.80),
    ("sema super", 0.88),
    ("semma super", 0.88),
    ("romba super", 0.86),
    ("romba happy", 0.82),
    ("romba helpful", 0.80),
    ("romba clean", 0.76),
    ("romba friendly", 0.78),
    ("romba useful", 0.78),
    ("romba polite", 0.76),
    ("romba fast", 0.74),
    ("romba caring", 0.82),
    ("romba patient", 0.76),
    ("porumaiya sonnanga", 0.76),
    ("nalla teach", 0.78),
    ("nalla treat", 0.78),
    ("nalla explain", 0.76),
    ("nalla care", 0.80),
    ("nalla support", 0.76),
    ("paisa vasool", 0.82),
    ("value for money", 0.76),
    ("highly recommend", 0.86),
    ("well organized", 0.74),
    ("very caring", 0.80),
    ("very supportive", 0.78),
    ("very clean", 0.76),
    ("zero wait", 0.72),
    ("quick response", 0.72),
    ("on time", 0.56),
    # Tamil script negative phrases
    ("நல்லா இல்ல", -0.80),
    ("நல்லா இல்லை", -0.80),
    ("நன்றாக இல்லை", -0.80),
    ("சரி இல்ல", -0.74),
    ("சரி இல்லை", -0.74),
    ("சரியில்லை", -0.74),
    ("ரொம்ப மோசம்", -0.90),
    ("மிகவும் மோசம்", -0.90),
    ("ரொம்ப தாமதம்", -0.74),
    ("ரொம்ப நேரம்", -0.58),
    ("நேரம் வீண்", -0.80),
    ("பணம் வீண்", -0.85),
    ("சுத்தமாக இல்லை", -0.78),
    ("சுத்தம் இல்லை", -0.76),
    ("மரியாதை இல்லை", -0.82),
    ("பதில் இல்லை", -0.74),
    ("கவனிப்பு இல்லை", -0.78),
    ("பிடிக்கவில்லை", -0.72),
    ("பிடிக்கல", -0.70),
    ("முடியவில்லை", -0.52),
    ("கூடுதல் கட்டணம்", -0.68),
    ("மிகவும் விலை", -0.62),
    ("பயன் இல்லை", -0.72),
    ("வேஸ்ட்", -0.80),
    ("வேலைக்கு ஆகாது", -0.82),
    # Tamil script positive phrases
    ("ரொம்ப நல்லா", 0.84),
    ("மிகவும் நன்று", 0.86),
    ("மிகவும் நல்லது", 0.84),
    ("நல்லா இருக்கு", 0.74),
    ("நல்லா இருந்தது", 0.74),
    ("வேற லெவல்", 0.88),
    ("ரொம்ப பிடிச்சிருக்கு", 0.84),
    ("ரொம்ப உதவியா", 0.80),
    ("நல்ல கவனிப்பு", 0.80),
    ("நல்ல சேவை", 0.78),
    ("மிகவும் சுத்தம்", 0.78),
    ("ரொம்ப சுத்தம்", 0.76),
    ("சரியான நேரம்", 0.62),
    ("பணத்திற்கு ஏற்றது", 0.78),
    ("கண்டிப்பாக பரிந்துரை", 0.86),
]

# Single-word Tamil & Thanglish sentiment lexicon
TAMIL_THANGLISH_LEXICON: Dict[str, float] = {
    # Thanglish positive
    "nalla": 0.62, "nallaa": 0.62, "nallaruku": 0.72, "nallarukku": 0.72,
    "nallaeruku": 0.72, "nallaerukku": 0.72, "sema": 0.75, "semma": 0.75,
    "super": 0.72, "superaa": 0.78, "supera": 0.76, "supper": 0.70,
    "mass": 0.68, "tharam": 0.72, "tharamana": 0.75, "arpudham": 0.82,
    "arputham": 0.82, "sirappu": 0.75, "sirandhadhu": 0.78, "nandri": 0.60,
    "santhosham": 0.76, "sandhosham": 0.76, "porumai": 0.58, "porumaiya": 0.62,
    "thelivu": 0.60, "thelivaga": 0.62, "sutham": 0.60, "suthama": 0.55,
    "pidichiruku": 0.72, "pidichirukku": 0.72, "pidichadhu": 0.72, "pudichiruku": 0.72,
    "worthu": 0.68, "neat": 0.58, "arumai": 0.80, "azhaga": 0.68,
    "azhagu": 0.66, "nambikkai": 0.60, "vasool": 0.65, "sari": 0.25, "seri": 0.22,
    "kushi": 0.66, "bestu": 0.75,
    # Thanglish negative
    "mosam": -0.78, "mosama": -0.80, "mosamaa": -0.80, "mokka": -0.72,
    "mokkai": -0.72, "kuppai": -0.82, "kashtam": -0.66, "kaduppu": -0.78,
    "kodumai": -0.82, "thollai": -0.68, "kovam": -0.70, "kuzhappam": -0.58,
    "thappa": -0.62, "thappu": -0.62, "thavaru": -0.58, "sarila": -0.68,
    "serila": -0.68, "pudikkala": -0.72, "pidikala": -0.72, "pidikkala": -0.72,
    "varala": -0.42, "varla": -0.42, "pogala": -0.40, "aagala": -0.48,
    "mudiyala": -0.48, "mudila": -0.48, "seiyala": -0.48, "kodukkala": -0.50,
    "kedaikala": -0.50, "theriyala": -0.35, "asuttam": -0.74, "azhukku": -0.74,
    "alukku": -0.74, "sogam": -0.58, "bayam": -0.45, "ketta": -0.72,
    "kettadhu": -0.74, "westu": -0.76, "wastu": -0.76, "waste": -0.78,
    "late": -0.48, "delay": -0.55, "delayed": -0.58, "costly": -0.52,
    "crowded": -0.42, "rude": -0.74, "dirty": -0.72, "messy": -0.62,
    "confusing": -0.56, "unprofessional": -0.74, "overpriced": -0.68,
    "unhygienic": -0.78, "negligent": -0.82, "careless": -0.72,
    "outdated": -0.58, "boring": -0.58, "crowding": -0.42,
    # Tamil Unicode positive
    "நன்று": 0.72, "நல்ல": 0.62, "நல்லா": 0.64, "நல்லது": 0.66, "நன்றாக": 0.68,
    "சூப்பர்": 0.78, "அற்புதம்": 0.85, "அருமை": 0.80, "சிறப்பு": 0.75, "சிறந்தது": 0.80,
    "நன்றி": 0.62, "மகிழ்ச்சி": 0.78, "சந்தோஷம்": 0.78, "சுத்தம்": 0.64, "சுத்தமான": 0.68,
    "உதவி": 0.56, "உதவியாக": 0.64, "தெளிவு": 0.60, "தெளிவாக": 0.64, "பொறுமை": 0.62,
    "பொறுமையாக": 0.66, "விரைவு": 0.58, "விரைவாக": 0.62, "பயனுள்ள": 0.68,
    "பிடிச்சிருக்கு": 0.76, "பிடித்திருந்தது": 0.76, "நம்பிக்கை": 0.62,
    "மரியாதை": 0.60, "கவனிப்பு": 0.52, "திருப்தி": 0.74, "திருப்திகரமாக": 0.74,
    "அன்பான": 0.68, "அருமையான": 0.80, "தரமான": 0.74, "சிறப்பாக": 0.76,
    # Tamil Unicode negative
    "மோசம்": -0.80, "மோசமான": -0.82, "மோசமாக": -0.82, "தாமதம்": -0.68, "தாமதமாக": -0.68,
    "கஷ்டம்": -0.68, "கொடுமை": -0.84, "குப்பை": -0.82, "வீண்": -0.78, "கோபம்": -0.74,
    "குழப்பம்": -0.60, "தவறு": -0.64, "தவறான": -0.66, "தொல்லை": -0.70, "அழுக்கு": -0.76,
    "அசுத்தம்": -0.78, "சோகம்": -0.60, "பயம்": -0.45, "கூட்டம்": -0.35, "அதிகம்": -0.22,
    "வேலைக்காகாது": -0.82, "மரியாதையற்ற": -0.80, "கவனக்குறைவு": -0.80,
    "பிடிக்கவில்லை": -0.72, "திருப்தியில்லை": -0.74, "சரியில்லை": -0.74,
    "அதிர்ச்சி": -0.58, "புரிதலின்மை": -0.55,
}

# Negation tokens across English, Thanglish, Tamil
NEGATION_WORDS = {
    "not", "no", "never", "hardly", "barely", "without", "none", "nothing",
    "neither", "nor", "dont", "don't", "didnt", "didn't", "doesnt", "doesn't",
    "cant", "can't", "couldnt", "couldn't", "wasnt", "wasn't", "werent", "weren't",
    "isnt", "isn't", "arent", "aren't", "wont", "won't", "wouldnt", "wouldn't",
    "illa", "illai", "ille", "illaama", "illama", "koodadhu",
    "இல்லை", "இல்ல", "அல்ல", "மாட்டேன்", "வில்லை",
}

# Intensifiers across English, Thanglish, Tamil
INTENSIFIERS = {
    "very": 1.25, "extremely": 1.35, "super": 1.25, "really": 1.2, "so": 1.15,
    "too": 1.15, "romba": 1.3, "rombaa": 1.32, "sema": 1.28, "semma": 1.28,
    "migavum": 1.35, "mika": 1.3, "ரொம்ப": 1.3, "மிகவும்": 1.35, "மிக": 1.3,
}

# Clause contrast conjunctions for splitting praise & complaint inside ONE review
# Uses negative lookbehind on titles (Dr., Mr., Mrs., Ms., Prof.) so names stay intact!
_CONTRAST_SPLIT_RE = re.compile(
    r"(?:(?<!\bDr)(?<!\bMr)(?<!\bMs)(?<!\bMrs)(?<!\bProf)(?<!\bSt)\s*[.!?;|\n]+\s*)"
    r"|(?:\s*,?\s+\b(?:but|however|although|though|yet|except|whereas|aana|aanal|aanaa|ana|but\s+then|on\s+the\s+other\s+hand)\b\s*,?\s*)"
    r"|(?:\s*,?\s+(?:ஆனால்|ஆனா|இருந்தாலும்|என்றாலும்|பட்|ஆனாலும்)\s*,?\s*)",
    re.IGNORECASE,
)

# Secondary soft split for comma-separated opposite sentiments
_SOFT_COMMA_RE = re.compile(r"\s*,\s*")

# Sarcasm & irony indicators
_SARCASM_PATTERNS = [
    re.compile(r"\bthanks?\s+for\s+nothing\b", re.I),
    re.compile(r"\bgreat[,\s]+(?:another|more|again|wait|delay|error|issue|bug|charge)\b", re.I),
    re.compile(r"\blove\s+(?:waiting|delays?|errors?|bugs?|paying\s+extra|being\s+ignored)\b", re.I),
    re.compile(r"\bawesome\s+(?:delay|wait|excuse|mistake|charge|mess)\b", re.I),
    re.compile(r"\bwow\s+(?:so\s+fast|what\s+a\s+joke|amazing\s+service).*(?:hour|wait|delay|day|week|never|nothing|still)", re.I),
    re.compile(r"\byeah\s+right\b", re.I),
    re.compile(r"\boh\s+great\b", re.I),
    re.compile(r"\bnice\s+way\s+to\b", re.I),
    re.compile(r"\bsuper\s+late\b", re.I),
    re.compile(r"\bwhat\s+a\s+(?:joke|farce|circus)\b", re.I),
    re.compile(r"\b(?:\d+\s*hours?|days?)\b.*\b(?:so\s+fast|lightning|quick|great|awesome)\b", re.I),
    re.compile(r"\b(?:so\s+fast|quick|great|awesome)\b.*\b(?:took\s+\d+\s*(?:hours?|days?|weeks?)|still\s+waiting)\b", re.I),
]

_AMBIGUOUS_PHRASES = {
    "ok", "okay", "k", "fine", "hmm", "hmmm", "average", "avg", "idk",
    "maybe", "normal", "nothing", "na", "nil", "test", "testing", "meh",
    "so so", "soso", "whatever", "no comments", "no comment", "nothing much",
    "sari", "seri", "ok ok", "parava illa", "paravala", "paravalai", "பரவாயில்லை",
    "சரி", "நடந்தது",
}


def detect_language(text: str) -> str:
    """
    Classify review language into:
    'English', 'Tamil', 'Thanglish', 'Tamil + English', or 'Unknown'.
    """
    clean = (text or "").strip()
    if not clean or _EMOJI_OR_SYMBOL_RE.match(clean):
        return "Unknown"

    tamil_chars = len(_TAMIL_CHAR_RE.findall(clean))
    latin_words = [w.lower() for w in _LATIN_WORD_RE.findall(clean)]
    latin_chars = sum(len(w) for w in latin_words)

    if tamil_chars > 0:
        if len(latin_words) >= 2 and latin_chars >= tamil_chars * 0.45:
            return "Tamil + English"
        return "Tamil"

    if not latin_words:
        return "Unknown"

    thanglish_hits = sum(1 for w in latin_words if w in THANGLISH_MARKERS)
    if thanglish_hits >= 2 or (thanglish_hits == 1 and len(latin_words) <= 6):
        return "Thanglish"
    # Phrase hit check for short Thanglish phrases
    low = clean.lower()
    if any(p in low for p in ("nalla illa", "sari illa", "vera level", "romba ", "paisa vasool", "time waste")):
        return "Thanglish"

    return "English"


def _score_multilingual_lexicon(text: str) -> Tuple[float, int]:
    """
    Score Tamil and Thanglish phrases + tokens with negation and intensifier awareness.
    Returns (average_polarity_in_-1_1, hit_count).
    """
    working = text.lower()
    matched_scores: List[float] = []

    # 1. Match multi-word phrases first (longest first) and mask them out
    for phrase, score in sorted(MULTILINGUAL_PHRASE_SCORES, key=lambda x: len(x[0]), reverse=True):
        if phrase in working:
            # Word-boundary-safe check for Latin phrases
            if re.search(r"^[a-z]", phrase):
                pattern = re.compile(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)")
                found = pattern.findall(working)
                if found:
                    matched_scores.extend([score] * len(found))
                    working = pattern.sub(" ", working)
            else:
                count = working.count(phrase)
                matched_scores.extend([score] * count)
                working = working.replace(phrase, " ")

    # 2. Match individual tokens (English/Thanglish + Tamil script)
    tokens = re.findall(r"[\u0B80-\u0BFF]+|[a-zA-Z]+(?:'[a-zA-Z]+)?", working)
    for i, tok in enumerate(tokens):
        if tok not in TAMIL_THANGLISH_LEXICON:
            continue
        base_score = TAMIL_THANGLISH_LEXICON[tok]

        # Check intensifier immediately before
        multiplier = 1.0
        if i > 0 and tokens[i - 1] in INTENSIFIERS:
            multiplier = INTENSIFIERS[tokens[i - 1]]

        # Check negation BEFORE (English style: "not clean") or AFTER (Tamil/Thanglish: "nalla illa")
        negated = False
        prev_window = tokens[max(0, i - 2):i]
        next_window = tokens[i + 1:min(len(tokens), i + 2)]
        if any(w in NEGATION_WORDS for w in prev_window):
            negated = True
        elif base_score > 0 and any(w in {"illa", "illai", "ille", "இல்லை", "இல்ல", "அல்ல", "வில்லை"} for w in next_window):
            negated = True

        score = base_score * multiplier
        if negated:
            score = -score * 0.85

        matched_scores.append(max(-1.0, min(1.0, score)))

    if not matched_scores:
        return 0.0, 0

    # Combine with mild saturation like VADER so multiple strong cues push towards +/-1
    total = sum(matched_scores)
    # Smooth normalization: total / sqrt(total^2 + 1.2)
    norm = total / ((total * total + 1.2) ** 0.5)
    return round(max(-1.0, min(1.0, norm)), 4), len(matched_scores)


# Domain-safe neutralizations before passing to VADER (e.g. hospital "Block B" is a building, not an obstruction)
_VADER_NEUTRALIZE_RE = re.compile(r"\bblock\s+[a-z0-9]\b", re.IGNORECASE)


def score_text_multilingual(text: str) -> Dict[str, Any]:
    """
    Combine VADER (for English structure/punctuation/emojis) with our
    Tamil/Thanglish phrase & token lexicon.
    """
    clean = (text or "").strip()
    if not clean:
        return {"compound": 0.0, "pos": 0.0, "neu": 1.0, "neg": 0.0, "lex_hits": 0}

    vader_input = _VADER_NEUTRALIZE_RE.sub("building section", clean)
    vader = _VADER.polarity_scores(vader_input)
    v_comp = float(vader["compound"])
    lex_comp, lex_hits = _score_multilingual_lexicon(clean)

    # Blend thoughtfully:
    # - If lexicon hit Tamil/Thanglish phrases strongly and VADER returned near-zero, trust lexicon.
    # - If both fired strongly, average with slight weight to the stronger signal.
    if lex_hits > 0:
        if abs(v_comp) < 0.08:
            compound = lex_comp
        elif (v_comp > 0 and lex_comp < -0.25) or (v_comp < 0 and lex_comp > 0.25):
            # Conflicting signals (e.g. "super late" or "good but nalla illa") -> trust phrase-aware lexicon more
            compound = round(0.3 * v_comp + 0.7 * lex_comp, 4)
        else:
            compound = round(0.45 * v_comp + 0.55 * lex_comp, 4)
    else:
        compound = round(v_comp, 4)

    compound = max(-1.0, min(1.0, compound))

    # Derive balanced pos/neu/neg display scores when lexicon overrides VADER
    pos = float(vader["pos"])
    neu = float(vader["neu"])
    neg = float(vader["neg"])
    if lex_hits > 0 and abs(v_comp) < 0.08:
        if compound >= 0.05:
            pos = round(min(1.0, 0.25 + abs(compound) * 0.65), 4)
            neg = 0.0
            neu = round(max(0.0, 1.0 - pos), 4)
        elif compound <= -0.05:
            neg = round(min(1.0, 0.25 + abs(compound) * 0.65), 4)
            pos = 0.0
            neu = round(max(0.0, 1.0 - neg), 4)

    return {
        "compound": round(compound, 4),
        "pos": round(pos, 4),
        "neu": round(neu, 4),
        "neg": round(neg, 4),
        "lex_hits": lex_hits,
    }


def _split_into_clauses(text: str) -> List[str]:
    """
    Split a review into meaningful clauses on sentences & contrast conjunctions
    (English + Thanglish + Tamil) so praise and complaints can be extracted separately.
    """
    raw_parts = _CONTRAST_SPLIT_RE.split(text)
    clauses: List[str] = []

    for part in raw_parts:
        p = part.strip(" \t\r\n,.;:-")
        if not p or len(p) < 3:
            continue
        # If a single long chunk contains a comma, check if both halves carry opposite sentiment
        if "," in p and len(p.split()) >= 6:
            subparts = [sp.strip(" \t\r\n,.;:-") for sp in _SOFT_COMMA_RE.split(p) if len(sp.strip()) >= 4]
            if len(subparts) >= 2:
                scores = [score_text_multilingual(sp)["compound"] for sp in subparts]
                has_pos = any(s >= 0.15 for s in scores)
                has_neg = any(s <= -0.15 for s in scores)
                if has_pos and has_neg:
                    clauses.extend(subparts)
                    continue
        clauses.append(p)

    return clauses if clauses else [text.strip()]


def extract_praise_and_complaints(text: str) -> Tuple[List[str], List[str]]:
    """
    Identify praise statements and complaint statements separately within the same review.
    Returns (praise_points, complaint_points).
    """
    clauses = _split_into_clauses(text)
    praise: List[str] = []
    complaints: List[str] = []

    for clause in clauses:
        scored = score_text_multilingual(clause)
        comp = scored["compound"]
        # Slightly tighter threshold for individual clauses so mild facts stay neutral
        if comp >= 0.14:
            praise.append(clause)
        elif comp <= -0.14:
            complaints.append(clause)

    return praise, complaints


def _check_sarcasm(text: str) -> bool:
    """Detect common sarcastic or ironic phrasing."""
    return any(pat.search(text) for pat in _SARCASM_PATTERNS)


def _score_bucket(compound: float) -> str:
    """Group compound scores into 5 human-readable intensity buckets."""
    if compound <= -0.5:
        return "Very Negative"
    if compound <= -0.05:
        return "Negative"
    if compound < 0.05:
        return "Neutral"
    if compound < 0.5:
        return "Positive"
    return "Very Positive"


def _parse_numeric_rating(rating: Any) -> Optional[float]:
    if rating is None or rating == "":
        return None
    try:
        val = float(str(rating).strip().split("/")[0].replace("★", "").strip())
        if 0 <= val <= 5:
            return val
    except (TypeError, ValueError):
        return None
    return None


def analyze_single_review(text: str, rating: Any = None) -> Dict[str, Any]:
    """
    Full Version 2 NLP evaluation of one customer review:
    - Language detection (English / Tamil / Thanglish / Tamil + English / Unknown)
    - Overall multilingual sentiment score
    - Separate praise_points & complaint_points
    - Mixed sentiment detection (when both praise and complaints appear)
    - Ambiguity, sarcasm, rating-mismatch, and low-confidence flagging
    """
    clean = " ".join(str(text or "").split())
    language = detect_language(clean)
    scores = score_text_multilingual(clean)
    compound = scores["compound"]

    praise_points, complaint_points = extract_praise_and_complaints(clean)
    has_mixed = bool(praise_points and complaint_points)

    # Base polarity (purely from overall compound score, useful for charts & averages)
    if compound >= 0.05:
        base_sentiment = "Positive"
    elif compound <= -0.05:
        base_sentiment = "Negative"
    else:
        base_sentiment = "Neutral"

    # V2 primary sentiment label elevates dual-intent reviews to 'Mixed'
    sentiment = "Mixed" if has_mixed else base_sentiment

    # ---- Flag reviews that are difficult to interpret ----
    flags: List[str] = []
    word_tokens = re.findall(r"[\u0B80-\u0BFF]+|[a-zA-Z]+", clean)
    low_clean = re.sub(r"[^a-zA-Z\u0B80-\u0BFF\s]", "", clean.lower()).strip()
    is_sarcastic = _check_sarcasm(clean)
    rating_num = _parse_numeric_rating(rating)

    if language == "Unknown" or _EMOJI_OR_SYMBOL_RE.match(clean):
        flags.append("Symbols/emojis only — no clear text")
    elif low_clean in _AMBIGUOUS_PHRASES or len(word_tokens) <= 2 or len(clean) < 10:
        flags.append("Very short or vague wording")

    if is_sarcastic:
        flags.append("Possible sarcasm or irony")

    if has_mixed:
        flags.append("Contains both praise and complaint")

    if rating_num is not None:
        if rating_num >= 4 and compound <= -0.15:
            flags.append(f"Rating mismatch ({rating_num:g}★ vs negative text)")
        elif rating_num <= 2 and compound >= 0.15:
            flags.append(f"Rating mismatch ({rating_num:g}★ vs positive text)")
        elif rating_num <= 2 and language == "Unknown":
            flags.append(f"Low rating ({rating_num:g}★) with unclear text")

    if re.search(r"(\?!|!\?|\?{2,})", clean) and -0.25 < compound < 0.25:
        flags.append("Unclear tone or questioning punctuation")

    # Determine confidence level
    high_risk_flags = [
        f for f in flags
        if f != "Contains both praise and complaint"
    ]
    if high_risk_flags:
        confidence = "Low"
    elif has_mixed or abs(compound) < 0.15:
        confidence = "Medium"
    else:
        confidence = "High"

    needs_review = bool(high_risk_flags)

    # Helpful human summary for the table / inspector
    if is_sarcastic and compound > -0.1:
        interpretation_note = "Detected sarcastic cue; manual review recommended before classifying as positive."
    elif language == "Unknown":
        interpretation_note = "Could not extract clear language tokens from this review."
    elif needs_review:
        interpretation_note = "Flagged for human verification: " + "; ".join(high_risk_flags) + "."
    elif has_mixed:
        interpretation_note = "Mixed feedback: both praise and complaint identified separately."
    else:
        interpretation_note = ""

    return {
        "language": language,
        "sentiment": sentiment,
        "base_sentiment": base_sentiment,
        "compound": compound,
        "pos_score": scores["pos"],
        "neu_score": scores["neu"],
        "neg_score": scores["neg"],
        "bucket": _score_bucket(compound),
        "praise_points": praise_points[:4],
        "complaint_points": complaint_points[:4],
        "has_mixed_sentiment": has_mixed,
        "needs_review": needs_review,
        "flag_reasons": flags,
        "confidence": confidence,
        "interpretation_note": interpretation_note,
    }


def generate_reply_draft(
    review: Dict[str, Any],
    business_name: str = "Our Team",
    tone: str = "professional",
) -> str:
    """
    Generate a tailored, editable response draft grounded strictly in the review's
    detected sentiment, language, praise points, complaints, and topics.
    """
    author = (review.get("author") or "").strip()
    greeting_name = f" {author.split()[0]}" if author else ""
    biz = (business_name or "Our Team").strip()
    sentiment = review.get("sentiment", "Neutral")
    language = review.get("language", "English")
    topics = review.get("topics") or []
    topic_str = ", ".join(topics[:2]) if topics else "your recent experience"
    praise = review.get("praise_points") or []
    complaints = review.get("complaint_points") or []
    needs_review = bool(review.get("needs_review"))

    if tone == "bilingual" or language in ("Tamil", "Thanglish", "Tamil + English"):
        if sentiment == "Mixed":
            return (
                f"Vanakkam{greeting_name}, ungal feedback-ku romba nandri! "
                f"{topic_str.title()} pathi neenga sonna nalla karuthugaluku thank you. "
                f"Aana ungalukku erpatta siramathirku mannikkavum — idhai udane sari panna "
                f"{biz} team action edukkudhu. Melum udhavikku engalai thodarpu kollunga."
            )
        if sentiment == "Negative":
            return (
                f"Vanakkam{greeting_name}, ungalukku erpatta asowkariyathirku mannikkavum. "
                f"{topic_str.title()} kuritha ungal complaint-ai naanga mukkiyama eduthukkirom. "
                f"Idhai udane investigate panni sari panna {biz} team thayaara irukku. "
                f"Thayavu seidhu ungal details share pannunga, naanga follow up panrom."
            )
        if sentiment == "Positive":
            return (
                f"Vanakkam{greeting_name}, romba nandri! Ungalukku {biz} service "
                f"pidichirukku nu kettu romba santhosham. Ungal aadharaavuku nandri, "
                f"meendum ungalai varaverka aavala irukkom!"
            )
        return (
            f"Vanakkam{greeting_name}, ungal feedback-ai share pannadhuku nandri. "
            f"{biz} service-ai innum better aakka ungal karuthu engalukku romba useful. "
            f"Edhavadhu kurippitta help venumna engalai thodarpu kollunga."
        )

    # English (Professional / Empathetic)
    if tone == "warm":
        if sentiment == "Mixed":
            praise_hint = f"especially your kind words about {topics[0].lower()}" if topics else "the positives you shared"
            return (
                f"Hi{greeting_name}, thank you so much for sharing such honest feedback with {biz}! "
                f"We truly appreciate {praise_hint}. At the same time, we're genuinely sorry about "
                f"the issues you experienced — we've shared your comments with our team so we can fix this right away. "
                f"We'd love the chance to make your next visit much smoother."
            )
        if sentiment == "Positive":
            return (
                f"Hi{greeting_name}, thank you so much for the wonderful review! "
                f"Hearing that you had a great experience with {topic_str} truly makes our day. "
                f"We look forward to serving you again at {biz}!"
            )
        if sentiment == "Negative":
            return (
                f"Hi{greeting_name}, we're really sorry to hear about your experience with {topic_str}. "
                f"That's not the standard we aim for at {biz}, and we want to make it right. "
                f"Could you please reach out to our team with your visit/order details so we can resolve this promptly?"
            )
        return (
            f"Hi{greeting_name}, thank you for taking the time to review {biz}. "
            f"Your feedback helps us keep improving. Please let us know if there's anything specific we can assist you with!"
        )

    # Default: Professional
    if sentiment == "Mixed":
        return (
            f"Hello{greeting_name}, thank you for your balanced feedback for {biz}. "
            f"We are glad parts of your experience stood out positively"
            + (f" ({praise[0][:70]}{'...' if len(praise[0]) > 70 else ''})" if praise else "")
            + ". However, we sincerely apologize for the concern you raised"
            + (f" regarding {topic_str}" if topics else "")
            + ". We are reviewing this with the relevant team and working to improve. "
            f"Please reach out directly if you would like us to follow up on your case."
        )
    if sentiment == "Negative":
        issue_note = f" regarding {topic_str}" if topics else ""
        return (
            f"Hello{greeting_name}, thank you for bringing this to our attention. "
            f"We apologize for the experience you had{issue_note} at {biz}. "
            f"Your feedback has been logged with our operations team for immediate review and corrective action. "
            f"Please contact us directly with your reference details so we can resolve this for you."
        )
    if sentiment == "Positive":
        return (
            f"Hello{greeting_name}, thank you for your positive review of {biz}! "
            f"We are pleased to hear that you were satisfied with {topic_str}. "
            f"We will share your appreciation with our team and look forward to serving you again."
        )
    if needs_review:
        return (
            f"Hello{greeting_name}, thank you for leaving a review for {biz}. "
            f"We want to make sure we fully understand your experience so we can serve you better. "
            f"Could you share a few more details about what went well or what we can improve?"
        )
    return (
        f"Hello{greeting_name}, thank you for sharing your feedback with {biz}. "
        f"We value every customer perspective as we work to improve our services. "
        f"Please feel free to reach out if you have any suggestions or questions."
    )
