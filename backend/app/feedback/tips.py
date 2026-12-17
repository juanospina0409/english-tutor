"""Short tips, in Spanish, for the English sounds Spanish speakers usually miss.

Keyed by the expected (normalized) phoneme. Written once by hand, so the card never
depends on the language model for pronunciation advice.
"""

TIPS: dict[str, str] = {
    "θ": "«th» sin voz: saca la punta de la lengua entre los dientes y sopla; no es «t» ni «s».",
    "ð": "«th» con voz: lengua entre los dientes y que vibre la garganta; no es «d».",
    "v": "Dientes de arriba sobre el labio de abajo y que vibre; no es «b».",
    "z": "Es una «s» que zumba, como una abeja.",
    "ʒ": "Como «sh» pero con vibración (vision, usually).",
    "ʃ": "«sh», como cuando pides silencio.",
    "dʒ": "Una «d» pegada a una «y» fuerte (job, village).",
    "h": "Solo aire suave; no es una «j» española.",
    "ɹ": "La «r» inglesa no vibra: recoge la lengua hacia atrás sin tocar el paladar.",
    "ŋ": "«ng» con la lengua atrás; no termines con una «g» marcada.",
    "w": "Labios redondos, como una «u» rápida antes de la vocal.",
    "j": "Una «i» rápida antes de la vocal (you, beautiful).",
    "ɪ": "«i» corta y relajada, entre «i» y «e» (live, sit).",
    "i": "«i» larga y tensa; estira los labios (leave, seat).",
    "æ": "Abre mucho la boca, entre «a» y «e» (cat, bad).",
    "ʌ": "«a» corta y relajada, sin abrir mucho (cup, love).",
    "ə": "Vocal débil: casi no suena, como una «e» muy floja.",
    "ɚ": "Vocal con «r»: lengua recogida hacia atrás, sin vibrar (water, teacher).",
    "ɜ": "Vocal con «r»: lengua recogida hacia atrás, sin vibrar (work, her).",
    "ʊ": "«u» corta y relajada (book, good).",
    "u": "«u» larga y redonda (food, school).",
    "ɑ": "«a» abierta, desde el fondo de la boca (father, hot).",
    "ɔ": "«o» abierta y larga (thought, walk).",
    "ɛ": "«e» abierta (bed, said).",
    "eɪ": "Diptongo: termina cerrando en «i» (great, say).",
    "oʊ": "Diptongo: termina cerrando en «u» (go, so).",
    "aɪ": "Diptongo «ai» completo (time, like).",
    "aʊ": "Diptongo «au» completo (about, south).",
    "əl": "«l» final oscura: la lengua sube al final, casi sin vocal (table, people).",
}

CONSONANT_ENDINGS = set("ptkbdgfvszmnl") | {"θ", "ð", "ʃ", "dʒ", "tʃ", "ŋ"}


def tip_for(expected: str, heard: str | None) -> str:
    if heard is None and expected in CONSONANT_ENDINGS:
        return f"Se perdió el sonido /{expected}/: pronúncialo, sobre todo al final de palabra."
    if expected in TIPS:
        return TIPS[expected]
    return f"Revisa el sonido /{expected}/."
