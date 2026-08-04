import pandas as pd
import re

def normalize_text(text):

    if pd.isna(text):
        return ""
    
    text = str(text)

    replacements = {
    "ي": "ی",
    "ك": "ک",
    "أ": "ا",
    "إ": "ا",
    "آ": "ا",
    "ة": "ه",
    "َ": "",
    "ُ": "",
    "ِ": "",
    "ّ": "",
    "ً": "",
    "ٌ": "",
    "ٍ": "",
    "ْ": "",
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    text = text.replace("\u200c", " ")

    text = re.sub(r"\s+", " ", text)

    return text.strip()