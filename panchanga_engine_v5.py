#!/usr/bin/env python3
"""
Personal Daily Panchanga & Muhurta Engine (V6 — Unified PVR Score + 8-Chart Sniper)
===================================================================================
Pushya Paksha Sidereal Engine matching Jagannatha Hora (P.V.R. Narasimha Rao):
  • Single Unified PVR Foundation Score (0–20) = Panchanga 5-Tattvas (0–8) + D1 & Equal Hora (0–12)
  • Exact Sub-Hora Divisional Sniper Windows + Sandhi Buffers across 7 physical/comfort Vargas:
    D10 (5–8 · Business), D2 (Uma Shambhu · Finance), D3 (Somanatha · Action),
    D4 (Parashara · Home), D7 (Somanatha · Creative/Kids), D9 (Parashara · Relations),
    D16 (Somanatha · Vehicles/Comforts)
  • Deep Varga Audit: Dignity, Karya House/Lord, Kartari, Argala, Vargottama/D1 Bridge,
    PVR Panchanga-Lords-in-Varga, and Deep Natal Varga Cross-Mapping
  • Planetary Conditions (`FLG_SPEED`): Combustion, Retrograde, Gandanta, Planetary War, Tithi Sandhi
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
from typing import Dict, List, Optional, Tuple

try:
    import swisseph as swe  # type: ignore
    HAS_SWISSEPH = True
except ImportError:
    swe = None
    HAS_SWISSEPH = False


RASHIS = ['Ar', 'Ta', 'Ge', 'Cn', 'Le', 'Vi', 'Li', 'Sc', 'Sg', 'Cp', 'Aq', 'Pi']
RASHI_NUM_FROM_SHORT = {r: i + 1 for i, r in enumerate(RASHIS)}
RASHI_NUM_FROM_LONG = {
    'Aries': 1, 'Taurus': 2, 'Gemini': 3, 'Cancer': 4, 'Leo': 5, 'Virgo': 6,
    'Libra': 7, 'Scorpio': 8, 'Sagittarius': 9, 'Capricorn': 10, 'Aquarius': 11, 'Pisces': 12
}
RASHI_NAME = {
    1: 'Mesha (Ar)', 2: 'Vrishabha (Ta)', 3: 'Mithuna (Ge)', 4: 'Karka (Cn)',
    5: 'Simha (Le)', 6: 'Kanya (Vi)', 7: 'Tula (Li)', 8: 'Vrishchika (Sc)',
    9: 'Dhanu (Sg)', 10: 'Makara (Cp)', 11: 'Kumbha (Aq)', 12: 'Meena (Pi)'
}
RASHI_SHORT = {i + 1: r for i, r in enumerate(RASHIS)}
RASHI_COLS = [
    '1_Mesham', '2_Vrushabham', '3_Mithunam', '4_Karkatakam', '5_Simham', '6_Kanya',
    '7_Tula', '8_Vruschikam', '9_Dhanur', '10_Makaram', '11_Kumbham', '12_Meenam'
]
FIXED_SIGNS = {2, 5, 8, 11}
PLANETS_9 = ('Sun', 'Moon', 'Mars', 'Mercury', 'Jupiter', 'Venus', 'Saturn', 'Rahu', 'Ketu')
PLANET_ABBR = {
    'Sun': 'Su', 'Moon': 'Mo', 'Mars': 'Ma', 'Mercury': 'Me', 'Jupiter': 'Ju',
    'Venus': 'Ve', 'Saturn': 'Sa', 'Rahu': 'Ra', 'Ketu': 'Ke'
}
NAT_MALEFICS = {'Sun', 'Mars', 'Saturn', 'Rahu', 'Ketu'}
EXALT_SIGN = {'Sun': 1, 'Moon': 2, 'Mars': 10, 'Mercury': 6, 'Jupiter': 4, 'Venus': 12, 'Saturn': 7}
DEBIL_SIGN = {'Sun': 7, 'Moon': 8, 'Mars': 4, 'Mercury': 12, 'Jupiter': 10, 'Venus': 6, 'Saturn': 1}
OWN_SIGNS = {
    'Sun': {5}, 'Moon': {4}, 'Mars': {1, 8}, 'Mercury': {3, 6},
    'Jupiter': {9, 12}, 'Venus': {2, 7}, 'Saturn': {10, 11}, 'Rahu': {11}, 'Ketu': {8}
}
COMBUST_ORBS = {
    'Moon': (12.0, 12.0), 'Mars': (17.0, 17.0), 'Mercury': (14.0, 12.0),
    'Jupiter': (11.0, 11.0), 'Venus': (10.0, 8.0), 'Saturn': (15.0, 15.0),
}

TITHI_NAMES = [
    ('Sukla', 'Pratipat'), ('Sukla', 'Dwitiya'), ('Sukla', 'Tritiya'), ('Sukla', 'Chaturthi'), ('Sukla', 'Panchami'),
    ('Sukla', 'Shashthi'), ('Sukla', 'Sapthami'), ('Sukla', 'Ashtami'), ('Sukla', 'Navami'), ('Sukla', 'Dasami'),
    ('Sukla', 'Ekadasi'), ('Sukla', 'Dwadasi'), ('Sukla', 'Trayodasi'), ('Sukla', 'Chaturdasi'), ('Sukla', 'Pournimasya'),
    ('Krishna', 'Pratipat'), ('Krishna', 'Dwitiya'), ('Krishna', 'Tritiya'), ('Krishna', 'Chaturthi'), ('Krishna', 'Panchami'),
    ('Krishna', 'Shashthi'), ('Krishna', 'Sapthami'), ('Krishna', 'Ashtami'), ('Krishna', 'Navami'), ('Krishna', 'Dasami'),
    ('Krishna', 'Ekadasi'), ('Krishna', 'Dwadasi'), ('Krishna', 'Trayodasi'), ('Krishna', 'Chaturdasi'), ('Krishna', 'Amavasya'),
]
TITHI_IDX = {pair: i + 1 for i, pair in enumerate(TITHI_NAMES)}
TITHI_SHORT = {i + 1: f"{'S' if p == 'Sukla' else 'K'}{i % 15 + 1} {n[:4]}" for i, (p, n) in enumerate(TITHI_NAMES)}
TITHI_SHORT[15] = 'S15 Purnima'
TITHI_SHORT[30] = 'K15 Amavasya'
RIKTA_TITHIS = {4, 9, 14, 19, 24, 29}
TITHI_LORD_SEQ = [
    'Sun', 'Moon', 'Mars', 'Mercury', 'Jupiter', 'Venus', 'Saturn', 'Rahu',
    'Sun', 'Moon', 'Mars', 'Mercury', 'Jupiter', 'Venus', 'Saturn'
]

def get_tithi_lord(tnum: int) -> str:
    return 'Rahu' if tnum == 30 else TITHI_LORD_SEQ[(tnum - 1) % 15]

NAK_LIST = [
    'Aswi', 'Bhar', 'Krit', 'Rohi', 'Mrig', 'Ardr', 'Puna', 'Push', 'Asre',
    'Magh', 'PPha', 'UPha', 'Hast', 'Chit', 'Swat', 'Visa', 'Anu', 'Jye',
    'Mool', 'PSha', 'USha', 'Srav', 'Dhan', 'Sata', 'PBha', 'UBha', 'Reva'
]
NAK_IDX = {n: i + 1 for i, n in enumerate(NAK_LIST)}
NAK_FULL = {
    'Aswi': 'Ashwini', 'Bhar': 'Bharani', 'Krit': 'Krittika', 'Rohi': 'Rohini', 'Mrig': 'Mrigashira', 'Ardr': 'Ardra',
    'Puna': 'Punarvasu', 'Push': 'Pushya', 'Asre': 'Ashlesha', 'Magh': 'Magha', 'PPha': 'P.Phalguni', 'UPha': 'U.Phalguni',
    'Hast': 'Hasta', 'Chit': 'Chitra', 'Swat': 'Swati', 'Visa': 'Vishakha', 'Anu': 'Anuradha', 'Jye': 'Jyeshtha',
    'Mool': 'Moola', 'PSha': 'P.Ashadha', 'USha': 'U.Ashadha', 'Srav': 'Shravana', 'Dhan': 'Dhanishta', 'Sata': 'Shatabhisha',
    'PBha': 'P.Bhadra', 'UBha': 'U.Bhadra', 'Reva': 'Revati'
}
NAK_LORD_SEQ = ['Ketu', 'Venus', 'Sun', 'Moon', 'Mars', 'Rahu', 'Jupiter', 'Saturn', 'Mercury']

def get_nak_lord(nnum: int) -> str:
    return NAK_LORD_SEQ[(nnum - 1) % 9]

YOGA_NAMES = [
    'Vishkambha', 'Priti', 'Ayushman', 'Soubhagya', 'Sobhana', 'Atiganda', 'Sukarman', 'Dhriti', 'Soola',
    'Ganda', 'Vriddhi', 'Dhruva', 'Vyaghata', 'Harshana', 'Vajra', 'Siddhi', 'Vyatipata', 'Variyan',
    'Parigha', 'Siva', 'Siddha', 'Sadhya', 'Subha', 'Sukla', 'Brahma', 'Indra', 'Vaidhriti'
]
YOGA_BAD = {'Vishkambha', 'Atiganda', 'Soola', 'Ganda', 'Vyaghata', 'Vajra', 'Parigha'}
YOGA_VETO = {'Vyatipata', 'Vaidhriti'}
TARA_NAMES = {1: 'Janma', 2: 'Sampat', 3: 'Vipat', 4: 'Kshema', 5: 'Pratyak', 6: 'Sadhana', 7: 'Naidhana', 8: 'Mitra', 9: 'Parama Mitra'}

WEEKDAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
VARA_NUM = {'Sunday': 1, 'Monday': 2, 'Tuesday': 3, 'Wednesday': 4, 'Thursday': 5, 'Friday': 6, 'Saturday': 7}
VARA_LORD = {'Sunday': 'Sun', 'Monday': 'Moon', 'Tuesday': 'Mars', 'Wednesday': 'Mercury', 'Thursday': 'Jupiter', 'Friday': 'Venus', 'Saturday': 'Saturn'}
RAHU_SLICE = {'Sunday': 8, 'Monday': 2, 'Tuesday': 7, 'Wednesday': 5, 'Thursday': 6, 'Friday': 4, 'Saturday': 3}
YAMA_SLICE = {'Sunday': 5, 'Monday': 4, 'Tuesday': 3, 'Wednesday': 2, 'Thursday': 1, 'Friday': 7, 'Saturday': 6}
GULIKA_SLICE = {'Sunday': 7, 'Monday': 6, 'Tuesday': 5, 'Wednesday': 4, 'Thursday': 3, 'Friday': 2, 'Saturday': 1}
DURMUHURTA_SLICES = {'Sunday': [14], 'Monday': [8, 12], 'Tuesday': [4, 11], 'Wednesday': [8], 'Thursday': [12, 13], 'Friday': [4, 9], 'Saturday': [1, 2]}
VARJYA_START_GHATIS = {
    1: 50, 2: 4, 3: 30, 4: 40, 5: 14, 6: 21, 7: 30, 8: 20, 9: 32,
    10: 30, 11: 20, 12: 1, 13: 21, 14: 20, 15: 14, 16: 14, 17: 10, 18: 14,
    19: 20, 20: 20, 21: 20, 22: 10, 23: 10, 24: 18, 25: 16, 26: 30, 27: 30
}

CHALDEAN = ['Sun', 'Venus', 'Mercury', 'Moon', 'Saturn', 'Jupiter', 'Mars']
SIGN_LORD = {1: 'Mars', 2: 'Venus', 3: 'Mercury', 4: 'Moon', 5: 'Sun', 6: 'Mercury', 7: 'Venus', 8: 'Mars', 9: 'Jupiter', 10: 'Saturn', 11: 'Saturn', 12: 'Jupiter'}
MKS_HOUSE = {'Sun': 12, 'Moon': 8, 'Mars': 7, 'Mercury': 7, 'Jupiter': 3, 'Venus': 6, 'Saturn': 1, 'Rahu': 9}
MOV_KARANAS = ['Bava', 'Balava', 'Kaulava', 'Taitula', 'Garija', 'Vanija', 'Vishti']
KARANA_LORD = {
    'Bava': 'Sun', 'Balava': 'Moon', 'Kaulava': 'Mars', 'Taitula': 'Mercury',
    'Garija': 'Jupiter', 'Vanija': 'Venus', 'Vishti': 'Saturn',
    'Kimstughna': 'Mercury', 'Sakuni': 'Mars', 'Chatushpada': 'Sun', 'Naga': 'Rahu'
}
FIXED_OR_VISHTI = {'Vishti', 'Sakuni', 'Chatushpada', 'Naga', 'Kimstughna'}

ACTION_VARGAS = ('D10', 'D2', 'D3', 'D4', 'D7', 'D9', 'D16')

VARGA_DOMAIN_META = {
    'D10': {
        'varga': 'D10', 'icon': '💼', 'short': 'Business', 'label': 'Business & Career (D10)',
        'formula_label': '5–8 Dasamsa', 'karya_houses': [10, 7], 'karakas': ['Sun', 'Mercury', 'Saturn'],
        'panchanga_keys': ['hora', 'vara', 'karana'], 'sandhi_buf': 1.5, 'min_clean': 4.5,
        'desc': 'Deals, client pitches, contracts, launches, authority & workplace decisions.',
        'natal_power_signs': {4, 5, 7, 8, 10}, 'natal_caution_signs': {9},
    },
    'D2': {
        'varga': 'D2', 'icon': '💰', 'short': 'Finance', 'label': 'Finance & Wealth (D2)',
        'formula_label': 'Uma Shambhu Hora', 'karya_houses': [2, 11], 'karakas': ['Jupiter', 'Venus', 'Sun'],
        'panchanga_keys': ['hora', 'tithi'], 'sandhi_buf': 1.5, 'min_clean': 5.0,
        'desc': 'Banking, investments, invoicing, pricing, cashflow & financial commitments.',
        'natal_power_signs': {11, 9, 4}, 'natal_caution_signs': {12, 1},
    },
    'D3': {
        'varga': 'D3', 'icon': '⚡', 'short': 'Action', 'label': 'Action & Outreach (D3)',
        'formula_label': 'Somanatha Drekkana', 'karya_houses': [3, 11], 'karakas': ['Mars', 'Mercury', 'Sun'],
        'panchanga_keys': ['hora', 'vara', 'nak'], 'sandhi_buf': 1.5, 'min_clean': 5.0,
        'desc': 'Bold starts, publishing, writing, outreach, short trips & rapid execution.',
        'natal_power_signs': {4, 2, 5, 6, 1}, 'natal_caution_signs': {11},
    },
    'D4': {
        'varga': 'D4', 'icon': '🏠', 'short': 'Home', 'label': 'Home & Property (D4)',
        'formula_label': 'Parashara Chaturthamsa', 'karya_houses': [4], 'karakas': ['Mars', 'Venus', 'Moon'],
        'panchanga_keys': ['hora', 'karana'], 'sandhi_buf': 1.5, 'min_clean': 5.0,
        'desc': 'Real estate, home setup, leases, renovations, land & domestic stability.',
        'natal_power_signs': {12, 6, 8, 10}, 'natal_caution_signs': {5, 11},
    },
    'D7': {
        'varga': 'D7', 'icon': '🌱', 'short': 'Creative', 'label': 'Creative & Children (D7)',
        'formula_label': 'Somanatha Saptamsa', 'karya_houses': [5, 9], 'karakas': ['Jupiter', 'Venus', 'Moon'],
        'panchanga_keys': ['hora', 'tithi'], 'sandhi_buf': 1.5, 'min_clean': 4.5,
        'desc': 'New creations, original IP/products, creative ideation & children/family joy.',
        'natal_power_signs': {8, 11, 9}, 'natal_caution_signs': {7, 6, 12},
    },
    'D9': {
        'varga': 'D9', 'icon': '❤️', 'short': 'Relations', 'label': 'Personal Relations (D9)',
        'formula_label': 'Parashara Navamsa', 'karya_houses': [1, 7, 9], 'karakas': ['Venus', 'Jupiter', 'Moon'],
        'panchanga_keys': ['hora', 'tithi'], 'sandhi_buf': 1.5, 'min_clean': 4.5,
        'desc': 'Personal relationships, spouse, trusted alliances, vows & dharmic fruit.',
        'natal_power_signs': {4, 2, 10, 8, 5}, 'natal_caution_signs': {3},
    },
    'D16': {
        'varga': 'D16', 'icon': '🚗', 'short': 'Vehicles', 'label': 'Vehicles & Comforts (D16)',
        'formula_label': 'Somanatha Shodasamsa', 'karya_houses': [4, 11], 'karakas': ['Venus', 'Mars', 'Moon'],
        'panchanga_keys': ['hora', 'karana'], 'sandhi_buf': 1.0, 'min_clean': 3.5,
        'desc': 'Buying vehicles, laptops/tech gear, luxury comforts & pleasure travel.',
        'natal_power_signs': {2, 10, 3}, 'natal_caution_signs': {7, 1},
    },
}

INTENT_META = {
    'general': {'label': 'Unified PVR Ranking', 'short': 'All Areas', 'varga': 'ALL', 'desc': 'Single PVR score (0–20) with automatic divisional spotlights.'},
    'website_tech': {'label': 'Business / Tech (D10)', 'short': 'Business', 'varga': 'D10', 'desc': 'Filter unified PVR ranking for strong D10 windows.'},
    'career_deal': {'label': 'Business & Deals (D10)', 'short': 'Business', 'varga': 'D10', 'desc': 'Filter unified PVR ranking for strong D10 windows.'},
    'finance_wealth': {'label': 'Finance & Wealth (D2)', 'short': 'Finance', 'varga': 'D2', 'desc': 'Filter unified PVR ranking for strong D2 windows.'},
    'property_home': {'label': 'Home & Property (D4)', 'short': 'Home', 'varga': 'D4', 'desc': 'Filter unified PVR ranking for strong D4 windows.'},
    'sadhana_study': {'label': 'Relations & Dharma (D9)', 'short': 'Relations', 'varga': 'D9', 'desc': 'Filter unified PVR ranking for strong D9 windows.'},
}

SENSITIVE_LABELS = {
    'Bhrigu Bindu': ('Bhrigu Bindu', 'Destiny/Breakthrough', 'D9'),
    'Sree Lagna': ('Sree Lagna', 'Lakshmi/Prosperity', 'D2'),
    'Varnada Lagna': ('Varnada Lagna', 'Career/Standing', 'D10'),
    'Indu Lagna': ('Indu Lagna', 'Wealth/Cashflow', 'D2'),
    'Lagna': ('Natal Lagna', 'Self/Vitality', 'D1'),
    'Sun - AK': ('Natal AK Sun', 'Soul/Authority', 'D10'),
    'Mercury - AmK/DK': ('Natal AmK Merc', 'Career/Tech', 'D10'),
}


def calc_varga_rashi(lon: float, varga: str, methods: Optional[dict] = None) -> int:
    methods = methods or {}
    lon = lon % 360.0
    s = int(lon // 30.0)
    deg = lon % 30.0
    if varga == 'D1':
        return s + 1
    if varga == 'D2':
        mode = methods.get('D2', 'UMA_SHAMBHU').upper()
        part = int(deg // 15.0)
        if mode == 'UMA_SHAMBHU':
            return ((2 * s + part) % 12 if (s % 2 == 0) else (2 * s + 1 - part) % 12) + 1
        if mode == 'PARIVRITTI':
            return ((2 * s + part) % 12) + 1
        return (5 if part == 0 else 4) if (s % 2 == 0) else (4 if part == 0 else 5)
    if varga == 'D3':
        mode = methods.get('D3', 'SOMANATHA').upper()
        part = int(deg // 10.0)
        if mode == 'SOMANATHA':
            return ((3 * s + part) % 12 if (s % 2 == 0) else (3 * s + 2 - part) % 12) + 1
        if mode == 'PARIVRITTI':
            return ((3 * s + part) % 12) + 1
        return ((s + part * 4) % 12) + 1
    if varga == 'D4':
        return ((s + int(deg // 7.5) * 3) % 12) + 1
    if varga == 'D7':
        mode = methods.get('D7', 'SOMANATHA').upper()
        part = int(deg // (30.0 / 7.0))
        if mode == 'SOMANATHA':
            return ((s + part) % 12 if (s % 2 == 0) else (s + 6 - part) % 12) + 1
        start = s if (s % 2 == 0) else (s + 6) % 12
        return ((start + part) % 12) + 1
    if varga == 'D9':
        return (int(lon // (30.0 / 9.0)) % 12) + 1
    if varga == 'D10':
        mode = methods.get('D10', '5-8').upper()
        part = int(deg // 3.0)
        if mode == '5-8':
            return ((s + part) % 12 if (s % 2 == 0) else (s + 4 - part) % 12) + 1
        start = s if (s % 2 == 0) else (s + 8) % 12
        return ((start + part) % 12) + 1
    if varga == 'D16':
        mode = methods.get('D16', 'SOMANATHA').upper()
        part = int(deg // (30.0 / 16.0))
        if mode == 'SOMANATHA':
            return ((((s % 3) * 4 + part) % 12) if (s % 2 == 0) else (((s % 3) * 4 + 3 - part) % 12)) + 1
        return (((s % 3) * 4 + part) % 12) + 1
    raise ValueError(f"Unsupported varga: {varga}")


def angular_diff(a: float, b: float) -> float:
    d = abs((a - b) % 360.0)
    return min(d, 360.0 - d)


def is_gandanta(lon: float) -> bool:
    lon = lon % 360.0
    return any(angular_diff(lon, j) <= (3.0 + 20.0 / 60.0) for j in (0.0, 120.0, 240.0))


def house_sign(lr: int, h: int) -> int:
    return ((lr - 1 + h - 1) % 12) + 1


def sign_house(r: int, lr: int) -> int:
    return ((r - lr) % 12) + 1


def parse_hm(s: str) -> Optional[int]:
    if not s or not s.strip(): return None
    h, m = map(int, s.strip().split(':'))
    return h * 60 + m


def fmt_hm_local(abs_m: float, day_idx: int) -> str:
    rel = int(round(abs_m - day_idx * 1440))
    day_off = rel // 1440
    m = rel % 1440
    return f"{m // 60:02d}:{m % 60:02d}" + (" (+1)" if day_off > 0 else "")


def get_karana_name(tnum: int, half: int) -> str:
    idx = (tnum - 1) * 2 + half
    if idx == 0: return 'Kimstughna'
    if idx == 57: return 'Sakuni'
    if idx == 58: return 'Chatushpada'
    if idx == 59: return 'Naga'
    return MOV_KARANAS[(idx - 1) % 7]


def subtract_intervals(base: List[Tuple[float, float]], bad: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    res = list(base)
    for bs, be in bad:
        nxt = []
        for s, e in res:
            if be <= s or bs >= e: nxt.append((s, e))
            else:
                if bs > s: nxt.append((s, bs))
                if be < e: nxt.append((be, e))
        res = nxt
    return res


def lookup_seg(segs: List[Tuple], t: float):
    for v, s, e in segs:
        if s <= t < e: return v
    return segs[-1][0]


def lookup_seg_full(segs: List[Tuple], t: float):
    for item in segs:
        if item[1] <= t < item[2]: return item
    return segs[-1]


def load_profile(path: str) -> dict:
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def get_active_dasas(profile: dict, date_iso: str) -> dict:
    out = {}
    for system, entries in profile.get('dasas', {}).items():
        active = None
        for e in entries:
            if e['start'] <= date_iso: active = e
            else: break
        if active: out[system] = active
    return out


def compute_planetary_conditions(lons: Dict[str, float], speeds: Optional[Dict[str, float]] = None,
                                 lats: Optional[Dict[str, float]] = None) -> dict:
    speeds, lats = speeds or {}, lats or {}
    retro = {p for p in ('Mars', 'Mercury', 'Jupiter', 'Venus', 'Saturn') if speeds.get(p, 1.0) < 0.0}
    combust: Dict[str, float] = {}
    if 'Sun' in lons:
        sun_lon = lons['Sun']
        for p, (od, or_) in COMBUST_ORBS.items():
            if p in lons:
                diff = angular_diff(lons[p], sun_lon)
                if diff <= (or_ if p in retro else od):
                    combust[p] = round(diff, 2)
    war_losers, wars = set(), []
    wb = [p for p in ('Mars', 'Mercury', 'Jupiter', 'Venus', 'Saturn') if p in lons]
    for a in range(len(wb)):
        for b in range(a + 1, len(wb)):
            pa, pb = wb[a], wb[b]
            diff = angular_diff(lons[pa], lons[pb])
            if diff <= 1.0:
                w, l = (pa, pb) if lats.get(pa, 0.0) >= lats.get(pb, 0.0) else (pb, pa)
                war_losers.add(l)
                wars.append(f"{w} beats {l} ({diff:.2f}°)")
    return {
        'retro': sorted(retro), 'combust': combust,
        'war_losers': sorted(war_losers), 'wars': wars,
        'lagna_gandanta': is_gandanta(lons['Lagna']) if 'Lagna' in lons else False,
        'moon_gandanta': is_gandanta(lons['Moon']) if 'Moon' in lons else False,
    }


def _interp_lon(a: float, b: float, frac: float) -> float:
    d = (b - a) % 360.0
    if d > 180.0: d -= 360.0
    return (a + d * frac) % 360.0


class SwissEphBackend:
    """Fast Swiss Ephemeris backend: caches True Pushya ayanamsa once/day (avoids 60,000+ sefstars.txt disk scans)."""
    def __init__(self, lat: float, lon: float, tz_offset_hours: float, ayanamsa: str = 'TRUE_PUSHYA',
                 ephe_path: Optional[str] = None):
        if not HAS_SWISSEPH:
            raise RuntimeError("pyswisseph is not installed.")
        self.lat, self.lon, self.tz_off = lat, lon, tz_offset_hours
        self.ayanamsa_name = ayanamsa.upper()
        cand_paths = [ephe_path, os.environ.get('SE_EPHE_PATH'),
                      os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ephe'), os.path.abspath('ephe')]
        resolved = next((p for p in cand_paths if p and os.path.isdir(p)), None)
        if resolved:
            swe.set_ephe_path(resolved)
        has_se1 = bool(resolved and os.path.isfile(os.path.join(resolved, 'sepl_18.se1')) and os.path.isfile(os.path.join(resolved, 'semo_18.se1')))
        has_stars = bool(resolved and os.path.isfile(os.path.join(resolved, 'sefstars.txt')))
        self.ephe_flag = swe.FLG_SWIEPH if has_se1 else swe.FLG_MOSEPH
        sidm_map = {
            'TRUE_PUSHYA': getattr(swe, 'SIDM_TRUE_PUSHYA', 29),
            'LAHIRI': swe.SIDM_LAHIRI, 'RAMAN': swe.SIDM_RAMAN, 'KP': swe.SIDM_KRISHNAMURTI
        }
        if self.ayanamsa_name not in sidm_map:
            raise ValueError(f"Unsupported ayanamsa '{ayanamsa}'")
        if self.ayanamsa_name == 'TRUE_PUSHYA' and not has_stars:
            print("WARNING: sefstars.txt not found; falling back from TRUE_PUSHYA to LAHIRI.")
            self.ayanamsa_name = 'LAHIRI'
        swe.set_sid_mode(sidm_map[self.ayanamsa_name], 0, 0)
        # Compute tropically & subtract cached daily ayanamsa (identical Pushya precision, ~100x faster!)
        self.trop_flags = self.ephe_flag | swe.FLG_SPEED
        self._ayan_cache: Dict[int, float] = {}

    def get_ayanamsa_cached(self, jd: float) -> float:
        day_key = int(jd)
        if day_key not in self._ayan_cache:
            self._ayan_cache[day_key] = float(swe.get_ayanamsa_ut(day_key + 0.5))
        return self._ayan_cache[day_key]

    def local_dt_to_jd(self, d: dt.date, minutes_from_midnight: float) -> float:
        return swe.julday(d.year, d.month, d.day, (minutes_from_midnight / 60.0) - self.tz_off)

    def jd_to_abs_min(self, jd: float, base_date: dt.date) -> float:
        return (jd - self.local_dt_to_jd(base_date, 0.0)) * 1440.0

    def abs_min_to_jd(self, abs_min: float, base_date: dt.date) -> float:
        return self.local_dt_to_jd(base_date, 0.0) + abs_min / 1440.0

    def _planet_lon(self, jd: float, body: int) -> float:
        trop = swe.calc_ut(jd, body, self.trop_flags)[0][0]
        return (trop - self.get_ayanamsa_cached(jd)) % 360.0

    def get_asc_lon(self, jd: float) -> float:
        _, ascmc = swe.houses_ex(jd, self.lat, self.lon, b'P', self.ephe_flag)
        return (ascmc[0] - self.get_ayanamsa_cached(jd)) % 360.0

    def get_ephem_state_at_jd(self, jd: float) -> dict:
        ayan = self.get_ayanamsa_cached(jd)
        lons: Dict[str, float] = {'Lagna': self.get_asc_lon(jd)}
        speeds: Dict[str, float] = {}
        lats: Dict[str, float] = {}
        for name, body in [('Sun', swe.SUN), ('Moon', swe.MOON), ('Mars', swe.MARS), ('Mercury', swe.MERCURY),
                           ('Jupiter', swe.JUPITER), ('Venus', swe.VENUS), ('Saturn', swe.SATURN), ('Rahu', swe.TRUE_NODE)]:
            vals = swe.calc_ut(jd, body, self.trop_flags)[0]
            lons[name], lats[name], speeds[name] = (vals[0] - ayan) % 360.0, vals[1], vals[3]
        lons['Ketu'] = (lons['Rahu'] + 180.0) % 360.0
        speeds['Ketu'], lats['Ketu'] = speeds['Rahu'], -lats['Rahu']
        return {'lons': lons, 'speeds': speeds, 'lats': lats, 'cond': compute_planetary_conditions(lons, speeds, lats)}

    def get_sunrise_sunset(self, d: dt.date, base_date: dt.date) -> Tuple[float, float]:
        jd_start = self.local_dt_to_jd(d, 0.0)
        geopos = (self.lon, self.lat, 0.0)
        _, tr = swe.rise_trans(jd_start, swe.SUN, swe.CALC_RISE | swe.BIT_DISC_CENTER | swe.BIT_NO_REFRACTION, geopos, 0.0, 0.0, self.ephe_flag)
        _, ts = swe.rise_trans(tr[0], swe.SUN, swe.CALC_SET | swe.BIT_DISC_CENTER | swe.BIT_NO_REFRACTION, geopos, 0.0, 0.0, self.ephe_flag)
        return self.jd_to_abs_min(tr[0], base_date), self.jd_to_abs_min(ts[0], base_date)

    def _tithi_val(self, jd: float) -> int:
        m = swe.calc_ut(jd, swe.MOON, self.trop_flags)[0][0]
        s = swe.calc_ut(jd, swe.SUN, self.trop_flags)[0][0]
        return int(((m - s) % 360.0) // 12.0) + 1

    def _karana_val(self, jd: float) -> str:
        m = swe.calc_ut(jd, swe.MOON, self.trop_flags)[0][0]
        s = swe.calc_ut(jd, swe.SUN, self.trop_flags)[0][0]
        kidx = int(((m - s) % 360.0) // 6.0)
        return get_karana_name((kidx // 2) + 1, kidx % 2)

    def _nak_val(self, jd: float) -> int:
        return int(self._planet_lon(jd, swe.MOON) // (360.0 / 27.0)) + 1

    def _yoga_val(self, jd: float) -> str:
        return YOGA_NAMES[int(((self._planet_lon(jd, swe.MOON) + self._planet_lon(jd, swe.SUN)) % 360.0) // (360.0 / 27.0))]

    def _moon_rashi_val(self, jd: float) -> int:
        return int(self._planet_lon(jd, swe.MOON) // 30.0) + 1

    def _find_segments(self, fn, start_abs: float, end_abs: float, base_date: dt.date, step_min: float = 15.0) -> List[Tuple]:
        segs, t, seg_start = [], start_abs, start_abs
        cur_val = fn(self.abs_min_to_jd(t, base_date))
        while t < end_abs:
            nxt = min(t + step_min, end_abs)
            nxt_val = fn(self.abs_min_to_jd(nxt, base_date))
            if nxt_val != cur_val:
                lo, hi = t, nxt
                for _ in range(12):
                    mid = (lo + hi) / 2.0
                    if fn(self.abs_min_to_jd(mid, base_date)) == cur_val: lo = mid
                    else: hi = mid
                segs.append((cur_val, seg_start, hi))
                cur_val, seg_start = nxt_val, hi
            t = nxt
        segs.append((cur_val, seg_start, end_abs))
        return segs

    def _build_asc_interp(self, sr: float, next_sr: float, base_date: dt.date, step_min: float = 10.0):
        times, lons = [], []
        t = sr
        while t < next_sr:
            times.append(t); lons.append(self.get_asc_lon(self.abs_min_to_jd(t, base_date)))
            t += step_min
        times.append(next_sr); lons.append(self.get_asc_lon(self.abs_min_to_jd(next_sr, base_date)))

        def asc_at(abs_m: float) -> float:
            if abs_m <= times[0]: return lons[0]
            if abs_m >= times[-1]: return lons[-1]
            idx = int((abs_m - times[0]) // step_min)
            if idx >= len(times) - 1: return lons[-1]
            return _interp_lon(lons[idx], lons[idx + 1], (abs_m - times[idx]) / max(1e-6, times[idx + 1] - times[idx]))
        return asc_at

    @staticmethod
    def _find_lagna_segs_fast(asc_fn, sr: float, next_sr: float) -> List[Tuple[int, float, float]]:
        segs, t, seg_start = [], sr, sr
        cur_val = int(asc_fn(sr) // 30.0) + 1
        while t < next_sr:
            nxt = min(t + 10.0, next_sr)
            nxt_val = int(asc_fn(nxt) // 30.0) + 1
            if nxt_val != cur_val:
                lo, hi = t, nxt
                for _ in range(10):
                    mid = (lo + hi) / 2.0
                    if int(asc_fn(mid) // 30.0) + 1 == cur_val: lo = mid
                    else: hi = mid
                segs.append((cur_val, seg_start, hi))
                cur_val, seg_start = nxt_val, hi
            t = nxt
        segs.append((cur_val, seg_start, next_sr))
        return segs

    def build_range(self, start_date: dt.date, end_date: dt.date) -> dict:
        n_days = (end_date - start_date).days + 1
        pad_start, pad_end = -1.5 * 1440.0, (n_days + 1.5) * 1440.0
        tithi_segs = self._find_segments(self._tithi_val, pad_start, pad_end, start_date, 60.0)
        karana_segs = self._find_segments(self._karana_val, pad_start, pad_end, start_date, 30.0)
        nak_segs = self._find_segments(self._nak_val, pad_start, pad_end, start_date, 60.0)
        moon_segs = self._find_segments(self._moon_rashi_val, pad_start, pad_end, start_date, 60.0)
        all_varjyas = [(ns + (ne - ns) * (VARJYA_START_GHATIS[nn] / 60.0),
                        ns + (ne - ns) * ((VARJYA_START_GHATIS[nn] + 4.0) / 60.0)) for nn, ns, ne in nak_segs]

        days_meta = []
        p_cache: Dict[int, dict] = {}  # Shared 3-hour (180m) tropical planetary cache

        for i in range(n_days):
            d = start_date + dt.timedelta(days=i)
            sr, ss = self.get_sunrise_sunset(d, start_date)
            next_sr, _ = self.get_sunrise_sunset(d + dt.timedelta(days=1), start_date)
            day_name = WEEKDAY_NAMES[d.weekday()]
            d8, d15 = (ss - sr) / 8.0, (ss - sr) / 15.0
            rahu = (sr + (RAHU_SLICE[day_name] - 1) * d8, sr + RAHU_SLICE[day_name] * d8)
            yama = (sr + (YAMA_SLICE[day_name] - 1) * d8, sr + YAMA_SLICE[day_name] * d8)
            gulika = (sr + (GULIKA_SLICE[day_name] - 1) * d8, sr + GULIKA_SLICE[day_name] * d8)
            durs = [(sr + (k - 1) * d15, sr + k * d15) for k in DURMUHURTA_SLICES[day_name]]
            varjyas = [(vs, ve) for vs, ve in all_varjyas if ve > sr and vs < next_sr]
            asc_fn = self._build_asc_interp(sr, next_sr, start_date, step_min=10.0)
            lagna_segs = self._find_lagna_segs_fast(asc_fn, sr, next_sr)
            yoga_sr = self._yoga_val(self.abs_min_to_jd(sr + 0.5, start_date))
            t_sr_item = lookup_seg_full(tithi_segs, sr + 0.5)
            n_sr_item = lookup_seg_full(nak_segs, sr + 0.5)

            def make_state_fn(sd=start_date, afn=asc_fn, cache=p_cache):
                def _fn(abs_m: float, mr: int) -> Tuple[Dict[str, int], Dict[str, float], dict]:
                    bucket = int(round(abs_m / 180.0))
                    if bucket not in cache:
                        cache[bucket] = self.get_ephem_state_at_jd(self.abs_min_to_jd(bucket * 180.0, sd))
                    st = cache[bucket]
                    dt_days = (abs_m - bucket * 180.0) / 1440.0
                    lons: Dict[str, float] = {'Lagna': afn(abs_m)}
                    for p in PLANETS_9:
                        lons[p] = (st['lons'][p] + st['speeds'].get(p, 0.0) * dt_days) % 360.0
                    pmap = {p: int(lons[p] // 30.0) + 1 for p in PLANETS_9}
                    cond = dict(st['cond'])
                    cond['lagna_gandanta'] = is_gandanta(lons['Lagna'])
                    cond['moon_gandanta'] = is_gandanta(lons['Moon'])
                    return pmap, lons, cond
                return _fn

            days_meta.append({
                'day_idx': i, 'date': d, 'date_iso': d.isoformat(), 'day_name': day_name,
                'sr': sr, 'ss': ss, 'next_sr': next_sr, 'rahu': rahu, 'yama': yama, 'gulika': gulika,
                'durs': durs, 'varjyas': varjyas, 'lagna_segs': lagna_segs, 'asc_fn': asc_fn, 'yoga': yoga_sr,
                'tithi_sr': t_sr_item[0], 'tithi_sr_end': t_sr_item[2], 'nak_sr': n_sr_item[0], 'nak_sr_end': n_sr_item[2],
                'state_fn': make_state_fn(),
            })

        return {
            'start_date': start_date, 'end_date': end_date,
            'tithi_segs': tithi_segs, 'karana_segs': karana_segs, 'nak_segs': nak_segs, 'moon_segs': moon_segs,
            'days': days_meta, 'has_exact_planets': True,
            'backend_label': f"Swiss Ephemeris ({self.ayanamsa_name}) · PVR V6 (8-Chart Sniper)",
        }


class JHoraTSVBackend:
    def __init__(self, tsv_path: str):
        self.tsv_path = tsv_path

    @staticmethod
    def _parse_row_date(r: dict) -> dt.date:
        g = (r.get('Gregorian Date') or '').strip()
        m1 = re.match(r'^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$', g)
        if m1: return dt.date(int(m1.group(3)), int(m1.group(2)), int(m1.group(1)))
        m2 = re.match(r'^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$', g)
        if m2: return dt.date(int(m2.group(1)), int(m2.group(2)), int(m2.group(3)))
        mm = {'January': 1, 'February': 2, 'March': 3, 'April': 4, 'May': 5, 'June': 6,
              'July': 7, 'August': 8, 'September': 9, 'October': 10, 'November': 11, 'December': 12}
        return dt.date(int(r['Year'].strip()), mm[r['Month'].strip()], int(re.match(r'^(\d{1,2})', (r.get('FullDate') or g.split()[0]).strip()).group(1)))

    def build_range(self) -> dict:
        with open(self.tsv_path, 'r', encoding='utf-8') as f:
            rows = list(csv.DictReader(f, delimiter='\t'))
        start_date, end_date = self._parse_row_date(rows[0]), self._parse_row_date(rows[-1])
        tithi_events, seen = [], set()
        for i, r in enumerate(rows):
            tnum = TITHI_IDX[(r['Paksha'], r['Tithi'])]; sr = i * 1440 + parse_hm(r['Sunrise']); te = parse_hm(r['TithiEndTime'])
            sn = i + 1 < len(rows) and rows[i + 1]['Paksha'] == r['Paksha'] and rows[i + 1]['Tithi'] == r['Tithi'] and rows[i + 1]['TithiEndTime'] == r['TithiEndTime']
            ea = (i + 1) * 1440 + te if sn else (i * 1440 + te + (1440 if i * 1440 + te < sr else 0))
            if (tnum, ea) not in seen: seen.add((tnum, ea)); tithi_events.append((tnum, ea))
        tithi_segs = [(tithi_events[0][0], tithi_events[0][1] - 24.5 * 60, tithi_events[0][1])]
        for idx in range(1, len(tithi_events)):
            tnum, ea = tithi_events[idx]; pt, ps, pe = tithi_segs[-1]
            if (tnum - pt) % 30 == 1: tithi_segs.append((tnum, pe, ea))
            else:
                dp = pe - ps; dn = (tithi_events[idx + 1][1] - ea) if idx + 1 < len(tithi_events) else dp
                mid = pe + (ea - pe) * ((2 * dp + dn) / (3 * dp + 3 * dn))
                tithi_segs.append(((pt % 30) + 1, pe, mid)); tithi_segs.append((tnum, mid, ea))
        tithi_segs.append(((tithi_segs[-1][0] % 30) + 1, tithi_segs[-1][2], tithi_segs[-1][2] + 26.2 * 60))
        karana_segs = []
        for tnum, s, e in tithi_segs:
            mid = (s + e) / 2.0
            karana_segs.extend([(get_karana_name(tnum, 0), s, mid), (get_karana_name(tnum, 1), mid, e)])
        nak_events, seen = [], set()
        for i, r in enumerate(rows):
            nnum = NAK_IDX[r['Nakshatra']]; sr = i * 1440 + parse_hm(r['Sunrise']); ne = parse_hm(r['NakshatraEndTime'])
            sn = i + 1 < len(rows) and rows[i + 1]['Nakshatra'] == r['Nakshatra'] and rows[i + 1]['NakshatraEndTime'] == r['NakshatraEndTime']
            ea = (i + 1) * 1440 + ne if sn else (i * 1440 + ne + (1440 if i * 1440 + ne < sr else 0))
            if (nnum, ea) not in seen: seen.add((nnum, ea)); nak_events.append((nnum, ea))
        nak_segs = [(nak_events[0][0], nak_events[0][1] - 25.2 * 60, nak_events[0][1])]
        for idx in range(1, len(nak_events)):
            nnum, ea = nak_events[idx]; pn, ps, pe = nak_segs[-1]
            if (nnum - pn) % 27 == 1: nak_segs.append((nnum, pe, ea))
            else:
                dp = pe - ps; dn = (nak_events[idx + 1][1] - ea) if idx + 1 < len(nak_events) else dp
                mid = pe + (ea - pe) * ((2 * dp + dn) / (3 * dp + 3 * dn))
                nak_segs.append(((pn % 27) + 1, pe, mid)); nak_segs.append((nnum, mid, ea))
        nak_segs.append(((nak_segs[-1][0] % 27) + 1, nak_segs[-1][2], nak_segs[-1][2] + 26.8 * 60))
        moon_raw = []
        for nnum, s, e in nak_segs:
            ps, pe = (nnum - 1) * 4, nnum * 4; rs, re_ = ps // 9 + 1, (pe - 1) // 9 + 1
            if rs == re_: moon_raw.append((rs, s, e))
            else:
                tc = s + (e - s) * ((rs * 9 - ps) / 4.0)
                moon_raw.extend([(rs, s, tc), (re_, tc, e)])
        moon_segs = []
        for rn, s, e in moon_raw:
            if moon_segs and moon_segs[-1][0] == rn: moon_segs[-1] = (rn, moon_segs[-1][1], e)
            else: moon_segs.append((rn, s, e))
        days_meta = []
        for i, r in enumerate(rows):
            d = self._parse_row_date(r); sr = i * 1440 + parse_hm(r['Sunrise']); ss = i * 1440 + parse_hm(r['Sunset'])
            next_sr = (i + 1) * 1440 + (parse_hm(rows[i + 1]['Sunrise']) if i + 1 < len(rows) else parse_hm(r['Sunrise']))
            day_name = r['Day'].strip(); rs, re_ = map(parse_hm, r['RahuKala'].split('-')); d8 = (ss - sr) / 8.0
            rahu = (i * 1440 + rs, i * 1440 + re_); yama = (sr + (YAMA_SLICE[day_name] - 1) * d8, sr + YAMA_SLICE[day_name] * d8)
            gulika = (sr + (GULIKA_SLICE[day_name] - 1) * d8, sr + GULIKA_SLICE[day_name] * d8)
            durs = [(i * 1440 + parse_hm(r[f'DurMuhurta{k}Start']), i * 1440 + parse_hm(r[f'DurMuhurta{k}End'])) for k in ('1', '2') if parse_hm(r[f'DurMuhurta{k}Start']) is not None]
            varjyas = []
            for k in ('1', '2'):
                if r[f'Varjya{k}Start'].strip():
                    vs, ve = parse_hm(r[f'Varjya{k}Start']), parse_hm(r[f'Varjya{k}End'])
                    if ve < vs: ve += 1440
                    off_v = 1440 if vs < parse_hm(r['Sunrise']) else 0
                    varjyas.append((i * 1440 + vs + off_v, i * 1440 + ve + off_v))
            lagna_segs, cur_t = [], sr
            for k in range(1, 13):
                ea = i * 1440 + parse_hm(r[f'L{k}'])
                while ea <= cur_t: ea += 1440
                lagna_segs.append((RASHI_NUM_FROM_LONG[r[f'R{k}']], cur_t, min(ea, next_sr))); cur_t = ea
                if cur_t >= next_sr: break
            if cur_t < next_sr: lagna_segs.append(((RASHI_NUM_FROM_LONG[r['R12']] % 12) + 1, cur_t, next_sr))
            nn_map = {'Sun': 'Sun', 'Moon': 'Moon', 'Mars': 'Mars', 'Merc': 'Mercury', 'Jup': 'Jupiter', 'Ven': 'Venus', 'Sat': 'Saturn', 'Rah': 'Rahu', 'Ket': 'Ketu'}
            base_pm = {nn_map[tok]: idx_r for idx_r, col in enumerate(RASHI_COLS, 1) for tok in [x.strip() for x in r[col].split(',') if x.strip()] if tok in nn_map}

            def make_asc_fn(lsegs=lagna_segs):
                def _afn(abs_m: float) -> float:
                    lr, ls, le = lookup_seg_full(lsegs, abs_m)
                    return ((lr - 1) * 30.0 + max(0.0, min(0.999, (abs_m - ls) / max(1.0, le - ls))) * 30.0) % 360.0
                return _afn
            asc_fn = make_asc_fn()

            def make_state_fn(bpm=base_pm, afn=asc_fn, nsegs=nak_segs):
                def _fn(abs_m: float, mr: int):
                    pm = dict(bpm); pm['Moon'] = mr; lag_lon = afn(abs_m)
                    nnum, ns, ne = lookup_seg_full(nsegs, abs_m)
                    moon_lon = (((nnum - 1) + max(0.0, min(0.999, (abs_m - ns) / max(1.0, ne - ns)))) * (360.0 / 27.0)) % 360.0
                    return pm, {'Lagna': lag_lon, 'Moon': moon_lon}, {'retro': [], 'combust': {}, 'war_losers': [], 'wars': [], 'lagna_gandanta': is_gandanta(lag_lon), 'moon_gandanta': is_gandanta(moon_lon)}
                return _fn

            t_sr_item, n_sr_item = lookup_seg_full(tithi_segs, sr + 0.5), lookup_seg_full(nak_segs, sr + 0.5)
            days_meta.append({
                'day_idx': i, 'date': d, 'date_iso': d.isoformat(), 'day_name': day_name,
                'sr': sr, 'ss': ss, 'next_sr': next_sr, 'rahu': rahu, 'yama': yama, 'gulika': gulika,
                'durs': durs, 'varjyas': varjyas, 'lagna_segs': lagna_segs, 'asc_fn': asc_fn, 'yoga': r['Yoga'].strip(),
                'tithi_sr': t_sr_item[0], 'tithi_sr_end': t_sr_item[2], 'nak_sr': n_sr_item[0], 'nak_sr_end': n_sr_item[2],
                'state_fn': make_state_fn(),
            })
        return {
            'start_date': start_date, 'end_date': end_date,
            'tithi_segs': tithi_segs, 'karana_segs': karana_segs, 'nak_segs': nak_segs, 'moon_segs': moon_segs,
            'days': days_meta, 'has_exact_planets': False,
            'backend_label': f"JHora TSV ({os.path.basename(self.tsv_path)}) · PVR V6 (Lag+Mo)",
        }


class MuhurtaScorerV5:
    def __init__(self, profile: dict):
        self.profile = profile
        self.moon_rashi = profile['anchors']['moon_rashi_num']
        self.moon_nak = profile['anchors']['moon_nakshatra_num']
        self.sav = {RASHI_NUM_FROM_SHORT[k]: v for k, v in profile['ashtakavarga']['sav'].items()}
        self.mo_bav = {RASHI_NUM_FROM_SHORT[k]: v for k, v in profile['ashtakavarga']['bav']['Moon'].items()}
        self.strong_horas = set(profile['power_planets']['strong_hora_lords'])
        self.yogakarakas = set(profile['power_planets']['yogakarakas'])
        self.hora_notes = profile['power_planets']['hora_notes']
        self.tithi_pts = {int(k): v for k, v in profile['special_tithi_points'].items()}
        self.tithi_veto = {int(k): v for k, v in profile['special_tithi_vetoes'].items()}
        self.tithi_roles = {int(k): tuple(v) for k, v in profile['special_tithi_roles'].items()}
        self.varga_methods = profile.get('varga_methods', {
            'D2': 'UMA_SHAMBHU', 'D3': 'SOMANATHA', 'D4': 'PARASHARA',
            'D7': 'SOMANATHA', 'D9': 'PARASHARA', 'D10': '5-8', 'D16': 'SOMANATHA'
        })
        self.orb_deg = float(profile.get('sensitive_point_orb_deg', 3.0))
        self.natal_varga_lagna = {v: RASHI_NUM_FROM_SHORT[profile['vargas_16'][v]['Lagna']] for v in ACTION_VARGAS}
        self.sensitive_pts = {k: profile['sensitive_points'][k]['lon'] for k in SENSITIVE_LABELS if k in profile.get('sensitive_points', {})}

    @staticmethod
    def _dig(planet: str, rashi: int) -> str:
        if EXALT_SIGN.get(planet) == rashi: return 'exalt'
        if DEBIL_SIGN.get(planet) == rashi: return 'debil'
        if rashi in OWN_SIGNS.get(planet, set()): return 'own'
        return ''

    @staticmethod
    def _house_map(v_lag: int, pmap: Dict[str, int], cond: dict) -> Dict[str, List[str]]:
        retro, combust, war = set(cond.get('retro', [])), cond.get('combust', {}), set(cond.get('war_losers', []))
        occ: Dict[str, List[str]] = {}
        for pl in PLANETS_9:
            if pl not in pmap: continue
            r = pmap[pl]
            tok = PLANET_ABBR[pl]
            d = MuhurtaScorerV5._dig(pl, r)
            if d == 'exalt': tok += '↑'
            elif d == 'own': tok += '*'
            elif d == 'debil': tok += '↓'
            if pl in retro: tok += 'ᴿ'
            if pl in combust: tok += 'ᶜ'
            if pl in war: tok += '⚔'
            occ.setdefault(str(sign_house(r, v_lag)), []).append(tok)
        return occ

    @staticmethod
    def _kartari_argala(v_lag: int, pmap: Dict[str, int], tnum: int) -> Tuple[str, bool]:
        wax = tnum <= 15
        bens = {'Jupiter', 'Venus', 'Mercury'} | ({'Moon'} if wax else set())
        mals = {'Sun', 'Mars', 'Saturn', 'Rahu', 'Ketu'} | (set() if wax else {'Moon'})
        ph = {p: sign_house(r, v_lag) for p, r in pmap.items()}
        h2b, h12b = any(ph.get(p) == 2 for p in bens), any(ph.get(p) == 12 for p in bens)
        h2m, h12m = any(ph.get(p) == 2 for p in mals), any(ph.get(p) == 12 for p in mals)
        kart = 'shubha' if (h2b and h12b and not h2m and not h12m) else ('paapa' if (h2m and h12m and not h2b and not h12b) else '')
        arg = sum(1 for ah, vh in ((2, 12), (4, 10), (11, 3))
                  if sum(1 for p in bens if ph.get(p) == ah) > sum(1 for p in ph if ph[p] == vh))
        return kart, (arg >= 2)

    def score_chandra(self, mr: int) -> Tuple[float, str, Optional[str]]:
        h = ((mr - self.moon_rashi) % 12) + 1
        if h in (1, 3, 7, 10, 11): return 2.0, f"H{h} Strong", None
        if h == 6: return 1.5, f"H{h} Good", None
        if h == 8: return 0.0, "H8 Chandrashtama", "Chandrashtama"
        if h == 12: return 0.0, "H12 Vyaya", "Vyaya Chandra"
        return 0.5, f"H{h} Neutral", None

    def score_tara(self, nnum: int) -> Tuple[float, str, Optional[str]]:
        t = ((nnum - self.moon_nak) % 9) + 1
        tname = TARA_NAMES[t]
        if t in (2, 4, 6, 8, 9): return 2.0, tname, None
        if t == 1:
            return (0.0, f"Exact Janma ({NAK_LIST[nnum - 1]})", f"Exact {NAK_LIST[nnum - 1]}") if nnum == self.moon_nak else (1.0, f"{tname} (Mild)", None)
        if t == 3: return 0.0, "Vipat", "Vipat"
        if t == 7: return 0.0, "Naidhana", "Naidhana"
        return 0.5, tname, None

    def audit_d1_pvr(self, lr: int, pmap: Dict[str, int], cond: dict, kar: str, hora_lord: str,
                     vara_lord: str, tithi_lord: str, nak_lord: str, tnum: int, dasa_lords: set) -> dict:
        ph = {p: sign_house(r, lr) for p, r in pmap.items()}
        combust, war = cond.get('combust', {}), set(cond.get('war_losers', []))
        ll, l10, l11 = SIGN_LORD[lr], SIGN_LORD[house_sign(lr, 10)], SIGN_LORD[house_sign(lr, 11)]
        ll_h, l10_h, l11_h = ph[ll], ph[l10], ph[l11]
        ll_dig = self._dig(ll, pmap[ll])
        hi, ca = [], []

        m_pts = 2.0
        if ll_h in (1, 4, 5, 7, 9, 10, 11): m_pts += 1.0; hi.append(f"LL {ll} H{ll_h}")
        elif ll_h in (6, 8, 12): m_pts -= 1.0; ca.append(f"LL {ll} H{ll_h}")
        if ll_dig in ('exalt', 'own'): m_pts += 0.5; hi.append(f"LL {ll} {ll_dig}")
        elif ll_dig == 'debil': m_pts -= 0.5; ca.append(f"LL {ll} debil")
        kl_set = {SIGN_LORD[house_sign(lr, h)] for h in (1, 4, 7, 10)}
        tl_set = {SIGN_LORD[house_sign(lr, h)] for h in (1, 5, 9)}
        ry = [tuple(sorted([k, t])) for k in kl_set for t in tl_set if k != t and (pmap[k] == pmap[t] or abs(pmap[k] - pmap[t]) == 6)]
        if ry: m_pts += 1.0; hi.append(f"Rajayoga ({'/'.join(ry[0])})")
        elif l10_h in (1, 4, 5, 7, 9, 10, 11) and l11_h in (1, 2, 4, 5, 7, 9, 10, 11): m_pts += 0.5; hi.append("10L/11L strong")
        if ll in MKS_HOUSE and ll_h == MKS_HOUSE[ll]: m_pts -= 1.0; ca.append(f"LL {ll} MKS")
        if ll in combust: m_pts -= 0.5; ca.append(f"LL {ll} combust")
        if ll in war: m_pts -= 0.5; ca.append(f"LL {ll} war loss")
        if l10 in MKS_HOUSE and l10_h == MKS_HOUSE[l10]: m_pts -= 0.5; ca.append(f"10L {l10} MKS")
        h8m = [p for p in NAT_MALEFICS if ph[p] == 8]
        if len(h8m) >= 2 and ph['Jupiter'] not in (8, 4, 2, 12): m_pts -= 1.0; ca.append(f"H8 malefics ({','.join(h8m)})")
        if cond.get('lagna_gandanta'): m_pts -= 0.5; ca.append("Lagna Gandanta")
        m_pts = round(max(0.0, min(4.0, m_pts)), 1)

        s_pts = 2.0 if self.sav[lr] >= 29 else (1.0 if self.sav[lr] >= 26 else 0.0)
        jb, abh = ph['Jupiter'] in (1, 5, 7, 9), (ph['Sun'] == 10)
        kart, arg = self._kartari_argala(lr, pmap, tnum)
        b_pts = (1.0 if jb else 0.0) + (1.0 if abh else 0.0) + (0.5 if kart == 'shubha' else (-0.5 if kart == 'paapa' else 0.0)) + (0.5 if arg else 0.0)
        if jb: hi.append(f"♃ Jup H{ph['Jupiter']}→Lag")
        if abh: hi.append("☀ Abhijit (Sun H10)")
        if kart == 'shubha': hi.append("Shubha Kartari")
        elif kart == 'paapa': ca.append("Paapa Kartari")
        b_pts = round(max(0.0, min(2.0, b_pts)), 1)

        hl_h = ph[hora_lord]
        hl_ok = hl_h in (1, 2, 4, 5, 7, 9, 10, 11) and hl_h != MKS_HOUSE.get(hora_lord) and hora_lord not in combust and hora_lord not in war
        h_pts = (1.0 if hora_lord in self.strong_horas else 0.0) + (1.0 if hl_ok else 0.0) + (1.0 if (hora_lord in dasa_lords or hora_lord in self.yogakarakas) else (0.5 if self._dig(hora_lord, pmap[hora_lord]) in ('exalt', 'own') else 0.0))
        if not hl_ok and hora_lord in combust: ca.append(f"Hora {hora_lord} combust")
        elif hl_h in (6, 8, 12): ca.append(f"Hora {hora_lord} H{hl_h}")
        h_pts = round(min(3.0, h_pts), 1)

        def ok(pl: str) -> bool:
            return ph.get(pl, 1) not in (6, 8, 12) and ph.get(pl, 1) != MKS_HOUSE.get(pl) and pl not in combust and pl not in war
        pl_pts = (0.5 if ok(tithi_lord) else 0.0) + (0.5 if ok(nak_lord) else 0.0)
        klord = KARANA_LORD[kar]
        k_ok = (kar not in FIXED_OR_VISHTI) and (ok(klord) or klord in self.strong_horas)
        if kar == 'Vishti': ca.append("Vishti (Bhadra)")
        elif kar in FIXED_OR_VISHTI: ca.append(f"Fixed {kar}")
        d1_total = round(min(12.0, max(0.0, m_pts + s_pts + b_pts + h_pts + pl_pts)), 1)
        return {
            'd1_total': d1_total, 'm_pts': m_pts, 's_pts': s_pts, 'b_pts': b_pts, 'h_pts': h_pts, 'pl_pts': pl_pts,
            'k_ok': k_ok, 'v_ok': ok(vara_lord), 'hi': hi, 'ca': ca, 'jb': jb, 'abh': abh, 'ph': ph,
            'houses': self._house_map(lr, pmap, cond),
        }

    def audit_live_varga_deep(self, varga: str, lons: Dict[str, float], cond: dict, full_planets: bool,
                              d1_lr: int, d1_ph: Dict[str, int], tnum: int, kar: str,
                              panch_lords: Dict[str, str]) -> dict:
        meta = VARGA_DOMAIN_META[varga]
        v_lag = calc_varga_rashi(lons['Lagna'], varga, self.varga_methods)
        v_ll = SIGN_LORD[v_lag]
        rel_nat = sign_house(v_lag, self.natal_varga_lagna[varga])
        combust, war = cond.get('combust', {}), set(cond.get('war_losers', []))
        wax = tnum <= 15
        bens = {'Jupiter', 'Venus', 'Mercury'} | ({'Moon'} if wax else set())
        mals = {'Sun', 'Mars', 'Saturn', 'Rahu', 'Ketu'} | (set() if wax else {'Moon'})
        hi, ca = [], []

        if full_planets:
            v_pmap = {p: calc_varga_rashi(lons[p], varga, self.varga_methods) for p in PLANETS_9}
            v_ph = {p: sign_house(r, v_lag) for p, r in v_pmap.items()}
            houses_map = self._house_map(v_lag, v_pmap, cond)
            pts = 2.0

            vll_h, vll_dig = v_ph[v_ll], self._dig(v_ll, v_pmap[v_ll])
            if vll_h in (1, 4, 5, 7, 9, 10, 11): pts += 0.8; hi.append(f"LL {v_ll} H{vll_h}")
            elif vll_h in (6, 8, 12): pts -= 0.8; ca.append(f"LL {v_ll} H{vll_h}")
            if vll_dig in ('exalt', 'own'): pts += 0.5; hi.append(f"LL {v_ll} {vll_dig}")
            elif vll_dig == 'debil': pts -= 0.6; ca.append(f"LL {v_ll} debil")
            if (v_ll in MKS_HOUSE and vll_h == MKS_HOUSE[v_ll]) or v_ll in combust or v_ll in war:
                pts -= 0.5; ca.append(f"LL {v_ll} afflicted")

            kh_list = meta['karya_houses']
            k_lords = list(dict.fromkeys(SIGN_LORD[house_sign(v_lag, kh)] for kh in kh_list))
            kl_good = sum(1 for kl in k_lords if v_ph[kl] in (1, 2, 4, 5, 7, 9, 10, 11) and self._dig(kl, v_pmap[kl]) != 'debil' and kl not in combust)
            if kl_good == len(k_lords): pts += 0.6; hi.append(f"Karya H{'/H'.join(map(str, kh_list))} strong")
            elif kl_good == 0: pts -= 0.5; ca.append("Karya lord weak")

            kar_good = sum(1 for kp in meta['karakas'] if v_ph[kp] in (1, 2, 4, 5, 7, 9, 10, 11) and self._dig(kp, v_pmap[kp]) != 'debil' and kp not in combust)
            if kar_good >= 2: pts += 0.4; hi.append("Karakas strong")
            elif kar_good == 0: pts -= 0.4

            kh0 = kh_list[0]
            if any(v_ph[p] == kh0 for p in bens) and not any(v_ph[p] == kh0 for p in mals):
                pts += 0.3; hi.append(f"Benefic in H{kh0}")
            elif sum(1 for p in mals if v_ph[p] == kh0) >= 2 and not any(v_ph[p] == kh0 for p in bens):
                pts -= 0.4; ca.append(f"Malefics in H{kh0}")

            kart, arg = self._kartari_argala(v_lag, v_pmap, tnum)
            if kart == 'shubha': pts += 0.4; hi.append("Shubha Kartari")
            elif kart == 'paapa': pts -= 0.5; ca.append("Paapa Kartari")
            if arg: pts += 0.3; hi.append("Shubha Argala")

            if v_lag == d1_lr: pts += 0.4; hi.append("Vargottama Lagna")
            elif d1_ph.get(v_ll, 1) in (1, 4, 5, 7, 9, 10, 11): pts += 0.2

            hl = panch_lords['hora']
            pkeys = list(set(panch_lords[k] for k in meta['panchanga_keys'] if k in panch_lords))
            pk_good = sum(1 for pl in pkeys if v_ph.get(pl, 1) in (1, 2, 4, 5, 7, 9, 10, 11) and self._dig(pl, v_pmap[pl]) != 'debil' and pl not in combust)
            if pk_good == len(pkeys): pts += 0.4; hi.append(f"Hora {hl} H{v_ph[hl]} clean")
            elif v_ph[hl] in (6, 8, 12) or self._dig(hl, v_pmap[hl]) == 'debil': pts -= 0.5; ca.append(f"Hora {hl} weak")

            if v_lag in meta['natal_power_signs']: pts += 0.6; hi.append(f"Natal {varga} Power (H{rel_nat})")
            elif rel_nat in (1, 4, 5, 7, 9, 10, 11): pts += 0.3; hi.append(f"Natal {varga} H{rel_nat}")
            if v_lag in meta['natal_caution_signs'] or rel_nat in (6, 8, 12): pts -= 0.6; ca.append(f"Natal Dusthana H{rel_nat}")

            if sum(1 for p in NAT_MALEFICS if v_ph[p] == 8) >= 2 and v_ph['Jupiter'] not in (8, 4, 2, 12):
                pts -= 0.5; ca.append("H8 malefics")

            t_role = self.tithi_roles[tnum][0]
            if varga == 'D2':
                if 'Dhana' in t_role or 'Laabha' in t_role: pts += 0.3; hi.append(t_role)
                if kar == 'Vishti': pts -= 0.5; ca.append("Vishti")
            elif varga == 'D4':
                if d1_lr in FIXED_SIGNS: pts += 0.4; hi.append("Fixed D1")
                if kar == 'Vishti' or tnum in RIKTA_TITHIS: pts -= 0.5; ca.append("Vishti/Rikta")
            elif varga == 'D9':
                if v_ph['Mars'] in (1, 7) or v_ph['Sun'] in (1, 7): pts -= 0.5; ca.append("Mars/Sun H1/H7")
            elif varga == 'D10':
                if kar == 'Vishti': pts -= 0.4; ca.append("Vishti")
            elif varga == 'D16':
                if hl == 'Mercury' or KARANA_LORD[kar] == 'Mercury': pts -= 0.4; ca.append("Merc caution")
                if kar == 'Vishti': pts -= 0.4; ca.append("Vishti")

            return {
                'varga': varga, 'lagna': RASHI_SHORT[v_lag], 'lagna_num': v_lag,
                'score': round(max(0.0, min(5.0, pts)), 1), 'mode': 'Full',
                'hi': hi[:4], 'ca': ca[:3], 'houses': houses_map, 'natal_house': rel_nat,
            }

        v_moon = calc_varga_rashi(lons['Moon'], varga, self.varga_methods)
        mo_h = sign_house(v_moon, v_lag)
        pts = 1.5
        if v_lag in meta['natal_power_signs']: pts += 1.0; hi.append(f"Natal {varga} Power (H{rel_nat})")
        elif rel_nat in (1, 4, 5, 7, 9, 10, 11): pts += 0.6; hi.append(f"Natal {varga} H{rel_nat}")
        elif rel_nat in (6, 8, 12): pts -= 0.6; ca.append(f"Natal Dusthana H{rel_nat}")
        if mo_h in (1, 2, 4, 5, 7, 9, 10, 11): pts += 0.8; hi.append(f"Mo H{mo_h}")
        if v_ll in self.strong_horas: pts += 0.7; hi.append(f"LL {v_ll} strong")
        if v_lag == d1_lr: pts += 0.5; hi.append("Vargottama")
        if varga == 'D4' and d1_lr in FIXED_SIGNS: pts += 0.4
        if kar == 'Vishti' and varga in ('D2', 'D4', 'D10', 'D16'): pts -= 0.5; ca.append("Vishti")
        return {
            'varga': varga, 'lagna': RASHI_SHORT[v_lag], 'lagna_num': v_lag,
            'score': round(max(0.0, min(5.0, pts)), 1), 'mode': 'Lag+Mo',
            'hi': hi[:3], 'ca': ca[:2], 'houses': {str(mo_h): ['Mo']}, 'natal_house': rel_nat,
        }

    def scan_sub_hora_varga(self, varga: str, cs: float, ce: float, day_idx: int, asc_fn, state_fn,
                            mr: int, full_planets: bool, d1_lr: int, d1_ph: Dict[str, int],
                            tnum: int, kar: str, panch_lords: Dict[str, str]) -> dict:
        meta = VARGA_DOMAIN_META[varga]
        buf, min_clean = meta['sandhi_buf'], meta['min_clean']
        step = 1.0 if varga == 'D16' else 2.0
        segs, t, seg_s = [], cs, cs
        cur_v = calc_varga_rashi(asc_fn(t), varga, self.varga_methods)
        while t < ce:
            nxt = min(t + step, ce)
            nxt_v = calc_varga_rashi(asc_fn(nxt), varga, self.varga_methods)
            if nxt_v != cur_v:
                lo, hi_t = t, nxt
                for _ in range(8):
                    mid = (lo + hi_t) / 2.0
                    if calc_varga_rashi(asc_fn(mid), varga, self.varga_methods) == cur_v: lo = mid
                    else: hi_t = mid
                segs.append((cur_v, seg_s, hi_t))
                cur_v, seg_s = nxt_v, hi_t
            t = nxt
        segs.append((cur_v, seg_s, ce))

        sub_windows = []
        for idx_s, (_, s0, e0) in enumerate(segs):
            a = s0 + (buf if idx_s > 0 else 0.0)
            b = e0 - (buf if idx_s < len(segs) - 1 else 0.0)
            if b - a < min_clean:
                if len(segs) == 1 and (e0 - s0) >= 3.0: a, b = s0, e0
                else: continue
            _, lons, cond = state_fn((a + b) / 2.0, mr)
            au = self.audit_live_varga_deep(varga, lons, cond, full_planets, d1_lr, d1_ph, tnum, kar, panch_lords)
            sub_windows.append({
                'start_min': round(a - day_idx * 1440.0, 1), 'end_min': round(b - day_idx * 1440.0, 1),
                'time_str': f"{fmt_hm_local(a, day_idx)}–{fmt_hm_local(b, day_idx)}", 'dur_m': int(round(b - a)),
                'lagna': au['lagna'], 'lagna_num': au['lagna_num'], 'score': au['score'],
                'natal_house': au['natal_house'], 'hi': au['hi'], 'ca': au['ca'], 'houses': au['houses'],
            })
        if not sub_windows:
            _, lons, cond = state_fn((cs + ce) / 2.0, mr)
            au = self.audit_live_varga_deep(varga, lons, cond, full_planets, d1_lr, d1_ph, tnum, kar, panch_lords)
            sub_windows.append({
                'start_min': round(cs - day_idx * 1440.0, 1), 'end_min': round(ce - day_idx * 1440.0, 1),
                'time_str': f"{fmt_hm_local(cs, day_idx)}–{fmt_hm_local(ce, day_idx)}", 'dur_m': int(round(ce - cs)),
                'lagna': au['lagna'], 'lagna_num': au['lagna_num'], 'score': au['score'],
                'natal_house': au['natal_house'], 'hi': au['hi'], 'ca': au['ca'], 'houses': au['houses'],
            })
        best = max(sub_windows, key=lambda w: (w['score'], w['dur_m']))
        return {
            'varga': varga, 'best_score': best['score'], 'best_lagna': best['lagna'],
            'best_time': best['time_str'], 'best_dur': best['dur_m'],
            'best_start_min': best['start_min'], 'best_end_min': best['end_min'],
            'best_hi': best['hi'], 'best_ca': best['ca'], 'best_natal_house': best['natal_house'],
            'sub_windows': sub_windows[:6],
        }

    def check_sensitive_transits(self, lons: Dict[str, float], full_planets: bool) -> List[dict]:
        alerts = []
        bodies = ('Sun', 'Moon', 'Mars', 'Mercury', 'Jupiter', 'Venus', 'Saturn', 'Rahu') if full_planets else ('Moon',)
        for p in bodies:
            if p not in lons: continue
            for sp_key, sp_lon in self.sensitive_pts.items():
                diff = angular_diff(lons[p], sp_lon)
                if diff <= self.orb_deg:
                    lbl, theme, v_tag = SENSITIVE_LABELS[sp_key]
                    alerts.append({'planet': p, 'target': lbl, 'theme': theme, 'varga': v_tag, 'orb': round(diff, 2),
                                   'text': f"{p} ☌ {lbl} ({diff:.1f}° · {theme})"})
        alerts.sort(key=lambda x: x['orb'])
        return alerts[:3]

    @staticmethod
    def rank_key(s: dict, intent: str = 'general'):
        tier_ord = {'Gold': 4, 'Good': 3, 'Caution': 2, 'Avoid': 1}[s['tier']]
        return (1 if s['is_apex'] else 0, tier_ord, s['pvr_score'], s['d1_score'], s['panch_score'], 1 if s['is_override'] else 0, s['dur_m'])

    def evaluate_range(self, astro_data: dict, wake_end_hhmm: str = '22:30', min_dur: int = 8,
                       intent: str = 'general', hora_mode: str = 'equal') -> dict:
        tithi_segs, karana_segs = astro_data['tithi_segs'], astro_data['karana_segs']
        nak_segs, moon_segs = astro_data['nak_segs'], astro_data['moon_segs']
        full_planets = astro_data['has_exact_planets']
        wake_min = parse_hm(wake_end_hhmm) or (22 * 60 + 30)
        tithi_bounds = [e for _, _, e in tithi_segs]
        days_out, all_waking, apex_list = [], [], []
        stats = {'waking': 0, 'night': 0, 'Apex': 0, 'Gold': 0, 'Good': 0, 'Caution': 0, 'Avoid': 0, 'Override': 0, 'alert_days': 0}

        for dm in astro_data['days']:
            i, d, day_name = dm['day_idx'], dm['date'], dm['day_name']
            vara, vara_lord = VARA_NUM[day_name], VARA_LORD[day_name]
            sr, ss, next_sr, yoga = dm['sr'], dm['ss'], dm['next_sr'], dm['yoga']
            bad = [dm['rahu'], dm['yama'], dm['gulika']] + dm['durs'] + dm['varjyas']
            act_dasa = get_active_dasas(self.profile, dm['date_iso'])
            dasa_lords = {act_dasa[k][m] for k in ('ashtottari', 'vimsottari', 'moola') if k in act_dasa for m in ('md', 'ad')} - {'Rahu', 'Ketu'}

            start_idx = CHALDEAN.index(vara_lord)
            if hora_mode == 'mahakala':
                dl, nl = (ss - sr) / 12.0, (next_sr - ss) / 12.0
                hora_segs = ([((CHALDEAN[(start_idx + k) % 7], f"Day H{k + 1}"), sr + k * dl, sr + (k + 1) * dl) for k in range(12)]
                             + [((CHALDEAN[(start_idx + 12 + k) % 7], f"Night H{k + 1}"), ss + k * nl, ss + (k + 1) * nl) for k in range(12)])
            else:
                el = (next_sr - sr) / 24.0
                hora_segs = [((CHALDEAN[(start_idx + k) % 7], f"H{k + 1}"), sr + k * el, sr + (k + 1) * el) for k in range(24)]

            day_mid = (sr + ss) / 2.0
            _, mid_lons, _ = dm['state_fn'](day_mid, lookup_seg(moon_segs, day_mid))
            day_alerts = self.check_sensitive_transits(mid_lons, full_planets) if mid_lons else []
            seen_al = {(a['planet'], a['target']) for a in day_alerts}

            wake_cut = i * 1440 + wake_min
            pts = {sr, ss, next_sr, wake_cut}
            for _, s, e in dm['lagna_segs']: pts.update([s, e])
            for _, s, e in hora_segs: pts.update([s, e])
            for sl in (tithi_segs, karana_segs, nak_segs, moon_segs):
                for _, s, e in sl:
                    if sr < s < next_sr: pts.add(s)
                    if sr < e < next_sr: pts.add(e)
            pts = sorted(pts)

            slots = []
            for a, b in zip(pts[:-1], pts[1:]):
                if b - a < 1.0: continue
                mid = (a + b) / 2.0
                tnum, nnum = lookup_seg(tithi_segs, mid), lookup_seg(nak_segs, mid)
                mr, lr = lookup_seg(moon_segs, mid), lookup_seg(dm['lagna_segs'], mid)
                if (tnum + vara + nnum + lr) % 9 not in (0, 3, 5, 7): continue
                for cs, ce in subtract_intervals([(a, b)], bad):
                    dur_m = int(round(ce - cs))
                    if dur_m < min_dur: continue
                    is_night = (ce > wake_cut + 0.5)
                    smid = (cs + ce) / 2.0
                    kar = lookup_seg(karana_segs, smid); klord = KARANA_LORD[kar]
                    hora_lord, hora_num_lbl = lookup_seg(hora_segs, smid)
                    tithi_lord, nak_lord = get_tithi_lord(tnum), get_nak_lord(nnum)
                    tithi_sandhi = any(abs(smid - tb) <= 18.0 for tb in tithi_bounds)

                    pmap, lons, cond = dm['state_fn'](smid, mr)
                    d1_res = self.audit_d1_pvr(lr, pmap, cond, kar, hora_lord, vara_lord, tithi_lord, nak_lord, tnum, dasa_lords)
                    ph = d1_res['ph']

                    c_pts, c_lbl, c_v = self.score_chandra(mr)
                    ta_pts, ta_lbl, ta_v = self.score_tara(nnum)
                    raw_ti = self.tithi_pts[tnum]
                    ti_pts = 1.5 if raw_ti == 2 else (0.5 if raw_ti == 1 else 0.0)
                    if tithi_sandhi: ti_pts = max(0.0, ti_pts - 0.5); d1_res['ca'].append("Tithi Sandhi")
                    ti_v = self.tithi_veto.get(tnum)
                    y_pts = 0.0 if yoga in YOGA_VETO else (0.5 if yoga in YOGA_BAD else 1.5)
                    y_v = yoga if yoga in YOGA_VETO else None
                    kv_pts = (0.5 if d1_res['k_ok'] else 0.0) + (0.5 if d1_res['v_ok'] else 0.0)

                    panch_score = round(min(8.0, c_pts + ta_pts + ti_pts + y_pts + kv_pts), 1)
                    d1_score = d1_res['d1_total']
                    pvr_score = round(min(20.0, panch_score + d1_score), 1)
                    vetoes = [v for v in (c_v, ta_v, ti_v, y_v) if v]
                    if vetoes or pvr_score <= 4.0: tier = 'Avoid'
                    elif pvr_score >= 14.5 and c_pts >= 1.5 and ta_pts == 2.0: tier = 'Gold'
                    elif pvr_score >= 11.0: tier = 'Good'
                    else: tier = 'Caution'
                    is_apex = (tier == 'Gold' and pvr_score >= 16.5 and d1_score >= 9.5 and panch_score >= 6.5)
                    is_override = (tier == 'Avoid' and len(vetoes) == 1 and d1_score >= 9.5 and d1_res['m_pts'] >= 3.0)

                    panch_lords = {'hora': hora_lord, 'vara': vara_lord, 'tithi': tithi_lord, 'nak': nak_lord, 'karana': klord}
                    vargas_out = {vk: self.scan_sub_hora_varga(vk, cs, ce, i, dm['asc_fn'], dm['state_fn'], mr, full_planets, lr, ph, tnum, kar, panch_lords) for vk in ACTION_VARGAS}
                    v_ranked = sorted(ACTION_VARGAS, key=lambda vk: (vargas_out[vk]['best_score'], vargas_out[vk]['best_dur']), reverse=True)
                    spotlights = [{'varga': vk, 'icon': VARGA_DOMAIN_META[vk]['icon'], 'short': VARGA_DOMAIN_META[vk]['short'],
                                   'score': vargas_out[vk]['best_score'], 'lagna': vargas_out[vk]['best_lagna'],
                                   'time_str': vargas_out[vk]['best_time'], 'strength': 'prime'}
                                  for vk in v_ranked if vargas_out[vk]['best_score'] >= 4.0]
                    if not spotlights:
                        spotlights = [{'varga': vk, 'icon': VARGA_DOMAIN_META[vk]['icon'], 'short': VARGA_DOMAIN_META[vk]['short'],
                                       'score': vargas_out[vk]['best_score'], 'lagna': vargas_out[vk]['best_lagna'],
                                       'time_str': vargas_out[vk]['best_time'], 'strength': 'good'}
                                      for vk in v_ranked[:2] if vargas_out[vk]['best_score'] >= 3.4]

                    slot_alerts = self.check_sensitive_transits(lons, full_planets) if lons else []
                    for al in slot_alerts:
                        if not is_night and (al['planet'], al['target']) not in seen_al:
                            day_alerts.append(al); seen_al.add((al['planet'], al['target']))

                    cond_flags = []
                    if tithi_sandhi: cond_flags.append("Tithi Sandhi")
                    if cond.get('lagna_gandanta'): cond_flags.append("Lagna Gandanta")
                    if cond.get('moon_gandanta'): cond_flags.append("Moon Gandanta")
                    if cond.get('combust'): cond_flags.append("Combust: " + ", ".join(f"{PLANET_ABBR[k]}({v:.0f}°)" for k, v in cond['combust'].items()))
                    if cond.get('wars'): cond_flags.append("War: " + "; ".join(cond['wars']))

                    h_occ: Dict[int, List[str]] = {}
                    for pl, hn in ph.items(): h_occ.setdefault(hn, []).append(PLANET_ABBR[pl])

                    slot_obj = {
                        'day_idx': i, 'date': d, 'date_iso': d.isoformat(),
                        'date_str': d.strftime('%b %-d, %Y') if os.name != 'nt' else d.strftime('%b %d, %Y').replace(' 0', ' '),
                        'day_name': day_name, 'start_abs': cs, 'end_abs': ce,
                        'time_str': f"{fmt_hm_local(cs, i)}–{fmt_hm_local(ce, i)}", 'dur_m': dur_m, 'is_night': is_night,
                        'lr': lr, 'lagna_name': RASHI_NAME[lr], 'lagna_short': RASHI_SHORT[lr], 'sav': self.sav[lr],
                        'mr': mr, 'moon_short': RASHI_SHORT[mr], 'mo_bav': self.mo_bav[mr],
                        'tnum': tnum, 'nnum': nnum, 'tithi_short': TITHI_SHORT[tnum], 't_role': self.tithi_roles[tnum][0],
                        'tithi_lord': tithi_lord, 'nak_lord': nak_lord, 'tithi_sandhi': tithi_sandhi,
                        'nak_full': NAK_FULL[NAK_LIST[nnum - 1]], 'c_pts': c_pts, 'c_lbl': c_lbl,
                        'ta_pts': ta_pts, 'ta_lbl': ta_lbl, 'ti_pts': ti_pts, 'y_pts': y_pts, 'kv_pts': kv_pts, 'yoga': yoga,
                        'panch_score': panch_score, 'd1_score': d1_score, 'pvr_score': pvr_score, 'tier': tier, 'vetoes': vetoes,
                        'kar': kar, 'klord': klord, 'hora_lord': hora_lord, 'hora_num_lbl': hora_num_lbl,
                        'hora_h': ph[hora_lord], 'hora_note': self.hora_notes[hora_lord],
                        'is_dasa_hora': hora_lord in dasa_lords, 'is_yk_hora': hora_lord in self.yogakarakas,
                        'd1_breakdown': {'m': d1_res['m_pts'], 's': d1_res['s_pts'], 'b': d1_res['b_pts'], 'h': d1_res['h_pts'], 'pl': d1_res['pl_pts']},
                        'd1_houses': d1_res['houses'], 'vargas': vargas_out, 'spotlights': spotlights, 'cond_flags': cond_flags,
                        'alerts': slot_alerts, 'hi': d1_res['hi'], 'ca': d1_res['ca'], 'jb': d1_res['jb'], 'abh': d1_res['abh'],
                        'is_apex': is_apex, 'is_override': is_override,
                        'chart_summary': " · ".join(f"H{h}:{','.join(h_occ[h])}" for h in sorted(h_occ)),
                        'day_rank': None, 'period_rank': None,
                    }
                    slots.append(slot_obj)
                    if not is_night:
                        stats['waking'] += 1; stats[tier] += 1; all_waking.append(slot_obj)
                        if is_apex: stats['Apex'] += 1; apex_list.append(slot_obj)
                        if is_override: stats['Override'] += 1
                    else: stats['night'] += 1

            w_sorted = sorted([s for s in slots if not s['is_night']], key=lambda x: self.rank_key(x), reverse=True)
            for rk_i, sl in enumerate(w_sorted, 1): sl['day_rank'] = rk_i
            if day_alerts: stats['alert_days'] += 1
            mr_sr, mr_ev = lookup_seg(moon_segs, sr + 1), lookup_seg(moon_segs, min(wake_cut, next_sr - 1))
            moon_hdr = f"{RASHI_NAME[mr_sr]} (BAV {self.mo_bav[mr_sr]})" if mr_sr == mr_ev else f"{RASHI_SHORT[mr_sr]}({self.mo_bav[mr_sr]}) → {RASHI_SHORT[mr_ev]}({self.mo_bav[mr_ev]})"
            t_pak, t_nm = TITHI_NAMES[dm['tithi_sr'] - 1]
            date_lbl = d.strftime('%b %-d, %Y') if os.name != 'nt' else d.strftime('%b %d, %Y').replace(' 0', ' ')
            days_out.append({
                'day_idx': i, 'date': d, 'date_iso': d.isoformat(), 'day_name': day_name,
                'full_date': f"{date_lbl} ({day_name[:3]})", 'sr': fmt_hm_local(sr, i), 'ss': fmt_hm_local(ss, i), 'vara_lord': vara_lord,
                'sunrise_tithi': f"{t_pak} {t_nm} (→{fmt_hm_local(dm['tithi_sr_end'], i)})",
                'sunrise_nak': f"{NAK_FULL[NAK_LIST[dm['nak_sr'] - 1]]} (→{fmt_hm_local(dm['nak_sr_end'], i)})",
                'yoga': yoga, 'yoga_status': 'Veto' if yoga in YOGA_VETO else ('Bad' if yoga in YOGA_BAD else 'Good'),
                'moon_hdr': moon_hdr, 'alerts': day_alerts[:3],
                'rahu': f"{fmt_hm_local(dm['rahu'][0], i)}–{fmt_hm_local(dm['rahu'][1], i)}",
                'yama': f"{fmt_hm_local(dm['yama'][0], i)}–{fmt_hm_local(dm['yama'][1], i)}",
                'gulika': f"{fmt_hm_local(dm['gulika'][0], i)}–{fmt_hm_local(dm['gulika'][1], i)}",
                'durs': ", ".join(f"{fmt_hm_local(ds, i)}–{fmt_hm_local(de, i)}" for ds, de in dm['durs']) or "None",
                'varjya': ", ".join(f"{fmt_hm_local(vs, i)}–{fmt_hm_local(ve, i)}" for vs, ve in dm['varjyas']) or "None",
                'slots': slots,
                'waking_gold': sum(1 for s in slots if not s['is_night'] and s['tier'] == 'Gold'),
                'waking_apex': sum(1 for s in slots if not s['is_night'] and s['is_apex']),
                'waking_good': sum(1 for s in slots if not s['is_night'] and s['tier'] == 'Good'),
            })

        all_waking_sorted = sorted(all_waking, key=lambda x: self.rank_key(x), reverse=True)
        for rk, sl in enumerate(all_waking_sorted, 1): sl['period_rank'] = rk
        apex_list.sort(key=lambda s: s['period_rank'])
        mid_date = astro_data['start_date'] + dt.timedelta(days=(astro_data['end_date'] - astro_data['start_date']).days // 2)
        return {
            'start_date': astro_data['start_date'], 'end_date': astro_data['end_date'],
            'backend_label': astro_data['backend_label'], 'has_exact_planets': full_planets,
            'default_intent': intent, 'period_dasas': get_active_dasas(self.profile, mid_date.isoformat()),
            'stats': stats, 'days': days_out, 'all_waking_sorted': all_waking_sorted, 'apex_list': apex_list,
        }


def _ics_escape(s: str) -> str:
    return s.replace('\\', '\\\\').replace('\n', '\\n').replace(',', '\\,').replace(';', '\\;')


def _ics_fold(line: str) -> str:
    if len(line.encode('utf-8')) <= 75: return line
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode('utf-8')) > 74: out.append(cur); cur = " " + ch
        else: cur += ch
    if cur: out.append(cur)
    return "\r\n".join(out)


def render_ics(result: dict, tz_name: str, tz_offset_hours: float, ics_filter: str = 'top1_and_gold') -> Tuple[str, int]:
    sd = result['start_date']
    tz_delta = dt.timedelta(hours=tz_offset_hours)
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    selected = []
    for d in result['days']:
        w_slots = [s for s in d['slots'] if not s['is_night']]
        has_gold = any(s['tier'] == 'Gold' for s in w_slots)
        for s in w_slots:
            keep = (s['is_apex'] if ics_filter == 'apex' else (s['tier'] == 'Gold') if ics_filter == 'gold'
                    else (s['tier'] in ('Gold', 'Good')) if ics_filter == 'gold_good'
                    else (s['is_apex'] or s['tier'] == 'Gold' or (not has_gold and s['tier'] == 'Good' and s['day_rank'] == 1)))
            if keep: selected.append(s)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Personal Muhurta Engine V6//PVR Pushya Paksha//EN",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH", f"X-WR-CALNAME:Muhurta PVR V6 ({sd.strftime('%b %Y')})", f"X-WR-TIMEZONE:{tz_name}"]
    for s in selected:
        st_u = (dt.datetime(sd.year, sd.month, sd.day) + dt.timedelta(minutes=round(s['start_abs'])) - tz_delta).strftime('%Y%m%dT%H%M%SZ')
        en_u = (dt.datetime(sd.year, sd.month, sd.day) + dt.timedelta(minutes=round(s['end_abs'])) - tz_delta).strftime('%Y%m%dT%H%M%SZ')
        pre = "🏆 APEX" if s['is_apex'] else ("★ GOLD" if s['tier'] == 'Gold' else "✓ #1 GOOD")
        sp_txt = "/".join(f"{sp['varga']} {sp['short']}" for sp in s['spotlights'][:2]) or "General"
        summary = f"{pre} #{s['period_rank']} · {s['lagna_short']}(SAV {s['sav']}) · {s['hora_lord']} Hora [{s['pvr_score']:.1f}/20] — {sp_txt}"
        snipers = [f"  {VARGA_DOMAIN_META[vk]['icon']} {vk} {VARGA_DOMAIN_META[vk]['short']}: {s['vargas'][vk]['best_score']:.1f}/5 ({s['vargas'][vk]['best_lagna']} · {s['vargas'][vk]['best_time']})"
                   for vk in ACTION_VARGAS if s['vargas'][vk]['best_score'] >= 3.5]
        desc = [f"PVR Score: {s['pvr_score']:.1f}/20 (Panchanga {s['panch_score']:.1f}/8 | D1+Hora {s['d1_score']:.1f}/12 | {s['tier']})",
                f"Rising Lagna: {s['lagna_name']} (SAV {s['sav']}) | Equal Hora: {s['hora_lord']} ({s['hora_num_lbl']}, H{s['hora_h']})",
                f"Panchanga: {s['tithi_short']} ({s['t_role']}) | {s['nak_full']} ({s['ta_lbl']}) | Yoga: {s['yoga']} | Karana: {s['kar']} ({s['klord']})"]
        if snipers: desc.append("Best Sub-Windows:\n" + "\n".join(snipers))
        if s['alerts']: desc.append("Transits: " + " · ".join(a['text'] for a in s['alerts']))
        if s['cond_flags']: desc.append("Conditions: " + " · ".join(s['cond_flags']))
        lines.extend(["BEGIN:VEVENT", f"UID:muhurta-v6-{s['date_iso']}-{int(round(s['start_abs']))}-{s['lagna_short']}@panchanga",
                      f"DTSTAMP:{stamp}", f"DTSTART:{st_u}", f"DTEND:{en_u}",
                      _ics_fold(f"SUMMARY:{_ics_escape(summary)}"), _ics_fold(f"DESCRIPTION:{_ics_escape(chr(10).join(desc))}"), "END:VEVENT"])
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n", len(selected)


def run_self_test(profile: dict) -> bool:
    km = {'Lagna': 'Lagna', 'Sun': 'Sun - AK', 'Moon': 'Moon', 'Mars': 'Mars - PiK', 'Mercury': 'Mercury - AmK/DK',
          'Jupiter': 'Jupiter - BK', 'Venus': 'Venus - PK', 'Saturn': 'Saturn - MK', 'Rahu': 'Rahu - GK', 'Ketu': 'Ketu'}
    lons = {p: profile['sensitive_points'][k]['lon'] for p, k in km.items()}
    methods = profile.get('varga_methods', {})
    ok = True
    print("=== V6 8-Chart Divisional Self-Test vs natal_profile.json ===")
    for vk in ('D2', 'D3', 'D4', 'D7', 'D9', 'D10', 'D16'):
        hits = sum(1 for p, lon in lons.items() if RASHI_SHORT[calc_varga_rashi(lon, vk, methods)] == profile['vargas_16'][vk][p])
        if hits != 10: ok = False
        print(f"  {vk:3s} ({methods.get(vk, 'DEFAULT'):11s}): {hits}/10 exact matches")
    scorer = MuhurtaScorerV5(profile)
    cond = compute_planetary_conditions(lons)
    d1_lr = calc_varga_rashi(lons['Lagna'], 'D1', methods)
    d1_ph = {p: sign_house(calc_varga_rashi(lons[p], 'D1', methods), d1_lr) for p in PLANETS_9}
    pl = {'hora': 'Mercury', 'vara': 'Mars', 'tithi': 'Jupiter', 'nak': 'Venus', 'karana': 'Sun'}
    sample = {vk: scorer.audit_live_varga_deep(vk, lons, cond, True, d1_lr, d1_ph, 11, 'Bava', pl) for vk in ACTION_VARGAS}
    print("  Deep audit sample:", {k: f"{v['lagna']} {v['score']:.1f}/5" for k, v in sample.items()})
    return ok


def main() -> None:
    ap = argparse.ArgumentParser(description="Personal Muhurta Engine V6 (Unified PVR + 8-Chart Sniper)")
    ap.add_argument('--profile', default='natal_profile.json')
    ap.add_argument('--start'); ap.add_argument('--end'); ap.add_argument('--jhora-tsv')
    ap.add_argument('--self-test', action='store_true')
    ap.add_argument('--intent', default='general')
    ap.add_argument('--city'); ap.add_argument('--lat', type=float); ap.add_argument('--lon', type=float)
    ap.add_argument('--tz', type=float); ap.add_argument('--tz-name'); ap.add_argument('--ayanamsa', default='TRUE_PUSHYA')
    ap.add_argument('--wake-end', default='22:30'); ap.add_argument('--hora-mode', default='equal', choices=['equal', 'mahakala'])
    ap.add_argument('--ics'); ap.add_argument('--ics-filter', default='top1_and_gold', choices=['apex', 'gold', 'top1_and_gold', 'gold_good'])
    args = ap.parse_args()
    profile = load_profile(args.profile)
    if args.self_test: raise SystemExit(0 if run_self_test(profile) else 1)
    loc = profile['default_location']
    lat = args.lat if args.lat is not None else loc['lat']
    lon = args.lon if args.lon is not None else loc['lon']
    tz_off = args.tz if args.tz is not None else loc['tz_offset_hours']
    tz_name = args.tz_name or loc['tz_name']
    if args.jhora_tsv: astro = JHoraTSVBackend(args.jhora_tsv).build_range()
    elif args.start and args.end: astro = SwissEphBackend(lat, lon, tz_off, args.ayanamsa).build_range(dt.date.fromisoformat(args.start), dt.date.fromisoformat(args.end))
    else: ap.error("Provide --start/--end, --jhora-tsv, or --self-test.")
    res = MuhurtaScorerV5(profile).evaluate_range(astro, wake_end_hhmm=args.wake_end, intent=args.intent, hora_mode=args.hora_mode)
    st = res['stats']
    print(f"[{res['backend_label']}] {res['start_date']}..{res['end_date']} | Waking={st['waking']} (+{st['night']} Nt) | Apex={st['Apex']} Gold={st['Gold']} Good={st['Good']} Caution={st['Caution']} Avoid={st['Avoid']}")
    if args.ics:
        ics_out, n_ev = render_ics(res, tz_name, tz_off, args.ics_filter)
        with open(args.ics, 'w', encoding='utf-8', newline='') as f: f.write(ics_out)
        print(f"Wrote V6 ICS -> {args.ics} ({n_ev} events)")


if __name__ == '__main__':
    main()
