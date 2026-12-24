"""One identity for a hotline, however its number was typed."""

import re

from .words import Refused

# country: (name, calling code, prefix dialled before national numbers and dropped abroad)
COUNTRIES = {
    "AR": ("Argentina", "54", "0"), "AU": ("Australia", "61", "0"), "AT": ("Austria", "43", "0"),
    "BE": ("Belgium", "32", "0"), "BR": ("Brazil", "55", "0"), "BG": ("Bulgaria", "359", "0"),
    "CA": ("Canada", "1", "1"), "HR": ("Croatia", "385", "0"), "CZ": ("Czechia", "420", ""),
    "DK": ("Denmark", "45", ""), "EE": ("Estonia", "372", ""), "FI": ("Finland", "358", "0"),
    "FR": ("France", "33", "0"), "DE": ("Germany", "49", "0"), "GR": ("Greece", "30", ""),
    "HK": ("Hong Kong", "852", ""), "HU": ("Hungary", "36", "06"), "IN": ("India", "91", "0"),
    "IE": ("Ireland", "353", "0"), "IL": ("Israel", "972", "0"), "IT": ("Italy", "39", ""),
    "JP": ("Japan", "81", "0"), "LV": ("Latvia", "371", ""), "LU": ("Luxembourg", "352", ""),
    "MX": ("Mexico", "52", ""), "NL": ("Netherlands", "31", "0"), "NZ": ("New Zealand", "64", "0"),
    "NO": ("Norway", "47", ""), "PL": ("Poland", "48", ""), "PT": ("Portugal", "351", ""),
    "RO": ("Romania", "40", "0"), "RS": ("Serbia", "381", "0"), "SG": ("Singapore", "65", ""),
    "SK": ("Slovakia", "421", "0"), "SI": ("Slovenia", "386", "0"), "ZA": ("South Africa", "27", "0"),
    "KR": ("South Korea", "82", "0"), "ES": ("Spain", "34", ""), "SE": ("Sweden", "46", "0"),
    "CH": ("Switzerland", "41", "0"), "TR": ("Türkiye", "90", "0"), "UA": ("Ukraine", "380", "0"),
    "GB": ("United Kingdom", "44", "0"), "US": ("United States", "1", "1"),
}

EMERGENCY = {"112", "911", "999", "988"}
EMERGENCY_IN = {
    "DE": {"110"}, "AT": {"122", "133", "144"}, "CH": {"117", "118", "144"}, "AU": {"000"},
    "FR": {"15", "17", "18", "114"}, "IT": {"113", "115", "118"}, "NZ": {"111"},
    "JP": {"110", "119"}, "KR": {"119"}, "BE": {"100", "101"},
    "BR": {"190", "192", "193"}, "IN": {"100", "101", "102", "108"}, "ES": {"061", "091"},
}


def identify(country, typed):
    """'+498001234567' for a full number, 'DE 115' for a short one that works in one country only."""
    if country not in COUNTRIES:
        raise Refused("Choose the country you are calling.")
    typed = typed.replace("(0)", "") if "+" in typed else typed
    if re.search(r"[^\d\s+()/.\-]", typed):
        raise Refused("Type the number in digits, as you dialled it.")
    digits = re.sub(r"\D", "", typed)
    if digits in EMERGENCY or digits in EMERGENCY_IN.get(country, ()):
        raise Refused("That is an emergency number. Stay on the phone and do nothing else.")
    _, code, prefix = COUNTRIES[country]
    if typed.strip().startswith("+"):
        full = digits
    elif digits.startswith("00"):
        full = digits[2:]
    elif 3 <= len(digits) <= 6:
        return f"{country} {digits}"
    else:
        # In North America the 1 is a prefix only in front of ten digits.
        if prefix and digits.startswith(prefix) and not (code == "1" and len(digits) != 11):
            digits = digits[len(prefix):]
        full = code + digits
    if not 8 <= len(full) <= 15:
        raise Refused("That number is too short or too long. Type it as you dialled it.")
    return "+" + full
