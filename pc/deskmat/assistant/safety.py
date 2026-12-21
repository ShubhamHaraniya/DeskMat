"""What must be asked about before DeskMat clicks or types it, in any of the languages it's used in.

An English word list alone ("Send", "Delete", "Pay") misses the same buttons on a Hindi or Gujarati screen
("भेजें", "हटाएं", "મોકલો"), so the words are here in those languages too. And what doesn't depend on words is
checked first: a password field is never typed into by the assistant, whatever it's called.
"""
from __future__ import annotations

import re

# English: whole words
_EN = re.compile(r"\b(?:send|delete|remove|buy|purchase|pay|payment|checkout|check out|place order|order now|post|publish|"
                 r"submit|transfer|unsubscribe|uninstall|format|erase|sign out|log ?out|empty trash|empty bin|confirm|"
                 r"book now|reply all|forward|share|block|report|discard|reset|wipe)\b", re.I)
# Hindi, Gujarati and Hinglish: Indian scripts have vowel signs that \b doesn't treat as letters, so these are
# found anywhere in the label
_INDIC = ("भेजें", "भेजो", "भेज दें", "भेजिए", "हटाएं", "हटाएँ", "हटाओ", "मिटाएं", "मिटाओ", "डिलीट", "खरीदें", "खरीदो",
          "भुगतान", "पे करें", "सबमिट", "पोस्ट करें", "शेयर", "फॉरवर्ड", "पुष्टि", "साइन आउट", "लॉग आउट", "ब्लॉक",
          "મોકલો", "મોકલ", "કાઢી નાખો", "ડિલીટ", "ખરીદો", "ચુકવણી", "સબમિટ", "પોસ્ટ કરો", "શેર", "ફોરવર્ડ", "પુષ્ટિ",
          "સાઇન આઉટ", "લોગ આઉટ", "બ્લોક")
_LATIN_HI = re.compile(r"\b(?:bhejo|bhej do|bhejiye|hatao|mita do|delete karo|kharido|payment karo|share karo)\b", re.I)
PASSWORD = re.compile(r"password|passcode|\bpin\b|otp|पासवर्ड|પાસવર્ડ|ओटीपी|ઓટીપી|cvv", re.I)


def is_sensitive(label: str) -> bool:
    """A label of something that sends, buys, deletes or posts (it's asked about first)."""
    t = label or ""
    return bool(_EN.search(t) or _LATIN_HI.search(t) or any(w in t for w in _INDIC))


def is_password(elem: dict | None) -> bool:
    """A password, PIN or one-time-code field: Windows says so, or its name does."""
    if not elem:
        return False
    return bool(elem.get("password")) or (elem.get("role") == "text field" and bool(PASSWORD.search(elem.get("name") or "")))


__all__ = ["is_sensitive", "is_password", "PASSWORD"]
