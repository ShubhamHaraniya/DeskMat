"""Requests in Hindi, Gujarati and Hinglish, understood in English.

The model does the translating, but a 2-billion-parameter model on its own left words untranslated ("Brightness
ઓછી કરો") and misheard others ("lofi" -> "love"). It now gets worked examples and a word-by-word gloss of the
request made from the words assistants hear most; and if its answer still isn't English, the gloss is used.
Hinglish written in English letters ("youtube pe arijit singh ke gaane chalao") goes the same way.
"""
from __future__ import annotations

import re

INDIC = re.compile(r"[\u0900-\u0D7F\u0600-\u06FF]")

# Common words in requests to a PC: English words written in Devanagari or Gujarati letters, verbs, and the
# little words between them. Longer phrases first (they're matched before their parts).
GLOSS: dict[str, str] = {
    # Hindi (Devanagari)
    "खोल दो": "open", "खोलो": "open", "खोल": "open", "ओपन करो": "open", "बंद करो": "close", "बंद कर दो": "close",
    "बंद": "close", "चला दो": "play", "चलाओ": "play", "बजाओ": "play", "प्ले करो": "play", "रोको": "pause",
    "पॉज़ करो": "pause", "पॉज करो": "pause", "बढ़ाओ": "up", "बढ़ा दो": "up", "तेज़ करो": "louder", "तेज करो": "louder",
    "कम करो": "down", "कम कर दो": "down", "कम": "down", "धीमा करो": "down", "ज़्यादा": "more", "ज्यादा": "more",
    "अगला": "next", "अगली": "next", "पिछला": "previous", "पिछली": "previous", "म्यूट करो": "mute", "म्यूट": "mute",
    "सेट करो": "set", "कर दो": "", "करो": "", "करें": "", "दिखाओ": "show", "ढूंढो": "search", "सर्च करो": "search",
    "वॉल्यूम": "volume", "आवाज़": "volume", "आवाज": "volume", "ब्राइटनेस": "brightness", "रोशनी": "brightness",
    "यूट्यूब": "YouTube", "व्हाट्सएप": "WhatsApp", "क्रोम": "Chrome", "स्पॉटिफाई": "Spotify", "गूगल": "Google",
    "स्क्रीन": "screen", "टैब": "tab", "वीडियो": "video", "गाना": "song", "गाने": "songs", "गानें": "songs",
    "म्यूज़िक": "music", "म्यूजिक": "music", "टाइमर": "timer", "मिनट": "minutes", "सेकंड": "seconds", "घंटा": "hour",
    "कीबोर्ड": "keyboard", "लाइट": "light", "फ़ोल्डर": "folder", "फोल्डर": "folder", "डाउनलोड": "downloads",
    "पहला": "first", "पहली": "first", "पहले": "first", "दूसरा": "second", "दूसरी": "second", "तीसरा": "third",
    "तीसरी": "third", "आखिरी": "last", "आख़िरी": "last", "शॉर्ट्स": "short", "शॉर्ट": "short", "लिंक": "link",
    "रिजल्ट": "result", "प्रोडक्ट": "product", "भेजो": "send", "भेज दो": "send", "मैसेज": "message", "चैट": "chat",
    "वापस जाओ": "go back", "पीछे जाओ": "go back", "नई विंडो": "new window", "नया टैब": "new tab",
    "मीशो": "Meesho", "फ्लिपकार्ट": "Flipkart", "अमेज़न": "Amazon", "अमेजन": "Amazon", "मिंत्रा": "Myntra",
    "स्विगी": "Swiggy", "ज़ोमैटो": "Zomato", "जोमैटो": "Zomato", "इंस्टाग्राम": "Instagram", "हॉटस्टार": "Hotstar",
    "पर": "on", "पे": "on", "में": "in", "का": "", "के": "", "की": "", "को": "", "से": "from", "और": "and",
    # Gujarati
    "ખોલો": "open", "ખોલ": "open", "બંધ કરો": "close", "બંધ": "close", "વગાડો": "play", "ચલાવો": "play",
    "રોકો": "pause", "વધારો": "up", "વધારે": "more", "ઓછી કરો": "down", "ઓછું કરો": "down", "ઓછો કરો": "down",
    "ઓછી": "down", "ઓછું": "down", "ધીમું કરો": "down", "ધીમો કરો": "down", "આગળનું": "next", "આગળનો": "next",
    "પાછળનું": "previous", "મ્યૂટ કરો": "mute", "મ્યુટ કરો": "mute", "કરો": "", "કરી દો": "", "બતાવો": "show",
    "શોધો": "search", "વોલ્યુમ": "volume", "વોલ્યૂમ": "volume", "અવાજ": "volume", "બ્રાઇટનેસ": "brightness",
    "યુટ્યુબ": "YouTube", "યૂટ્યૂબ": "YouTube", "વોટ્સએપ": "WhatsApp", "વ્હોટ્સએપ": "WhatsApp", "ક્રોમ": "Chrome",
    "સ્ક્રીન": "screen", "ટેબ": "tab", "વિડિયો": "video", "વીડિયો": "video", "ગીત": "song", "ગીતો": "songs",
    "ટાઈમર": "timer", "ટાઇમર": "timer", "મિનિટ": "minutes", "સેકન્ડ": "seconds", "કીબોર્ડ": "keyboard",
    "લાઇટ": "light", "ફોલ્ડર": "folder", "લોફી": "lofi", "પર": "on", "માં": "in", "નું": "", "ના": "", "ની": "",
    "નો": "", "ને": "", "અને": "and",
    "પહેલો": "first", "પહેલી": "first", "પહેલું": "first", "બીજો": "second", "બીજી": "second", "બીજું": "second",
    "ત્રીજો": "third", "ત્રીજી": "third", "છેલ્લો": "last", "છેલ્લી": "last", "છેલ્લું": "last", "શોર્ટ્સ": "short",
    "શોર્ટ": "short", "લિંક": "link", "મોકલો": "send", "મેસેજ": "message", "ચેટ": "chat", "પાછા જાઓ": "go back",
    "નવી વિન્ડો": "new window", "નવું ટેબ": "new tab", "મીશો": "Meesho", "ફ્લિપકાર્ટ": "Flipkart",
    "એમેઝોન": "Amazon", "મિંત્રા": "Myntra", "સ્વિગી": "Swiggy", "ઝોમેટો": "Zomato",
}
# Hinglish in English letters
GLOSS_LATIN: dict[str, str] = {
    "khol do": "open", "kholo": "open", "band karo": "close", "band kar do": "close", "chala do": "play",
    "chalao": "play", "bajao": "play", "laga do": "play", "lagao": "play", "roko": "pause", "badhao": "up",
    "badha do": "up", "tez karo": "louder", "kam karo": "down", "kam kar do": "down", "dhima karo": "down",
    "dikhao": "show", "dhundho": "search", "gaana": "song", "gaane": "songs", "gana": "song", "gane": "songs",
    "awaaz": "volume", "awaz": "volume", "aawaz": "volume", "agla": "next", "agli": "next", "pichla": "previous",
    "pe": "on", "par": "on", "mein": "in", "me": "in", "ka": "", "ke": "", "ki": "", "ko": "", "karo": "",
    "kar do": "", "kardo": "", "zara": "", "thoda": "a bit", "jara": "",
    "pehla": "first", "pehli": "first", "pehle": "first", "dusra": "second", "doosra": "second", "dusri": "second",
    "teesra": "third", "tisra": "third", "aakhri": "last", "akhri": "last", "bhejo": "send", "bhej do": "send",
    "wapas jao": "go back", "peeche jao": "go back", "pichhe jao": "go back", "pahelo": "first", "biju": "second",
    "bijo": "second", "chhello": "last", "moklo": "send", "kholo na": "open",
}
_HINGLISH = re.compile(r"\b(?:karo|kar do|kardo|chalao|chala do|bajao|kholo|khol do|band karo|badhao|kam karo|dikhao|"
                       r"bhejo|bhej do|pehla|pehli|dusra|wapas jao|moklo|"
                       r"lagao|laga do|roko|gaane|gaana|awaa?z|aawaz)\b", re.I)

EXAMPLES = [
    ("यूट्यूब पर अरिजीत सिंह के गाने चलाओ", "Play Arijit Singh songs on YouTube"),
    ("व्हाट्सएप खोलो", "Open WhatsApp"),
    ("स्क्रीन की रोशनी कम करो", "Turn the brightness down"),
    ("ટાઈમર 5 મિનિટનો મૂકો", "Set a timer for 5 minutes"),
    ("ક્રોમ બંધ કરો", "Close Chrome"),
    ("spotify pe kishore kumar ke gaane bajao", "Play Kishore Kumar songs on Spotify"),
    ("राज को नमस्ते भेजो", 'Send "नमस्ते" to Raj'),
    ("મીનાને મેસેજ કરો કે હું મોડો આવીશ", 'Send "હું મોડો આવીશ" to Mina'),
]


def is_foreign(text: str) -> bool:
    """A request to translate: Indian script, or Hinglish in English letters."""
    return bool(INDIC.search(text) or _HINGLISH.search(text))


def gloss(text: str) -> str:
    """Word by word, from the list above: rough, in the original word order, but every known word English."""
    t = " " + re.sub(r"\s+", " ", text.strip()) + " "
    table = GLOSS_LATIN if not INDIC.search(text) else GLOSS
    for k in sorted(table, key=len, reverse=True):
        if INDIC.search(k):
            t = t.replace(f" {k} ", f" {table[k]} ")
            if len(k) >= 4:                                 # a word with an ending on it: "ટાઈમરનો"
                t = t.replace(f" {k}", f" {table[k]} ")
        else:
            t = re.sub(rf"(?<![\w]){re.escape(k)}(?![\w])", table[k], t, flags=re.I)
    return re.sub(r"\s+", " ", t).strip()


def reorder(words: str) -> str:
    """'YouTube on lofi songs play' -> 'play lofi songs on YouTube': Hindi and Gujarati put the verb last."""
    w = words.split()
    verbs = {"open", "close", "play", "pause", "show", "search", "mute", "set", "up", "down", "louder", "next", "previous"}
    if w and w[-1].lower() in verbs:
        verb = w.pop()
        if verb in ("up", "down", "louder"):
            return " ".join(w + [verb])                     # "brightness down", "volume up"
        if "on" in [x.lower() for x in w]:
            i = [x.lower() for x in w].index("on")
            return " ".join([verb] + w[i + 1:] + ["on"] + w[:i])
        return " ".join([verb] + w)
    return words


__all__ = ["is_foreign", "gloss", "reorder", "EXAMPLES", "INDIC"]
