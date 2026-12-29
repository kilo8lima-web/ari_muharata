#!/usr/bin/env python3
"""
Phase 2 Personal Daily Panchanga & Muhurta Engine (V5 — Live Vargas + Intent Engine)
====================================================================================
Dual-Backend Sidereal Engine (Pushya Paksha Ayanamsa matching Jagannatha Hora):
  1. Swiss Ephemeris (`pyswisseph`) — full autonomous mode for any date range & city,
     computing exact live Muhurta D9, D10 (5-8), D2 (Uma Shambhu), and D4 charts +
     exact ±3° transit alerts on Bhrigu Bindu, Sree Lagna, Varnada & Indu Lagna.
  2. Jagannatha Hora TSV (`--jhora-tsv`) — zero-dependency mode with exact Lagna+Moon
     V5 divisional resonance & Moon sensitive-point alerts.

Quick Start (Swiss Ephemeris):
  pip install pyswisseph
  python panchanga_engine_v5.py --start 2027-02-01 --end 2027-02-28 \
      --intent website_tech --html feb-2027-v5.html --ics feb-2027-v5.ics

Zero-Dependency JHora TSV Mode:
  python panchanga_engine_v5.py --jhora-tsv "Jan 27" \
      --intent general --html jan-2027-v5.html --ics jan-2027-v5.ics

Self-Test Divisional Formulas Against natal_profile.json:
  python panchanga_engine_v5.py --self-test
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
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
MOVABLE_SIGNS = {1, 4, 7, 10}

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
TECH_CRAFT_NAKS = {12, 13, 14, 15, 16, 22, 27}

YOGA_NAMES = [
    'Vishkambha', 'Priti', 'Ayushman', 'Soubhagya', 'Sobhana', 'Atiganda', 'Sukarman', 'Dhriti', 'Soola',
    'Ganda', 'Vriddhi', 'Dhruva', 'Vyaghata', 'Harshana', 'Vajra', 'Siddhi', 'Vyatipata', 'Variyan',
    'Parigha', 'Siva', 'Siddha', 'Sadhya', 'Subha', 'Sukla', 'Brahma', 'Indra', 'Vaidhriti'
]
YOGA_BAD = {'Vishkambha', 'Atiganda', 'Soola', 'Ganda', 'Vyaghata', 'Vajra', 'Parigha'}
YOGA_VETO = {'Vyatipata', 'Vaidhriti'}

TARA_NAMES = {
    1: 'Janma', 2: 'Sampat', 3: 'Vipat', 4: 'Kshema', 5: 'Pratyak',
    6: 'Sadhana', 7: 'Naidhana', 8: 'Mitra', 9: 'Parama Mitra'
}

WEEKDAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
VARA_NUM = {'Sunday': 1, 'Monday': 2, 'Tuesday': 3, 'Wednesday': 4, 'Thursday': 5, 'Friday': 6, 'Saturday': 7}
VARA_LORD = {
    'Sunday': 'Sun', 'Monday': 'Moon', 'Tuesday': 'Mars', 'Wednesday': 'Mercury',
    'Thursday': 'Jupiter', 'Friday': 'Venus', 'Saturday': 'Saturn'
}
RAHU_SLICE = {'Sunday': 8, 'Monday': 2, 'Tuesday': 7, 'Wednesday': 5, 'Thursday': 6, 'Friday': 4, 'Saturday': 3}
YAMA_SLICE = {'Sunday': 5, 'Monday': 4, 'Tuesday': 3, 'Wednesday': 2, 'Thursday': 1, 'Friday': 7, 'Saturday': 6}
GULIKA_SLICE = {'Sunday': 7, 'Monday': 6, 'Tuesday': 5, 'Wednesday': 4, 'Thursday': 3, 'Friday': 2, 'Saturday': 1}
DURMUHURTA_SLICES = {
    'Sunday': [14], 'Monday': [8, 12], 'Tuesday': [4, 11], 'Wednesday': [8],
    'Thursday': [12, 13], 'Friday': [4, 9], 'Saturday': [1, 2],
}
VARJYA_START_GHATIS = {
    1: 50, 2: 4, 3: 30, 4: 40, 5: 14, 6: 21, 7: 30, 8: 20, 9: 32,
    10: 30, 11: 20, 12: 1, 13: 21, 14: 20, 15: 14, 16: 14, 17: 10, 18: 14,
    19: 20, 20: 20, 21: 20, 22: 10, 23: 10, 24: 18, 25: 16, 26: 30, 27: 30
}

CHALDEAN = ['Sun', 'Venus', 'Mercury', 'Moon', 'Saturn', 'Jupiter', 'Mars']
SIGN_LORD = {
    1: 'Mars', 2: 'Venus', 3: 'Mercury', 4: 'Moon', 5: 'Sun', 6: 'Mercury',
    7: 'Venus', 8: 'Mars', 9: 'Jupiter', 10: 'Saturn', 11: 'Saturn', 12: 'Jupiter'
}
MKS_HOUSE = {'Sun': 12, 'Moon': 8, 'Mars': 7, 'Mercury': 7, 'Jupiter': 3, 'Venus': 6, 'Saturn': 1, 'Rahu': 9}
NAT_MALEFICS = {'Sun', 'Mars', 'Saturn', 'Rahu', 'Ketu'}

MOV_KARANAS = ['Bava', 'Balava', 'Kaulava', 'Taitula', 'Garija', 'Vanija', 'Vishti']
KARANA_LORD = {
    'Bava': 'Sun', 'Balava': 'Moon', 'Kaulava': 'Mars', 'Taitula': 'Mercury',
    'Garija': 'Jupiter', 'Vanija': 'Venus', 'Vishti': 'Saturn',
    'Kimstughna': 'Mercury', 'Sakuni': 'Mars', 'Chatushpada': 'Sun', 'Naga': 'Rahu'
}
FIXED_OR_VISHTI = {'Vishti', 'Sakuni', 'Chatushpada', 'Naga', 'Kimstughna'}

INTENT_META = {
    'general': {
        'label': 'Balanced Daily Muhurta', 'short': 'Balanced', 'varga': 'D9+D10',
        'tattva': 'All 5 Tattvas balanced',
        'desc': 'Standard dual-layer V3 + V4 + live D9/D10 divisional average.'
    },
    'website_tech': {
        'label': 'Website / Tech Launch & Publishing', 'short': 'Website/Tech', 'varga': 'D10',
        'tattva': 'Prithvi (Karana) + Vayu (Star) + Mercury/Venus',
        'desc': 'Prioritizes Fixed Lagna, clean Mercury, appealing Venus, non-Vishti Karana & live D10.'
    },
    'career_deal': {
        'label': 'Career, Client Pitch & Contracts', 'short': 'Career/Deals', 'varga': 'D10',
        'tattva': 'Agni (Vara) + Jala (Tithi) + 10th House',
        'desc': 'Prioritizes high SAV, non-Rikta/non-Vishti timing, strong 10H, power Horas & live D10.'
    },
    'finance_wealth': {
        'label': 'Finance, Banking & Investments', 'short': 'Finance/D2', 'varga': 'D2',
        'tattva': 'Jala (Tithi) + Prithvi (Karana) + Uma Shambhu D2',
        'desc': 'Prioritizes Dhana/Laabha Tithis, Fixed Lagna, Venus/Jupiter/Sun Hora & live D2 (US).'
    },
    'property_home': {
        'label': 'Property, Real Estate & Home', 'short': 'Property/D4', 'varga': 'D4',
        'tattva': 'Prithvi (Karana) + Fixed Lagna + 4th House',
        'desc': 'Prioritizes Fixed Lagna, strong 4th House/Mars/Venus, zero Vishti/Rikta & live D4.'
    },
    'sadhana_study': {
        'label': 'Spiritual Sadhana, Mantra & Deep Study', 'short': 'Sadhana/Study', 'varga': 'D9',
        'tattva': 'Akasha (Yoga) + Vayu (Star) + 5H/9H Dharma',
        'desc': 'Flips Vyatipata/Vaidhriti/Amavasya/Purnima into spiritual boosters + rewards live D9.'
    },
}

SENSITIVE_LABELS = {
    'Bhrigu Bindu': ('Bhrigu Bindu', 'Destiny/Breakthrough'),
    'Sree Lagna': ('Sree Lagna', 'Lakshmi/Prosperity'),
    'Varnada Lagna': ('Varnada Lagna', 'Career/Standing'),
    'Indu Lagna': ('Indu Lagna', 'Wealth/Cashflow'),
    'Lagna': ('Natal Lagna', 'Self/Vitality'),
    'Sun - AK': ('Natal AK Sun', 'Soul/Authority'),
    'Mercury - AmK/DK': ('Natal AmK Merc', 'Career/Tech'),
}


def calc_varga_rashi(lon: float, varga: str, methods: Optional[dict] = None) -> int:
    methods = methods or {}
    lon = lon % 360.0
    s = int(lon // 30.0)
    deg = lon % 30.0

    if varga == 'D2':
        mode = methods.get('D2', 'UMA_SHAMBHU').upper()
        part = int(deg // 15.0)
        if mode == 'UMA_SHAMBHU':
            r0 = (2 * s + part) % 12 if (s % 2 == 0) else (2 * s + 1 - part) % 12
            return r0 + 1
        if mode == 'PARIVRITTI':
            return ((2 * s + part) % 12) + 1
        return (5 if part == 0 else 4) if (s % 2 == 0) else (4 if part == 0 else 5)

    if varga == 'D4':
        part = int(deg // 7.5)
        return ((s + part * 3) % 12) + 1

    if varga == 'D9':
        return (int(lon // (30.0 / 9.0)) % 12) + 1

    if varga == 'D10':
        mode = methods.get('D10', '5-8').upper()
        part = int(deg // 3.0)
        if mode == '5-8':
            r0 = (s + part) % 12 if (s % 2 == 0) else (s + 4 - part) % 12
            return r0 + 1
        start = s if (s % 2 == 0) else (s + 8) % 12
        return ((start + part) % 12) + 1

    raise ValueError(f"Unsupported varga: {varga}")


def angular_diff(a: float, b: float) -> float:
    d = abs((a - b) % 360.0)
    return min(d, 360.0 - d)


def house_sign(lr: int, h: int) -> int:
    return ((lr - 1 + h - 1) % 12) + 1


def sign_house(r: int, lr: int) -> int:
    return ((r - lr) % 12) + 1


def parse_hm(s: str) -> Optional[int]:
    if not s or not s.strip():
        return None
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
            if be <= s or bs >= e:
                nxt.append((s, e))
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


class SwissEphBackend:
    def __init__(self, lat: float, lon: float, tz_offset_hours: float, ayanamsa: str = 'TRUE_PUSHYA',
                 ephe_path: Optional[str] = None):
        if not HAS_SWISSEPH:
            raise RuntimeError(
                "pyswisseph is not installed. Install it via `pip install pyswisseph` "
                "or run in zero-dependency mode with `--jhora-tsv <file>`."
            )
        self.lat, self.lon, self.tz_off = lat, lon, tz_offset_hours
        self.ayanamsa_name = ayanamsa.upper()

        # Locate Swiss Ephemeris data files (SE_EPHE_PATH or local ./ephe folder)
        cand_paths = [
            ephe_path,
            os.environ.get('SE_EPHE_PATH'),
            os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ephe'),
            os.path.abspath('ephe'),
        ]
        resolved_ephe = next((p for p in cand_paths if p and os.path.isdir(p)), None)
        if resolved_ephe:
            swe.set_ephe_path(resolved_ephe)

        has_se1 = bool(
            resolved_ephe
            and os.path.isfile(os.path.join(resolved_ephe, 'sepl_18.se1'))
            and os.path.isfile(os.path.join(resolved_ephe, 'semo_18.se1'))
        )
        has_stars = bool(resolved_ephe and os.path.isfile(os.path.join(resolved_ephe, 'sefstars.txt')))
        self.ephe_flag = swe.FLG_SWIEPH if has_se1 else swe.FLG_MOSEPH

        sidm_map = {
            'TRUE_PUSHYA': getattr(swe, 'SIDM_TRUE_PUSHYA', 29),
            'LAHIRI': swe.SIDM_LAHIRI, 'RAMAN': swe.SIDM_RAMAN, 'KP': swe.SIDM_KRISHNAMURTI,
        }
        if self.ayanamsa_name not in sidm_map:
            raise ValueError(f"Unsupported ayanamsa '{ayanamsa}'. Use one of {list(sidm_map.keys())}")
        if self.ayanamsa_name == 'TRUE_PUSHYA' and not has_stars:
            # SIDM_TRUE_PUSHYA needs sefstars.txt; fall back to Lahiri if missing rather than crashing
            print("WARNING: sefstars.txt not found in ephe path; falling back from TRUE_PUSHYA to LAHIRI.")
            self.ayanamsa_name = 'LAHIRI'
        swe.set_sid_mode(sidm_map[self.ayanamsa_name], 0, 0)
        self.flags = self.ephe_flag | swe.FLG_SIDEREAL

    def local_dt_to_jd(self, d: dt.date, minutes_from_midnight: float) -> float:
        return swe.julday(d.year, d.month, d.day, (minutes_from_midnight / 60.0) - self.tz_off)

    def jd_to_abs_min(self, jd: float, base_date: dt.date) -> float:
        return (jd - self.local_dt_to_jd(base_date, 0.0)) * 1440.0

    def abs_min_to_jd(self, abs_min: float, base_date: dt.date) -> float:
        return self.local_dt_to_jd(base_date, 0.0) + abs_min / 1440.0

    def _planet_lon(self, jd: float, body: int) -> float:
        return swe.calc_ut(jd, body, self.flags)[0][0] % 360.0

    def get_longitudes_at_jd(self, jd: float) -> Dict[str, float]:
        _, ascmc = swe.houses_ex(jd, self.lat, self.lon, b'P', self.flags)
        rahu = self._planet_lon(jd, swe.TRUE_NODE)
        return {
            'Lagna': ascmc[0] % 360.0,
            'Sun': self._planet_lon(jd, swe.SUN), 'Moon': self._planet_lon(jd, swe.MOON),
            'Mars': self._planet_lon(jd, swe.MARS), 'Mercury': self._planet_lon(jd, swe.MERCURY),
            'Jupiter': self._planet_lon(jd, swe.JUPITER), 'Venus': self._planet_lon(jd, swe.VENUS),
            'Saturn': self._planet_lon(jd, swe.SATURN), 'Rahu': rahu, 'Ketu': (rahu + 180.0) % 360.0,
        }

    def get_asc_rashi(self, jd: float) -> int:
        _, ascmc = swe.houses_ex(jd, self.lat, self.lon, b'P', self.flags)
        return int((ascmc[0] % 360.0) // 30.0) + 1

    def get_sunrise_sunset(self, d: dt.date, base_date: dt.date) -> Tuple[float, float]:
        jd_start = self.local_dt_to_jd(d, 0.0)
        geopos = (self.lon, self.lat, 0.0)
        rsmi_r = swe.CALC_RISE | swe.BIT_DISC_CENTER | swe.BIT_NO_REFRACTION
        rsmi_s = swe.CALC_SET | swe.BIT_DISC_CENTER | swe.BIT_NO_REFRACTION
        _, tret_r = swe.rise_trans(jd_start, swe.SUN, rsmi_r, geopos, 0.0, 0.0, self.ephe_flag)
        _, tret_s = swe.rise_trans(tret_r[0], swe.SUN, rsmi_s, geopos, 0.0, 0.0, self.ephe_flag)
        return self.jd_to_abs_min(tret_r[0], base_date), self.jd_to_abs_min(tret_s[0], base_date)

    def _tithi_val(self, jd: float) -> int:
        return int(((self._planet_lon(jd, swe.MOON) - self._planet_lon(jd, swe.SUN)) % 360.0) // 12.0) + 1

    def _karana_val(self, jd: float) -> str:
        kidx = int(((self._planet_lon(jd, swe.MOON) - self._planet_lon(jd, swe.SUN)) % 360.0) // 6.0)
        return get_karana_name((kidx // 2) + 1, kidx % 2)

    def _nak_val(self, jd: float) -> int:
        return int(self._planet_lon(jd, swe.MOON) // (360.0 / 27.0)) + 1

    def _yoga_val(self, jd: float) -> str:
        return YOGA_NAMES[int(((self._planet_lon(jd, swe.MOON) + self._planet_lon(jd, swe.SUN)) % 360.0) // (360.0 / 27.0))]

    def _moon_rashi_val(self, jd: float) -> int:
        return int(self._planet_lon(jd, swe.MOON) // 30.0) + 1

    def _find_segments(self, fn, start_abs: float, end_abs: float, base_date: dt.date, step_min: float = 15.0) -> List[Tuple]:
        segs = []
        t = start_abs
        cur_val = fn(self.abs_min_to_jd(t, base_date))
        seg_start = start_abs
        while t < end_abs:
            nxt = min(t + step_min, end_abs)
            nxt_val = fn(self.abs_min_to_jd(nxt, base_date))
            if nxt_val != cur_val:
                lo, hi = t, nxt
                for _ in range(14):
                    mid = (lo + hi) / 2.0
                    if fn(self.abs_min_to_jd(mid, base_date)) == cur_val: lo = mid
                    else: hi = mid
                segs.append((cur_val, seg_start, hi))
                cur_val, seg_start = nxt_val, hi
            t = nxt
        segs.append((cur_val, seg_start, end_abs))
        return segs

    def build_range(self, start_date: dt.date, end_date: dt.date) -> dict:
        n_days = (end_date - start_date).days + 1
        pad_start, pad_end = -1.5 * 1440.0, (n_days + 1.5) * 1440.0
        tithi_segs = self._find_segments(self._tithi_val, pad_start, pad_end, start_date, 60.0)
        karana_segs = self._find_segments(self._karana_val, pad_start, pad_end, start_date, 30.0)
        nak_segs = self._find_segments(self._nak_val, pad_start, pad_end, start_date, 60.0)
        moon_segs = self._find_segments(self._moon_rashi_val, pad_start, pad_end, start_date, 60.0)

        all_varjyas = []
        for nnum, ns, ne in nak_segs:
            vs = ns + (ne - ns) * (VARJYA_START_GHATIS[nnum] / 60.0)
            all_varjyas.append((vs, vs + (ne - ns) * (4.0 / 60.0)))

        days_meta = []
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
            lagna_segs = self._find_segments(self.get_asc_rashi, sr, next_sr, start_date, 10.0)
            yoga_sr = self._yoga_val(self.abs_min_to_jd(sr + 0.5, start_date))
            t_sr_item = lookup_seg_full(tithi_segs, sr + 0.5)
            n_sr_item = lookup_seg_full(nak_segs, sr + 0.5)

            def make_lon_fn(sd=start_date):
                def _fn(abs_m: float, mr: int) -> Tuple[Dict[str, int], Optional[Dict[str, float]]]:
                    lons = self.get_longitudes_at_jd(self.abs_min_to_jd(abs_m, sd))
                    pmap = {p: int(v // 30.0) + 1 for p, v in lons.items() if p != 'Lagna'}
                    return pmap, lons
                return _fn

            days_meta.append({
                'day_idx': i, 'date': d, 'date_iso': d.isoformat(), 'day_name': day_name,
                'sr': sr, 'ss': ss, 'next_sr': next_sr,
                'rahu': rahu, 'yama': yama, 'gulika': gulika, 'durs': durs, 'varjyas': varjyas,
                'lagna_segs': lagna_segs, 'yoga': yoga_sr,
                'tithi_sr': t_sr_item[0], 'tithi_sr_end': t_sr_item[2],
                'nak_sr': n_sr_item[0], 'nak_sr_end': n_sr_item[2],
                'planets_fn': make_lon_fn(),
            })

        return {
            'start_date': start_date, 'end_date': end_date,
            'tithi_segs': tithi_segs, 'karana_segs': karana_segs,
            'nak_segs': nak_segs, 'moon_segs': moon_segs,
            'days': days_meta, 'has_exact_planets': True,
            'backend_label': f"Swiss Ephemeris ({self.ayanamsa_name}) · Full 9-Planet V5",
        }


class JHoraTSVBackend:
    def __init__(self, tsv_path: str):
        self.tsv_path = tsv_path

    @staticmethod
    def _parse_row_date(r: dict) -> dt.date:
        g = (r.get('Gregorian Date') or '').strip()
        m_dmy = re.match(r'^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$', g)
        if m_dmy:
            return dt.date(int(m_dmy.group(3)), int(m_dmy.group(2)), int(m_dmy.group(1)))
        m_ymd = re.match(r'^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$', g)
        if m_ymd:
            return dt.date(int(m_ymd.group(1)), int(m_ymd.group(2)), int(m_ymd.group(3)))
        m_map = {
            'January': 1, 'February': 2, 'March': 3, 'April': 4, 'May': 5, 'June': 6,
            'July': 7, 'August': 8, 'September': 9, 'October': 10, 'November': 11, 'December': 12
        }
        y = int(r['Year'].strip())
        m = m_map[r['Month'].strip()]
        day_str = (r.get('FullDate') or g.split()[0]).strip()
        d = int(re.match(r'^(\d{1,2})', day_str).group(1))
        return dt.date(y, m, d)

    def build_range(self) -> dict:
        with open(self.tsv_path, 'r', encoding='utf-8') as f:
            rows = list(csv.DictReader(f, delimiter='\t'))
        if not rows:
            raise ValueError(f"No rows found in JHora TSV: {self.tsv_path}")

        start_date = self._parse_row_date(rows[0])
        end_date = self._parse_row_date(rows[-1])

        tithi_events, seen = [], set()
        for i, r in enumerate(rows):
            tnum = TITHI_IDX[(r['Paksha'], r['Tithi'])]
            sr = i * 1440 + parse_hm(r['Sunrise'])
            te = parse_hm(r['TithiEndTime'])
            same_next = (
                i + 1 < len(rows) and rows[i + 1]['Paksha'] == r['Paksha']
                and rows[i + 1]['Tithi'] == r['Tithi'] and rows[i + 1]['TithiEndTime'] == r['TithiEndTime']
            )
            end_abs = (i + 1) * 1440 + te if same_next else (i * 1440 + te + (1440 if i * 1440 + te < sr else 0))
            if (tnum, end_abs) not in seen:
                seen.add((tnum, end_abs)); tithi_events.append((tnum, end_abs))

        tithi_segs = [(tithi_events[0][0], tithi_events[0][1] - 24.5 * 60, tithi_events[0][1])]
        for idx in range(1, len(tithi_events)):
            tnum, end_abs = tithi_events[idx]
            prev_t, ps, pe = tithi_segs[-1]
            if (tnum - prev_t) % 30 == 1:
                tithi_segs.append((tnum, pe, end_abs))
            else:
                dp = pe - ps
                dn = (tithi_events[idx + 1][1] - end_abs) if idx + 1 < len(tithi_events) else dp
                mid = pe + (end_abs - pe) * ((2 * dp + dn) / (3 * dp + 3 * dn))
                tithi_segs.append(((prev_t % 30) + 1, pe, mid))
                tithi_segs.append((tnum, mid, end_abs))
        tithi_segs.append(((tithi_segs[-1][0] % 30) + 1, tithi_segs[-1][2], tithi_segs[-1][2] + 26.2 * 60))

        karana_segs = []
        for tnum, s, e in tithi_segs:
            mid = (s + e) / 2.0
            karana_segs.append((get_karana_name(tnum, 0), s, mid))
            karana_segs.append((get_karana_name(tnum, 1), mid, e))

        nak_events, seen = [], set()
        for i, r in enumerate(rows):
            nnum = NAK_IDX[r['Nakshatra']]
            sr = i * 1440 + parse_hm(r['Sunrise'])
            ne = parse_hm(r['NakshatraEndTime'])
            same_next = (
                i + 1 < len(rows) and rows[i + 1]['Nakshatra'] == r['Nakshatra']
                and rows[i + 1]['NakshatraEndTime'] == r['NakshatraEndTime']
            )
            end_abs = (i + 1) * 1440 + ne if same_next else (i * 1440 + ne + (1440 if i * 1440 + ne < sr else 0))
            if (nnum, end_abs) not in seen:
                seen.add((nnum, end_abs)); nak_events.append((nnum, end_abs))

        nak_segs = [(nak_events[0][0], nak_events[0][1] - 25.2 * 60, nak_events[0][1])]
        for idx in range(1, len(nak_events)):
            nnum, end_abs = nak_events[idx]
            prev_n, ps, pe = nak_segs[-1]
            if (nnum - prev_n) % 27 == 1:
                nak_segs.append((nnum, pe, end_abs))
            else:
                dp = pe - ps
                dn = (nak_events[idx + 1][1] - end_abs) if idx + 1 < len(nak_events) else dp
                mid = pe + (end_abs - pe) * ((2 * dp + dn) / (3 * dp + 3 * dn))
                nak_segs.append(((prev_n % 27) + 1, pe, mid))
                nak_segs.append((nnum, mid, end_abs))
        nak_segs.append(((nak_segs[-1][0] % 27) + 1, nak_segs[-1][2], nak_segs[-1][2] + 26.8 * 60))

        moon_raw = []
        for nnum, s, e in nak_segs:
            ps, pe = (nnum - 1) * 4, nnum * 4
            rs, re_ = ps // 9 + 1, (pe - 1) // 9 + 1
            if rs == re_: moon_raw.append((rs, s, e))
            else:
                tc = s + (e - s) * ((rs * 9 - ps) / 4.0)
                moon_raw.append((rs, s, tc)); moon_raw.append((re_, tc, e))
        moon_segs = []
        for rn, s, e in moon_raw:
            if moon_segs and moon_segs[-1][0] == rn: moon_segs[-1] = (rn, moon_segs[-1][1], e)
            else: moon_segs.append((rn, s, e))

        def get_varjyas(i: int) -> List[Tuple[float, float]]:
            r = rows[i]
            sr = parse_hm(r['Sunrise'])
            out = []
            prev_p = {(rows[i - 1][f'Varjya{k}Start'], rows[i - 1][f'Varjya{k}End']) for k in ('1', '2') if i > 0 and rows[i - 1][f'Varjya{k}Start']}
            next_p = {(rows[i + 1][f'Varjya{k}Start'], rows[i + 1][f'Varjya{k}End']) for k in ('1', '2') if i + 1 < len(rows) and rows[i + 1][f'Varjya{k}Start']}
            for k in ('1', '2'):
                vs_s, ve_s = r[f'Varjya{k}Start'].strip(), r[f'Varjya{k}End'].strip()
                if not vs_s: continue
                vs, ve = parse_hm(vs_s), parse_hm(ve_s)
                if ve < vs: ve += 1440
                if vs < sr:
                    if ve <= sr: out.append((i * 1440 + vs + 1440, i * 1440 + ve + 1440))
                    elif (vs_s, ve_s) in prev_p: out.append((i * 1440 + vs, i * 1440 + ve))
                    elif (vs_s, ve_s) in next_p: out.append((i * 1440 + vs + 1440, i * 1440 + ve + 1440))
                    else: out.append((i * 1440 + vs, i * 1440 + ve))
                else:
                    out.append((i * 1440 + vs, i * 1440 + ve))
            return out

        days_meta = []
        for i, r in enumerate(rows):
            d = self._parse_row_date(r)
            sr = i * 1440 + parse_hm(r['Sunrise'])
            ss = i * 1440 + parse_hm(r['Sunset'])
            next_sr = (i + 1) * 1440 + (parse_hm(rows[i + 1]['Sunrise']) if i + 1 < len(rows) else parse_hm(r['Sunrise']))
            day_name = r['Day'].strip()
            rs, re_ = map(parse_hm, r['RahuKala'].split('-'))
            d8 = (ss - sr) / 8.0
            rahu = (i * 1440 + rs, i * 1440 + re_)
            yama = (sr + (YAMA_SLICE[day_name] - 1) * d8, sr + YAMA_SLICE[day_name] * d8)
            gulika = (sr + (GULIKA_SLICE[day_name] - 1) * d8, sr + GULIKA_SLICE[day_name] * d8)
            durs = []
            for k in ('1', '2'):
                ds, de = parse_hm(r[f'DurMuhurta{k}Start']), parse_hm(r[f'DurMuhurta{k}End'])
                if ds is not None: durs.append((i * 1440 + ds, i * 1440 + de))
            varjyas = get_varjyas(i)

            lagna_segs = []
            cur_t = sr
            for k in range(1, 13):
                end_abs = i * 1440 + parse_hm(r[f'L{k}'])
                while end_abs <= cur_t: end_abs += 1440
                lagna_segs.append((RASHI_NUM_FROM_LONG[r[f'R{k}']], cur_t, min(end_abs, next_sr)))
                cur_t = end_abs
                if cur_t >= next_sr: break
            if cur_t < next_sr:
                lagna_segs.append(((RASHI_NUM_FROM_LONG[r['R12']] % 12) + 1, cur_t, next_sr))

            nn = {'Sun': 'Sun', 'Moon': 'Moon', 'Mars': 'Mars', 'Merc': 'Mercury', 'Jup': 'Jupiter', 'Ven': 'Venus', 'Sat': 'Saturn', 'Rah': 'Rahu', 'Ket': 'Ketu'}
            base_pm = {}
            for idx_r, col in enumerate(RASHI_COLS, 1):
                val = r[col].strip()
                if val:
                    for tok in [x.strip() for x in val.split(',')]:
                        if tok in nn: base_pm[nn[tok]] = idx_r

            def make_planets_fn(bpm=base_pm, lsegs=lagna_segs, nsegs=nak_segs):
                def _fn(abs_m: float, mr: int) -> Tuple[Dict[str, int], Optional[Dict[str, float]]]:
                    pm = dict(bpm); pm['Moon'] = mr
                    lr, ls, le = lookup_seg_full(lsegs, abs_m)
                    l_frac = max(0.0, min(0.999, (abs_m - ls) / max(1.0, le - ls)))
                    lag_lon = (lr - 1) * 30.0 + l_frac * 30.0
                    nnum, ns, ne = lookup_seg_full(nsegs, abs_m)
                    n_frac = max(0.0, min(0.999, (abs_m - ns) / max(1.0, ne - ns)))
                    moon_lon = ((nnum - 1) + n_frac) * (360.0 / 27.0)
                    return pm, {'Lagna': lag_lon % 360.0, 'Moon': moon_lon % 360.0}
                return _fn

            t_sr_item = lookup_seg_full(tithi_segs, sr + 0.5)
            n_sr_item = lookup_seg_full(nak_segs, sr + 0.5)
            days_meta.append({
                'day_idx': i, 'date': d, 'date_iso': d.isoformat(), 'day_name': day_name,
                'sr': sr, 'ss': ss, 'next_sr': next_sr,
                'rahu': rahu, 'yama': yama, 'gulika': gulika, 'durs': durs, 'varjyas': varjyas,
                'lagna_segs': lagna_segs, 'yoga': r['Yoga'].strip(),
                'tithi_sr': t_sr_item[0], 'tithi_sr_end': t_sr_item[2],
                'nak_sr': n_sr_item[0], 'nak_sr_end': n_sr_item[2],
                'planets_fn': make_planets_fn(),
            })

        return {
            'start_date': start_date, 'end_date': end_date,
            'tithi_segs': tithi_segs, 'karana_segs': karana_segs,
            'nak_segs': nak_segs, 'moon_segs': moon_segs,
            'days': days_meta, 'has_exact_planets': False,
            'backend_label': f"JHora TSV ({os.path.basename(self.tsv_path)}) · Lagna+Moon V5",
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
        self.varga_methods = profile.get('varga_methods', {'D2': 'UMA_SHAMBHU', 'D4': 'PARASHARA', 'D9': 'PARASHARA', 'D10': '5-8'})
        self.orb_deg = float(profile.get('sensitive_point_orb_deg', 3.0))
        self.natal_varga_lagna = {
            v: RASHI_NUM_FROM_SHORT[profile['vargas_16'][v]['Lagna']]
            for v in ('D2', 'D4', 'D9', 'D10')
        }
        self.sensitive_pts = {
            k: profile['sensitive_points'][k]['lon']
            for k in SENSITIVE_LABELS if k in profile.get('sensitive_points', {})
        }

    def score_chandra(self, mr: int) -> Tuple[int, str, Optional[str]]:
        h = ((mr - self.moon_rashi) % 12) + 1
        if h in (1, 3, 7, 10, 11): return 3, f"H{h} Strong", None
        if h == 6: return 2, f"H{h} Good", None
        if h == 8: return 0, "H8 Chandrashtama", "Chandrashtama"
        if h == 12: return 0, "H12 Vyaya", "Vyaya Chandra"
        return 0, f"H{h} Neutral", None

    def score_tara(self, nnum: int) -> Tuple[int, str, Optional[str]]:
        t = ((nnum - self.moon_nak) % 9) + 1
        tname = TARA_NAMES[t]
        if t in (2, 4, 6, 8, 9): return 3, tname, None
        if t == 1:
            if nnum == self.moon_nak: return 0, f"Exact Janma ({NAK_LIST[nnum - 1]})", f"Exact {NAK_LIST[nnum - 1]}"
            return 1, f"{tname} (Mild)", None
        if t == 3: return 0, "Vipat", "Vipat"
        if t == 7: return 0, "Naidhana", "Naidhana"
        return 0, tname, None

    def audit_muhurta_chart(self, lr: int, pmap: Dict[str, int], karana_name: str, hora_lord: str):
        ph = {p: sign_house(r, lr) for p, r in pmap.items()}
        ll, l10, l11 = SIGN_LORD[lr], SIGN_LORD[house_sign(lr, 10)], SIGN_LORD[house_sign(lr, 11)]
        ll_h, l10_h, l11_h = ph[ll], ph[l10], ph[l11]
        m_pts = 2; hi, ca = [], []
        if ll_h in (1, 4, 5, 7, 9, 10, 11): m_pts += 1; hi.append(f"LL {ll} in H{ll_h}")
        elif ll_h in (6, 8, 12): m_pts -= 1; ca.append(f"LL {ll} in H{ll_h}")

        kendra_lords = {SIGN_LORD[house_sign(lr, h)] for h in (1, 4, 7, 10)}
        kona_lords = {SIGN_LORD[house_sign(lr, h)] for h in (1, 5, 9)}
        ry = []
        for kl in kendra_lords:
            for tl in kona_lords:
                if kl == tl: continue
                if pmap[kl] == pmap[tl] or abs(pmap[kl] - pmap[tl]) == 6:
                    pair = tuple(sorted([kl, tl]))
                    if pair not in ry: ry.append(pair)
        if ry: m_pts += 1; hi.append(f"Rajayoga ({'/'.join(ry[0])})")
        elif l10_h in (1, 4, 5, 7, 9, 10, 11) and l11_h in (1, 2, 4, 5, 7, 9, 10, 11):
            m_pts += 1; hi.append("10th/11th lords well-placed")

        for rl, pl in [('LL', ll), ('10L', l10)]:
            if pl in MKS_HOUSE and ph[pl] == MKS_HOUSE[pl]:
                m_pts -= 1; ca.append(f"{rl} {pl} MKS (H{ph[pl]})")
        h8m = [p for p in NAT_MALEFICS if ph[p] == 8]
        if len(h8m) >= 2 and ph['Jupiter'] not in (8, 4, 2, 12):
            m_pts -= 1; ca.append(f"H8 malefics ({','.join(h8m)})")
        m_pts = max(0, min(4, m_pts))

        s_pts = 2 if self.sav[lr] >= 29 else (1 if self.sav[lr] >= 26 else 0)
        jb, abh = ph['Jupiter'] in (1, 5, 7, 9), (ph['Sun'] == 10)
        b_pts = 1 if (jb or abh) else 0
        if jb: hi.append(f"Jupiter H{ph['Jupiter']}→Lagna")
        if abh: hi.append("Abhijit Lagna (Sun H10)")

        klord = KARANA_LORD[karana_name]
        k_pts = 1 if (karana_name not in FIXED_OR_VISHTI and (ph.get(klord, 1) not in (6, 8, 12) or klord in self.strong_horas)) else 0
        if karana_name == 'Vishti': ca.append("Vishti (Bhadra) Karana")
        elif karana_name in FIXED_OR_VISHTI: ca.append(f"Fixed Karana ({karana_name})")

        h_pts = (1 if hora_lord in self.strong_horas else 0) + (
            1 if (ph[hora_lord] in (1, 2, 4, 5, 7, 9, 10, 11) and ph[hora_lord] != MKS_HOUSE.get(hora_lord)) else 0
        )
        return m_pts + s_pts + b_pts + k_pts + h_pts, m_pts, s_pts, b_pts, k_pts, h_pts, hi, ca, jb, abh, ph

    def audit_live_varga(self, varga: str, lons: Dict[str, float], full_planets: bool) -> dict:
        v_lag = calc_varga_rashi(lons['Lagna'], varga, self.varga_methods)
        v_ll = SIGN_LORD[v_lag]
        rel_nat = sign_house(v_lag, self.natal_varga_lagna[varga])
        nat_res = rel_nat in (1, 4, 5, 7, 9, 10, 11)
        notes = []

        if full_planets:
            v_pmap = {p: calc_varga_rashi(lons[p], varga, self.varga_methods)
                      for p in ('Sun', 'Moon', 'Mars', 'Mercury', 'Jupiter', 'Venus', 'Saturn', 'Rahu', 'Ketu')}
            v_ph = {p: sign_house(r, v_lag) for p, r in v_pmap.items()}
            pts = 2
            if v_ph[v_ll] in (1, 4, 5, 7, 9, 10, 11): pts += 1; notes.append(f"LL {v_ll} H{v_ph[v_ll]}")
            elif v_ph[v_ll] in (6, 8, 12): pts -= 1; notes.append(f"LL {v_ll} H{v_ph[v_ll]}!")

            karya_map = {
                'D10': ('Sun', 'Mercury', SIGN_LORD[house_sign(v_lag, 10)]),
                'D2': ('Jupiter', 'Venus', SIGN_LORD[house_sign(v_lag, 2)]),
                'D4': ('Mars', 'Venus', SIGN_LORD[house_sign(v_lag, 4)]),
                'D9': ('Jupiter', 'Venus', SIGN_LORD[house_sign(v_lag, 9)]),
            }
            if sum(1 for kp in set(karya_map[varga]) if v_ph[kp] in (1, 2, 4, 5, 7, 9, 10, 11)) >= 2:
                pts += 1; notes.append("Karya strong")
            if nat_res: pts += 1; notes.append(f"Nat {varga} H{rel_nat}")
            h8m = [p for p in NAT_MALEFICS if v_ph[p] == 8]
            if (v_ll in MKS_HOUSE and v_ph[v_ll] == MKS_HOUSE[v_ll]) or (len(h8m) >= 2 and v_ph['Jupiter'] not in (8, 4, 2, 12)):
                pts -= 1; notes.append("MKS/H8")
            pts = max(0, min(5, pts))
            p_abbr = {'Sun': 'Su', 'Moon': 'Mo', 'Mars': 'Ma', 'Mercury': 'Me', 'Jupiter': 'Ju', 'Venus': 'Ve', 'Saturn': 'Sa', 'Rahu': 'Ra', 'Ketu': 'Ke'}
            h_occ: Dict[int, List[str]] = {}
            for pl, hn in v_ph.items(): h_occ.setdefault(hn, []).append(p_abbr[pl])
            mini = " ".join(f"H{h}:{','.join(h_occ[h])}" for h in sorted(h_occ))
            return {'varga': varga, 'lagna': RASHI_SHORT[v_lag], 'score': pts, 'mode': 'Full', 'notes': notes, 'mini': mini}

        v_moon = calc_varga_rashi(lons['Moon'], varga, self.varga_methods)
        mo_h = sign_house(v_moon, v_lag)
        pts = 1
        if nat_res: pts += 1; notes.append(f"Nat {varga} H{rel_nat}")
        if mo_h in (1, 2, 4, 5, 7, 9, 10, 11): pts += 1; notes.append(f"Mo H{mo_h}")
        if v_ll in self.strong_horas: pts += 1; notes.append(f"LL {v_ll} strong")
        if v_lag in FIXED_SIGNS or self.sav[v_lag] >= 29: pts += 1
        pts = max(0, min(5, pts))
        return {'varga': varga, 'lagna': RASHI_SHORT[v_lag], 'score': pts, 'mode': 'Lag+Mo',
                'notes': notes, 'mini': f"Lag:{RASHI_SHORT[v_lag]} Mo:H{mo_h}({RASHI_SHORT[v_moon]})"}

    def check_sensitive_transits(self, lons: Dict[str, float], full_planets: bool) -> List[dict]:
        alerts = []
        bodies = ('Sun', 'Moon', 'Mars', 'Mercury', 'Jupiter', 'Venus', 'Saturn', 'Rahu') if full_planets else ('Moon',)
        for p in bodies:
            if p not in lons: continue
            for sp_key, sp_lon in self.sensitive_pts.items():
                diff = angular_diff(lons[p], sp_lon)
                if diff <= self.orb_deg:
                    lbl, theme = SENSITIVE_LABELS[sp_key]
                    alerts.append({'planet': p, 'target': lbl, 'theme': theme, 'orb': round(diff, 2),
                                   'text': f"{p} ☌ {lbl} ({diff:.1f}° · {theme})"})
        alerts.sort(key=lambda x: x['orb'])
        return alerts[:3]

    def compute_intent_scores(self, s: dict, ph: Dict[str, int], v5_map: Dict[str, dict]) -> Dict[str, dict]:
        lr, tnum, nnum, yoga, kar, hl = s['lr'], s['tnum'], s['nnum'], s['yoga'], s['kar'], s['hora_lord']
        v3, v4, t_role = s['v3'], s['v4'], s['t_role']
        is_fixed, is_rikta, is_vishti = lr in FIXED_SIGNS, tnum in RIKTA_TITHIS, kar == 'Vishti'
        is_fixed_kar = kar in FIXED_OR_VISHTI and not is_vishti
        d9_s, d10_s, d2_s, d4_s = v5_map['D9']['score'], v5_map['D10']['score'], v5_map['D2']['score'], v5_map['D4']['score']
        gen_v5 = round((d9_s + d10_s) / 2.0, 1)

        out = {'general': {'score': round(min(25.0, max(0.0, v3 + v4 + gen_v5)), 1), 'v5': gen_v5, 'varga_used': 'D9+D10', 'delta': 0.0, 'why': []}}

        dw, ww = 0.0, []
        if is_fixed: dw += 1.5; ww.append("+1.5 Fixed Lagna")
        if ph['Mercury'] in (1, 2, 4, 5, 9, 10, 11) and ph['Mercury'] != MKS_HOUSE['Mercury']: dw += 1.5; ww.append(f"+1.5 Clean Merc H{ph['Mercury']}")
        elif ph['Mercury'] in (6, 8, 12) or ph['Mercury'] == MKS_HOUSE['Mercury']: dw -= 1.5; ww.append(f"-1.5 Weak Merc H{ph['Mercury']}")
        if ph['Venus'] in (1, 4, 5, 7, 9, 10): dw += 1.0; ww.append(f"+1.0 UX Venus H{ph['Venus']}")
        if nnum in TECH_CRAFT_NAKS: dw += 1.0; ww.append("+1.0 Tech/Craft Star")
        if is_vishti: dw -= 2.0; ww.append("-2.0 Vishti Bhadra")
        elif is_fixed_kar: dw -= 1.0; ww.append(f"-1.0 Fixed {kar}")
        out['website_tech'] = {'score': round(min(25.0, max(0.0, v3 + v4 + d10_s + dw)), 1), 'v5': d10_s, 'varga_used': 'D10', 'delta': round(dw, 1), 'why': ww}

        dc, wc = 0.0, []
        if s['sav'] >= 29: dc += 1.0; wc.append(f"+1.0 SAV {s['sav']}")
        l10 = SIGN_LORD[house_sign(lr, 10)]
        if ph[l10] in (1, 2, 4, 5, 7, 9, 10, 11) and ph[l10] != MKS_HOUSE.get(l10): dc += 1.0; wc.append(f"+1.0 10L {l10} H{ph[l10]}")
        if hl in ('Mars', 'Saturn', 'Sun', 'Mercury'): dc += 1.0; wc.append(f"+1.0 {hl} Hora")
        if is_rikta: dc -= 1.5; wc.append("-1.5 Rikta Tithi")
        if is_vishti: dc -= 1.5; wc.append("-1.5 Vishti Karana")
        out['career_deal'] = {'score': round(min(25.0, max(0.0, v3 + v4 + d10_s + dc)), 1), 'v5': d10_s, 'varga_used': 'D10', 'delta': round(dc, 1), 'why': wc}

        df, wf = 0.0, []
        if is_fixed: df += 1.5; wf.append("+1.5 Fixed Lagna")
        if 'Dhana' in t_role or 'Laabha' in t_role: df += 1.0; wf.append(f"+1.0 {t_role}")
        if hl in ('Venus', 'Jupiter', 'Sun'): df += 1.0; wf.append(f"+1.0 {hl} Wealth Hora")
        if is_vishti: df -= 2.0; wf.append("-2.0 Vishti Bhadra")
        if is_rikta: df -= 1.5; wf.append("-1.5 Rikta Tithi")
        out['finance_wealth'] = {'score': round(min(25.0, max(0.0, v3 + v4 + d2_s + df)), 1), 'v5': d2_s, 'varga_used': 'D2', 'delta': round(df, 1), 'why': wf}

        dp, wp = 0.0, []
        if is_fixed: dp += 2.0; wp.append("+2.0 Fixed Lagna")
        l4 = SIGN_LORD[house_sign(lr, 4)]
        if ph[l4] in (1, 2, 4, 5, 7, 9, 10, 11) and ph[l4] != MKS_HOUSE.get(l4): dp += 1.0; wp.append(f"+1.0 4L {l4} H{ph[l4]}")
        if hl in ('Mars', 'Venus', 'Saturn'): dp += 0.5; wp.append(f"+0.5 {hl} Hora")
        if is_vishti: dp -= 2.0; wp.append("-2.0 Vishti Bhadra")
        if is_rikta: dp -= 1.5; wp.append("-1.5 Rikta Tithi")
        out['property_home'] = {'score': round(min(25.0, max(0.0, v3 + v4 + d4_s + dp)), 1), 'v5': d4_s, 'varga_used': 'D4', 'delta': round(dp, 1), 'why': wp}

        ds, ws = 0.0, []
        if yoga in YOGA_VETO or tnum in (15, 30): ds += 2.5; ws.append("+2.5 High-Tapas Yoga/Parva")
        if hl in ('Jupiter', 'Moon', 'Sun', 'Mercury'): ds += 1.0; ws.append(f"+1.0 {hl} Sattvic Hora")
        if 'Bhagya' in t_role or 'Putra' in t_role or ph['Jupiter'] in (1, 5, 9): ds += 1.0; ws.append("+1.0 Dharma/5H-9H")
        out['sadhana_study'] = {'score': round(min(25.0, max(0.0, v3 + v4 + d9_s + ds)), 1), 'v5': d9_s, 'varga_used': 'D9', 'delta': round(ds, 1), 'why': ws}

        return out

    def compute_domains(self, lr: int, tnum: int, yoga: str, karana_name: str, hora_lord: str, ph: Dict[str, int]):
        domains = []
        klord = KARANA_LORD[karana_name]
        t_role = self.tithi_roles[tnum][0]
        triggers = {hora_lord, klord}
        if lr in (3, 4, 8, 10) or 'Karma' in t_role or (triggers & {'Mars', 'Saturn', 'Sun', 'Venus'} and ph[SIGN_LORD[house_sign(lr, 10)]] not in (6, 8, 12)):
            domains.append(('career', 'Career (D10)'))
        if lr in (4, 9, 11) or 'Dhana' in t_role or 'Laabha' in t_role or (hora_lord in ('Venus', 'Jupiter', 'Sun') and karana_name != 'Vishti'):
            domains.append(('wealth', 'Wealth (D2)'))
        if lr in (6, 10, 2) or 'Matri' in t_role or (triggers & {'Mercury', 'Mars', 'Saturn'} and ph[SIGN_LORD[house_sign(lr, 4)]] in (1, 2, 4, 5, 7, 9, 10, 11)):
            domains.append(('property', 'Property (D4)'))
        if lr in (4, 2, 7) or 'Kalatra' in t_role or (hora_lord in ('Venus', 'Saturn', 'Moon') and ph[SIGN_LORD[house_sign(lr, 7)]] in (1, 4, 5, 7, 9, 10, 11)):
            domains.append(('partnerships', 'Partnerships (D9)'))
        if lr in (4, 2, 3) or 'Bhratri' in t_role or (triggers & {'Mars', 'Mercury', 'Moon'} and lr in (1, 3, 4, 6)):
            domains.append(('action', 'Action (D3)'))
        if 'Putra' in t_role or 'Bhagya' in t_role or (triggers & {'Mercury', 'Moon', 'Mars'} and ph[SIGN_LORD[house_sign(lr, 5)]] in (1, 4, 5, 7, 9, 10, 11)):
            domains.append(('learning', 'Learning (D24)'))
        if (lr in (2, 7, 10) or hora_lord in ('Saturn', 'Mars')) and hora_lord != 'Mercury' and klord != 'Mercury':
            domains.append(('vehicles', 'Vehicles (D16)'))
        if lr in (6, 2, 9) or yoga in ('Vyatipata', 'Vaidhriti') or tnum in (15, 30) or 'Bhagya' in t_role or hora_lord in ('Jupiter', 'Moon'):
            domains.append(('sadhana', 'Sadhana (D20)'))
        return domains[:4]

    @staticmethod
    def rank_key(s: dict, intent: str = 'general'):
        tier_ord = {'Gold': 4, 'Good': 3, 'Caution': 2, 'Avoid': 1}[s['tier']]
        isc = s['intents'][intent]['score']
        if intent == 'sadhana_study' and s['vetoes'] and all(v in YOGA_VETO for v in s['vetoes']):
            tier_ord = 3
        return (1 if s['is_apex'] else 0, tier_ord, isc, s['v4'], s['v3'], 1 if s['is_override'] else 0, s['dur_m'])

    def evaluate_range(self, astro_data: dict, wake_end_hhmm: str = '22:30', min_dur: int = 8, intent: str = 'general', hora_mode: str = 'equal') -> dict:
        tithi_segs, karana_segs = astro_data['tithi_segs'], astro_data['karana_segs']
        nak_segs, moon_segs = astro_data['nak_segs'], astro_data['moon_segs']
        full_planets = astro_data['has_exact_planets']
        wake_min = parse_hm(wake_end_hhmm) or (22 * 60 + 30)

        days_out, all_waking, apex_list = [], [], []
        stats = {'waking': 0, 'night': 0, 'Apex': 0, 'Gold': 0, 'Good': 0, 'Caution': 0, 'Avoid': 0, 'Override': 0, 'v4_strong': 0, 'alert_days': 0}

        for dm in astro_data['days']:
            i, d, day_name = dm['day_idx'], dm['date'], dm['day_name']
            vara = VARA_NUM[day_name]
            sr, ss, next_sr, yoga = dm['sr'], dm['ss'], dm['next_sr'], dm['yoga']
            bad = [dm['rahu'], dm['yama'], dm['gulika']] + dm['durs'] + dm['varjyas']

            act_dasa = get_active_dasas(self.profile, dm['date_iso'])
            active_dasa_lords = set()
            for sys_k in ('ashtottari', 'vimsottari', 'moola'):
                if sys_k in act_dasa:
                    active_dasa_lords.update([act_dasa[sys_k]['md'], act_dasa[sys_k]['ad']])
            active_dasa_lords -= {'Rahu', 'Ketu'}

            start_idx = CHALDEAN.index(VARA_LORD[day_name])
            if hora_mode == 'mahakala':
                day_len, night_len = (ss - sr) / 12.0, (next_sr - ss) / 12.0
                hora_segs = (
                    [((CHALDEAN[(start_idx + k) % 7], f"Day H{k + 1}"), sr + k * day_len, sr + (k + 1) * day_len) for k in range(12)]
                    + [((CHALDEAN[(start_idx + 12 + k) % 7], f"Night H{k + 1}"), ss + k * night_len, ss + (k + 1) * night_len) for k in range(12)]
                )
            else:
                # JHora default 'Hora Lord': 24 equal-length Horas from Sunrise to Next Sunrise (~60 min each)
                eq_len = (next_sr - sr) / 24.0
                hora_segs = [
                    ((CHALDEAN[(start_idx + k) % 7], f"H{k + 1}"), sr + k * eq_len, sr + (k + 1) * eq_len)
                    for k in range(24)
                ]

            day_mid = (sr + ss) / 2.0
            _, mid_lons = dm['planets_fn'](day_mid, lookup_seg(moon_segs, day_mid))
            day_alerts = self.check_sensitive_transits(mid_lons, full_planets) if mid_lons else []
            seen_day_alert_keys = {(a['planet'], a['target']) for a in day_alerts}

            wake_cut = i * 1440 + wake_min
            pts = {sr, ss, next_sr, wake_cut}
            for _, s, e in dm['lagna_segs']: pts.add(s); pts.add(e)
            for _, s, e in hora_segs: pts.add(s); pts.add(e)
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
                    c_pts, c_lbl, c_v = self.score_chandra(mr)
                    ta_pts, ta_lbl, ta_v = self.score_tara(nnum)
                    ti_pts, ti_v = self.tithi_pts[tnum], self.tithi_veto.get(tnum)
                    y_pts = 0 if (yoga in YOGA_BAD or yoga in YOGA_VETO) else 2
                    y_v = yoga if yoga in YOGA_VETO else None
                    v3 = c_pts + ta_pts + ti_pts + y_pts
                    vetoes = [v for v in (c_v, ta_v, ti_v, y_v) if v]
                    if vetoes or v3 == 0: tier = 'Avoid'
                    elif v3 >= 9 and c_pts >= 2 and ta_pts == 3 and ti_pts == 2 and y_pts == 2: tier = 'Gold'
                    elif v3 >= 6: tier = 'Good'
                    else: tier = 'Caution'

                    smid = (cs + ce) / 2.0
                    kar = lookup_seg(karana_segs, smid)
                    klord = KARANA_LORD[kar]
                    hora_lord, hora_num_lbl = lookup_seg(hora_segs, smid)
                    pmap, lons = dm['planets_fn'](smid, mr)
                    v4, mp, sp, bp, kp, hp, hi, ca, jb, abh, ph = self.audit_muhurta_chart(lr, pmap, kar, hora_lord)
                    v4_tier = 'Strong' if v4 >= 8 else ('Solid' if v4 >= 5 else 'Mixed')
                    is_apex = (tier == 'Gold' and v4 >= 8)
                    is_override = (tier == 'Avoid' and len(vetoes) == 1 and v4 >= 8 and mp >= 3)
                    domains = self.compute_domains(lr, tnum, yoga, kar, hora_lord, ph)

                    v5_map = {v: self.audit_live_varga(v, lons, full_planets) for v in ('D9', 'D10', 'D2', 'D4')}
                    slot_alerts = self.check_sensitive_transits(lons, full_planets) if lons else []
                    for al in slot_alerts:
                        if not is_night and (al['planet'], al['target']) not in seen_day_alert_keys:
                            day_alerts.append(al); seen_day_alert_keys.add((al['planet'], al['target']))

                    house_occ: Dict[int, List[str]] = {}
                    p_abbr = {'Sun': 'Su', 'Moon': 'Mo', 'Mars': 'Ma', 'Mercury': 'Me', 'Jupiter': 'Ju', 'Venus': 'Ve', 'Saturn': 'Sa', 'Rahu': 'Ra', 'Ketu': 'Ke'}
                    for pl, hnum in ph.items(): house_occ.setdefault(hnum, []).append(p_abbr[pl])
                    chart_summary = " · ".join(f"H{h}:{','.join(house_occ[h])}" for h in sorted(house_occ))

                    slot_obj = {
                        'day_idx': i, 'date': d, 'date_iso': d.isoformat(),
                        'date_str': d.strftime('%b %-d, %Y') if os.name != 'nt' else d.strftime('%b %d, %Y').replace(' 0', ' '),
                        'day_name': day_name, 'start_abs': cs, 'end_abs': ce,
                        'time_str': f"{fmt_hm_local(cs, i)}–{fmt_hm_local(ce, i)}",
                        'dur_m': dur_m, 'is_night': is_night,
                        'lr': lr, 'lagna_name': RASHI_NAME[lr], 'lagna_short': RASHI_SHORT[lr], 'sav': self.sav[lr],
                        'mr': mr, 'moon_short': RASHI_SHORT[mr], 'mo_bav': self.mo_bav[mr],
                        'tnum': tnum, 'nnum': nnum,
                        'tithi_short': TITHI_SHORT[tnum], 't_role': self.tithi_roles[tnum][0],
                        'nak_full': NAK_FULL[NAK_LIST[nnum - 1]],
                        'c_pts': c_pts, 'c_lbl': c_lbl, 'ta_pts': ta_pts, 'ta_lbl': ta_lbl,
                        'ti_pts': ti_pts, 'y_pts': y_pts, 'yoga': yoga,
                        'v3': v3, 'tier': tier, 'vetoes': vetoes,
                        'kar': kar, 'klord': klord, 'hora_lord': hora_lord, 'hora_num_lbl': hora_num_lbl,
                        'hora_h': ph[hora_lord], 'hora_note': self.hora_notes[hora_lord],
                        'is_dasa_hora': hora_lord in active_dasa_lords, 'is_yk_hora': hora_lord in self.yogakarakas,
                        'v4': v4, 'v4_tier': v4_tier, 'mp': mp, 'sp': sp, 'bp': bp, 'kp': kp, 'hp': hp,
                        'v5_map': v5_map, 'alerts': slot_alerts, 'hi': hi, 'ca': ca, 'jb': jb, 'abh': abh,
                        'is_apex': is_apex, 'is_override': is_override,
                        'domains': domains, 'chart_summary': chart_summary,
                        'day_rank': None, 'period_rank': None,
                    }
                    slot_obj['intents'] = self.compute_intent_scores(slot_obj, ph, v5_map)
                    slot_obj['active_score'] = slot_obj['intents'][intent]['score']
                    slot_obj['combined'] = slot_obj['active_score']
                    slots.append(slot_obj)

                    if not is_night:
                        stats['waking'] += 1; stats[tier] += 1; all_waking.append(slot_obj)
                        if is_apex: stats['Apex'] += 1; apex_list.append(slot_obj)
                        if is_override: stats['Override'] += 1
                        if v4 >= 8: stats['v4_strong'] += 1
                    else:
                        stats['night'] += 1

            w_sorted = sorted([s for s in slots if not s['is_night']], key=lambda x: self.rank_key(x, intent), reverse=True)
            for rk_i, sl in enumerate(w_sorted, 1): sl['day_rank'] = rk_i
            if day_alerts: stats['alert_days'] += 1

            mr_sr = lookup_seg(moon_segs, sr + 1)
            mr_ev = lookup_seg(moon_segs, min(wake_cut, next_sr - 1))
            moon_hdr = f"{RASHI_NAME[mr_sr]} (BAV {self.mo_bav[mr_sr]})" if mr_sr == mr_ev else f"{RASHI_SHORT[mr_sr]}({self.mo_bav[mr_sr]}) → {RASHI_SHORT[mr_ev]}({self.mo_bav[mr_ev]})"
            t_pak, t_nm = TITHI_NAMES[dm['tithi_sr'] - 1]
            date_lbl = d.strftime('%b %-d, %Y') if os.name != 'nt' else d.strftime('%b %d, %Y').replace(' 0', ' ')

            days_out.append({
                'day_idx': i, 'date': d, 'date_iso': d.isoformat(), 'day_name': day_name,
                'full_date': f"{date_lbl} ({day_name[:3]})",
                'sr': fmt_hm_local(sr, i), 'ss': fmt_hm_local(ss, i), 'vara_lord': VARA_LORD[day_name],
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

        all_waking_sorted = sorted(all_waking, key=lambda x: self.rank_key(x, intent), reverse=True)
        for rk, sl in enumerate(all_waking_sorted, 1): sl['period_rank'] = rk
        apex_list.sort(key=lambda s: s['period_rank'])

        mid_date = astro_data['start_date'] + dt.timedelta(days=(astro_data['end_date'] - astro_data['start_date']).days // 2)
        return {
            'start_date': astro_data['start_date'], 'end_date': astro_data['end_date'],
            'backend_label': astro_data['backend_label'], 'has_exact_planets': full_planets,
            'default_intent': intent, 'period_dasas': get_active_dasas(self.profile, mid_date.isoformat()),
            'stats': stats, 'days': days_out, 'all_waking_sorted': all_waking_sorted, 'apex_list': apex_list,
        }


def render_html(result: dict, profile: dict, city: str) -> str:
    esc = html.escape
    stats = result['stats']
    sd, ed = result['start_date'], result['end_date']
    def_intent = result['default_intent']
    range_title = f"{sd.strftime('%B %Y')}" if (sd.day == 1 and sd.month == ed.month and (ed + dt.timedelta(days=1)).day == 1) else f"{sd.strftime('%b %d')}–{ed.strftime('%b %d, %Y')}"
    pd = result['period_dasas']
    vim_str = f"{pd['vimsottari']['md']} / {pd['vimsottari']['ad']}" if 'vimsottari' in pd else '—'
    ash_str = f"{pd['ashtottari']['md']} / {pd['ashtottari']['ad']}" if 'ashtottari' in pd else '—'
    moo_str = f"{pd['moola']['md']} / {pd['moola']['ad']}" if 'moola' in pd else '—'
    sud_str = f"{pd['sudasa']['md']} / {pd['sudasa']['ad']}" if 'sudasa' in pd else '—'

    intent_opts = "".join(
        f'<option value="{k}"{" selected" if k == def_intent else ""}>{esc(m["label"])} ({esc(m["varga"])})</option>'
        for k, m in INTENT_META.items()
    )

    apex_cards_html = []
    for s in result['apex_list']:
        dom_str = " · ".join(d[1] for d in s['domains'][:3])
        hi_str = " · ".join(s['hi'][:3])
        v5_str = f"D9:{s['v5_map']['D9']['lagna']}({s['v5_map']['D9']['score']}/5) · D10:{s['v5_map']['D10']['lagna']}({s['v5_map']['D10']['score']}/5) · D2:{s['v5_map']['D2']['lagna']}({s['v5_map']['D2']['score']}/5)"
        apex_cards_html.append(f"""
    <div class="apex-card" onclick="jumpToDay('{s['date_iso']}')">
      <div class="apex-top">
        <span class="apex-date">#{s['period_rank']} · {esc(s['date_str'])} ({s['day_name'][:3]})</span>
        <span class="apex-scores">{s['active_score']:.1f}/25 · V3 {s['v3']} · V4 {s['v4']}</span>
      </div>
      <div class="apex-time">{esc(s['time_str'])} <span class="muted">({s['dur_m']}m)</span> · <strong>{esc(s['lagna_name'])}</strong> <span class="sav-mini">SAV {s['sav']}</span></div>
      <div class="apex-v4">Hora: <strong>{esc(s['hora_lord'])}</strong> ({s['hora_num_lbl']}, H{s['hora_h']}) · Karana: <strong>{esc(s['kar'])}</strong> ({s['klord']})</div>
      <div class="apex-v5">Live V5: {esc(v5_str)}</div>
      <div class="apex-meta">{esc(s['tithi_short'])} ({esc(s['t_role'])}) · {esc(s['nak_full'])} ({esc(s['ta_lbl'])}) · {esc(s['yoga'])}</div>
      <div class="apex-hi">{esc(hi_str)}</div>
      <div class="apex-doms">{esc(dom_str)}</div>
    </div>""")

    top_n = min(25, len(result['all_waking_sorted']))
    lb_rows_html = []
    for s in result['all_waking_sorted'][:top_n]:
        badge = '<span class="ribbon rib-apex">🏆 APEX</span>' if s['is_apex'] else (
            '<span class="ribbon rib-ovr">⚡ OVERRIDE</span>' if s['is_override'] else f'<span class="tier-pill tier-{s["tier"].lower()}">{s["tier"]}</span>'
        )
        v5_d10, v5_d9 = s['v5_map']['D10'], s['v5_map']['D9']
        lb_rows_html.append(f"""
    <tr onclick="jumpToDay('{s['date_iso']}')" style="cursor:pointer;">
      <td><strong>#{s['period_rank']}</strong></td>
      <td><strong>{esc(s['date_str'])}</strong> ({s['day_name'][:3]})</td>
      <td><strong>{esc(s['time_str'])}</strong> <span class="muted">({s['dur_m']}m)</span></td>
      <td>{esc(s['lagna_name'])} <span class="sav-mini">SAV {s['sav']}</span></td>
      <td><strong>{esc(s['hora_lord'])}</strong> <span class="muted">(H{s['hora_h']})</span></td>
      <td>D9:{v5_d9['lagna']}({v5_d9['score']}) · D10:{v5_d10['lagna']}({v5_d10['score']})</td>
      <td>{badge}</td>
      <td><strong>{s['active_score']:.1f}/25</strong> <span class="muted">(V3:{s['v3']} · V4:{s['v4']})</span></td>
    </tr>""")

    day_blocks_html = []
    for d in result['days']:
        if d['waking_apex']: badge_hdr = f'<span class="hdr-pill pill-apex">🏆 {d["waking_apex"]} Prime Apex</span>'
        elif d['waking_gold']: badge_hdr = f'<span class="hdr-pill pill-gold">★ {d["waking_gold"]} Gold</span>'
        elif d['waking_good']: badge_hdr = f'<span class="hdr-pill pill-good">✓ {d["waking_good"]} Good</span>'
        else: badge_hdr = '<span class="hdr-pill pill-muted">No Gold/Good Waking</span>'

        alert_banner = ""
        if d['alerts']:
            al_chips = "".join(f'<span class="alert-chip">⚡ {esc(a["text"])}</span>' for a in d['alerts'])
            alert_banner = f'<div class="alert-bar"><strong>Sensitive Natal Transits (±{profile.get("sensitive_point_orb_deg", 3.0):.0f}°):</strong> {al_chips}</div>'

        rows_html = []
        for idx_in_day, s in enumerate(d['slots']):
            dom_keys = " ".join(k for k, _ in s['domains'])
            boost_keys = [k for cond, k in [(s['jb'], 'jup'), (s['abh'], 'abhijit'), (s['sav'] >= 29, 'highsav'), (bool(s['alerts']), 'transit')] if cond]
            sav_cls = "sav-super" if s['sav'] >= 33 else ("sav-high" if s['sav'] >= 29 else ("sav-mid" if s['sav'] >= 26 else "sav-low"))
            tier_cls, v4_cls = f"tier-{s['tier'].lower()}", f"v4-{s['v4_tier'].lower()}"
            hp_cls = "hp-top" if s['hp'] == 2 else ("hp-mid" if s['hp'] == 1 else "hp-low")

            ribbons = []
            if s['is_apex']: ribbons.append('<span class="ribbon rib-apex">🏆 PRIME APEX</span>')
            if s['is_override']: ribbons.append('<span class="ribbon rib-ovr">⚡ CHART OVERRIDE</span>')
            if s['day_rank'] == 1 and not s['is_night'] and s['tier'] in ('Gold', 'Good'): ribbons.append('<span class="ribbon rib-best">★ #1 TODAY</span>')
            if s['is_night']: ribbons.append('<span class="ribbon rib-night">🌙 Late Night</span>')

            veto_html = f'<div class="veto-line">Veto: {esc(", ".join(s["vetoes"]))}</div>' if s['vetoes'] else ''
            boost_badges = []
            if s['jb']: boost_badges.append('<span class="chip chip-jup">♃ Jup→Lag</span>')
            if s['abh']: boost_badges.append('<span class="chip chip-abh">☀ Abhijit Lagna</span>')
            if s['is_dasa_hora']: boost_badges.append('<span class="chip chip-dasa">⚡ Active Dasa Hora</span>')
            elif s['is_yk_hora']: boost_badges.append(f'<span class="chip chip-yk">★ {s["hora_lord"]} YK Hora</span>')

            v5_chips = []
            for vk in ('D9', 'D10', 'D2', 'D4'):
                vd = s['v5_map'][vk]
                vc = 'v5-hi' if vd['score'] >= 4 else ('v5-mid' if vd['score'] >= 2 else 'v5-lo')
                v5_chips.append(f'<span class="v5-chip {vc}" title="{esc(vd["mini"])}">{vk}:{vd["lagna"]} {vd["score"]}/5</span>')
            v5_detail = " | ".join(f"{vk}({s['v5_map'][vk]['lagna']}): {s['v5_map'][vk]['mini']}" for vk in ('D9', 'D10', 'D2', 'D4'))

            slot_alert_html = "".join(f'<div class="slot-alert">⚡ {esc(a["text"])}</div>' for a in s['alerts'])
            hi_html = f'<div class="v4-hi">+ {esc(" · ".join(s["hi"]))}</div>' if s['hi'] else ''
            ca_html = f'<div class="v4-ca">⚠ {esc(" · ".join(s["ca"]))}</div>' if s['ca'] else ''
            dom_chips = "".join(f'<span class="dom-chip dom-{k}">{esc(lbl)}</span>' for k, lbl in s['domains'])

            intent_attrs = " ".join(
                f'data-isc-{ik}="{s["intents"][ik]["score"]:.1f}" data-iwhy-{ik}="{esc(" · ".join(s["intents"][ik]["why"]))}"'
                for ik in INTENT_META
            )
            cur_i = s['intents'][def_intent]
            why_line = f'<div class="intent-why">{esc(" · ".join(cur_i["why"]))}</div>'
            rank_cell = f'<div class="rank-badge">#{s["day_rank"]} Day</div><div class="mrank-sub">Score: <strong class="isc-val">{cur_i["score"]:.1f}</strong>/25</div>' if not s['is_night'] else f'<div class="mrank-sub">Night · <strong class="isc-val">{cur_i["score"]:.1f}</strong>/25</div>'

            rows_html.append(f"""
        <tr class="slot-row {'night-row' if s['is_night'] else 'wake-row'} {tier_cls}-row"
            data-tier="{s['tier']}" data-apex="{'1' if s['is_apex'] else '0'}"
            data-override="{'1' if s['is_override'] else '0'}" data-v4tier="{s['v4_tier']}"
            data-hora="{s['hora_lord']}" data-dasa="{'1' if s['is_dasa_hora'] else '0'}" data-yk="{'1' if s['is_yk_hora'] else '0'}"
            data-domains="{dom_keys}" data-boosts="{' '.join(boost_keys)}"
            data-night="{'1' if s['is_night'] else '0'}" data-chrono="{idx_in_day}" data-dur="{s['dur_m']}"
            data-v3="{s['v3']}" data-v4="{s['v4']}" {intent_attrs}>
          <td class="col-time">
            <div class="time-main">{esc(s['time_str'])}</div>
            <div class="time-sub">{s['dur_m']} min · <strong>{esc(s['lagna_name'])}</strong> <span class="sav-badge {sav_cls}">SAV {s['sav']}</span></div>
            <div class="ribbons">{''.join(ribbons)}</div>
            {slot_alert_html}
          </td>
          <td class="col-hora">
            <div class="hora-pill {hp_cls}"><strong>{esc(s['hora_lord'])} Hora</strong> · H{s['hora_h']}</div>
            <div class="mini-bk">{esc(s['hora_num_lbl'])} · {esc(s['hora_note'])}</div>
            <div class="hk-line">Karana: <strong>{esc(s['kar'])}</strong> ({s['klord']})</div>
            <div class="boost-row">{''.join(boost_badges)}</div>
          </td>
          <td class="col-rank">
            {rank_cell}
            <div style="margin-top:4px;"><span class="tier-pill {tier_cls}">{s['tier']}</span> <span class="v4-pill {v4_cls}">V4 {s['v4']}/10</span></div>
            <div class="mini-bk">V3:{s['v3']}/10 (C{s['c_pts']}·T{s['ta_pts']}·Ti{s['ti_pts']}·Y{s['y_pts']}) · V4:M{s['mp']}S{s['sp']}B{s['bp']}K{s['kp']}H{s['hp']}</div>
            {why_line}
            {veto_html}
          </td>
          <td class="col-v4">
            <div class="v5-row">{''.join(v5_chips)}</div>
            {hi_html}{ca_html}
            <div class="panch-mini"><strong>{esc(s['tithi_short'])}</strong> ({esc(s['t_role'])}) · {esc(s['nak_full'])} ({esc(s['ta_lbl'])})</div>
            <div class="panch-mini">Moon: <strong>{s['moon_short']}</strong> ({esc(s['c_lbl'])}, BAV {s['mo_bav']}) · Yoga: <strong>{esc(s['yoga'])}</strong></div>
            <div class="chart-detail">D1 ({s['lagna_short']}): {esc(s['chart_summary'])}<br>V5: {esc(v5_detail)}</div>
          </td>
          <td class="col-dom">
            <div class="dom-wrap">{dom_chips if dom_chips else '<span class="muted">General Routine</span>'}</div>
          </td>
        </tr>""")

        yoga_cls = "y-veto" if d['yoga_status'] == 'Veto' else ("y-bad" if d['yoga_status'] == 'Bad' else "y-good")
        day_blocks_html.append(f"""
    <section class="day-card" id="day-{d['date_iso']}" data-day="{d['date_iso']}">
      <div class="day-hdr">
        <div class="day-title-row">
          <div>
            <h3>{esc(d['full_date'])} <span class="vara-tag">Vara: {d['vara_lord']}</span></h3>
            <div class="day-sub">
              ☀ {d['sr']} – {d['ss']} · Moon: <strong>{esc(d['moon_hdr'])}</strong> ·
              Sunrise: {esc(d['sunrise_tithi'])} · {esc(d['sunrise_nak'])} ·
              Yoga: <span class="{yoga_cls}">{esc(d['yoga'])}</span>
            </div>
          </div>
          <div class="hdr-badges">{badge_hdr}</div>
        </div>
        {alert_banner}
        <div class="excl-bar">
          <span><strong>Exclusions:</strong></span>
          <span>Rahu {esc(d['rahu'])}</span><span>Yama {esc(d['yama'])}</span>
          <span>Gulika {esc(d['gulika'])}</span><span>Dur {esc(d['durs'])}</span><span>Varjya {esc(d['varjya'])}</span>
        </div>
      </div>
      <div class="tbl-wrap">
        <table class="slot-tbl">
          <thead>
            <tr><th>Time &amp; Rising Lagna</th><th>Exact Hora &amp; Karana</th><th>Intent Score &amp; V3 / V4</th><th>V5 Live Vargas &amp; Chart Audit</th><th>16-Varga Domain Fit</th></tr>
          </thead>
          <tbody>
            {''.join(rows_html) if rows_html else '<tr><td colspan="5" class="empty-msg">No Panchaka Rahita windows ≥ 8 min today.</td></tr>'}
          </tbody>
        </table>
      </div>
    </section>""")

    apex_section = f"""
  <section class="apex-panel">
    <h2>🏆 Prime Apex Hora Windows — {esc(range_title)} ({stats['Apex']} Waking Slots · V3 Gold 10/10 + V4 Strong 8–10/10)</h2>
    <div class="apex-grid">{''.join(apex_cards_html)}</div>
  </section>""" if apex_cards_html else ""

    intent_meta_json = json.dumps(INTENT_META)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(range_title)} Personal Muhurta Calendar V5 (Live Vargas + Intent Engine) — {esc(city)}</title>
<style>
  :root {{ --bg:#0f172a; --card:#1e293b; --card2:#162032; --border:#334155; --text:#f1f5f9; --muted:#94a3b8;
    --gold:#f59e0b; --gold-bg:rgba(245,158,11,.15); --good:#10b981; --good-bg:rgba(16,185,129,.14);
    --caut:#38bdf8; --caut-bg:rgba(56,189,248,.13); --avoid:#f43f5e; --avoid-bg:rgba(244,63,94,.13);
    --apex:#fde047; --ovr:#c084fc; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif; background:var(--bg); color:var(--text); line-height:1.45; }}
  .wrap {{ max-width:1440px; margin:0 auto; padding:20px 16px 60px; }}
  header.hero {{ background:linear-gradient(135deg,#1e1b4b 0%,#0f172a 55%,#132a2e 100%); border:1px solid #334155; border-radius:16px; padding:22px 24px; margin-bottom:16px; }}
  .hero h1 {{ margin:0 0 6px; font-size:1.52rem; }} .hero-sub {{ color:var(--muted); font-size:.88rem; margin-bottom:14px; }}
  .profile-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(260px,1fr)); gap:10px; }}
  .prof-box {{ background:rgba(15,23,42,.65); border:1px solid #334155; border-radius:10px; padding:10px 12px; font-size:.82rem; }}
  .prof-lbl {{ font-size:.7rem; text-transform:uppercase; letter-spacing:.06em; color:#38bdf8; font-weight:700; margin-bottom:3px; }}
  .intent-bar {{ background:linear-gradient(90deg,rgba(99,102,241,.2),rgba(16,185,129,.12)); border:1px solid rgba(129,140,248,.5); border-radius:12px; padding:12px 16px; margin-bottom:16px; display:flex; flex-wrap:wrap; align-items:center; gap:12px; }}
  .intent-bar label {{ font-weight:800; font-size:.88rem; color:#e0e7ff; }}
  .intent-bar select {{ background:#0f172a; color:#f8fafc; border:1px solid #818cf8; border-radius:8px; padding:7px 12px; font-size:.86rem; font-weight:700; }}
  .intent-desc {{ font-size:.8rem; color:#cbd5e1; }}
  .stats-row {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(125px,1fr)); gap:10px; margin-bottom:16px; }}
  .stat-card {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:11px 12px; text-align:center; cursor:pointer; }}
  .stat-card:hover {{ border-color:#64748b; }} .stat-num {{ font-size:1.4rem; font-weight:800; }}
  .stat-lbl {{ font-size:.72rem; color:var(--muted); text-transform:uppercase; }}
  .c-apex {{ color:var(--apex); }} .c-gold {{ color:var(--gold); }} .c-good {{ color:var(--good); }}
  .c-caut {{ color:var(--caut); }} .c-avoid {{ color:var(--avoid); }} .c-ovr {{ color:var(--ovr); }}
  .apex-panel {{ background:linear-gradient(135deg,rgba(245,158,11,.12),rgba(16,185,129,.08)); border:1px solid rgba(250,204,21,.45); border-radius:14px; padding:16px 18px; margin-bottom:16px; }}
  .apex-panel h2 {{ margin:0 0 10px; font-size:1.02rem; color:var(--apex); }}
  .apex-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(300px,1fr)); gap:12px; }}
  .apex-card {{ background:rgba(15,23,42,.82); border:1px solid rgba(250,204,21,.35); border-radius:11px; padding:12px 14px; cursor:pointer; }}
  .apex-top {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:4px; gap:6px; }}
  .apex-date {{ font-weight:700; color:#fef08a; font-size:.88rem; }}
  .apex-scores {{ font-size:.74rem; font-weight:700; background:rgba(250,204,21,.18); color:#fde047; padding:2px 8px; border-radius:999px; }}
  .apex-time {{ font-size:.92rem; margin-bottom:4px; }} .apex-meta,.apex-v4 {{ font-size:.79rem; color:#cbd5e1; margin-bottom:3px; }}
  .apex-v5 {{ font-size:.76rem; color:#c7d2fe; margin-bottom:3px; font-weight:600; }}
  .apex-hi {{ font-size:.77rem; color:#6ee7b7; margin-top:4px; }} .apex-doms {{ font-size:.73rem; color:#93c5fd; margin-top:4px; font-weight:600; }}
  details.lb-drawer {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:12px 16px; margin-bottom:16px; }}
  details.lb-drawer summary {{ cursor:pointer; font-weight:700; font-size:.92rem; }}
  table.lb-tbl {{ width:100%; border-collapse:collapse; margin-top:10px; font-size:.8rem; }}
  table.lb-tbl th {{ text-align:left; font-size:.69rem; text-transform:uppercase; color:var(--muted); padding:6px 8px; border-bottom:1px solid var(--border); }}
  table.lb-tbl td {{ padding:7px 8px; border-bottom:1px solid rgba(51,65,85,.5); }}
  .controls {{ position:sticky; top:0; z-index:20; background:rgba(15,23,42,.96); border:1px solid var(--border); border-radius:12px; padding:11px 14px; margin-bottom:18px; display:flex; flex-wrap:wrap; gap:9px; align-items:center; }}
  .ctrl-group {{ display:flex; align-items:center; gap:5px; font-size:.8rem; }}
  .ctrl-group label {{ color:var(--muted); font-weight:600; font-size:.72rem; text-transform:uppercase; }}
  select, button.btn {{ background:#1e293b; color:var(--text); border:1px solid #475569; border-radius:8px; padding:6px 9px; font-size:.8rem; cursor:pointer; }}
  button.btn.active {{ background:#312e81; border-color:#818cf8; color:#e0e7ff; }}
  .vis-count {{ margin-left:auto; font-size:.78rem; color:var(--muted); font-weight:600; }}
  .day-card {{ background:var(--card); border:1px solid var(--border); border-radius:14px; margin-bottom:16px; overflow:hidden; }}
  .day-hdr {{ background:var(--card2); padding:12px 16px; border-bottom:1px solid var(--border); }}
  .day-title-row {{ display:flex; justify-content:space-between; align-items:flex-start; gap:12px; flex-wrap:wrap; }}
  .day-hdr h3 {{ margin:0 0 4px; font-size:1.05rem; }} .vara-tag {{ font-size:.74rem; background:#334155; color:#cbd5e1; padding:2px 7px; border-radius:6px; margin-left:6px; }}
  .day-sub {{ font-size:.8rem; color:var(--muted); }}
  .alert-bar {{ margin-top:7px; padding:6px 10px; border-radius:8px; background:rgba(245,158,11,.12); border:1px solid rgba(251,191,36,.35); font-size:.75rem; color:#fde68a; display:flex; flex-wrap:wrap; gap:8px; align-items:center; }}
  .alert-chip {{ background:rgba(15,23,42,.7); padding:2px 7px; border-radius:5px; font-weight:700; color:#fef08a; }}
  .excl-bar {{ margin-top:8px; padding-top:7px; border-top:1px dashed #334155; display:flex; flex-wrap:wrap; gap:12px; font-size:.74rem; color:#94a3b8; }}
  .y-good {{ color:#34d399; font-weight:600; }} .y-bad {{ color:#fbbf24; font-weight:600; }} .y-veto {{ color:#fb7185; font-weight:700; }}
  .hdr-pill {{ display:inline-block; padding:3px 10px; border-radius:999px; font-size:.75rem; font-weight:700; }}
  .pill-apex {{ background:rgba(250,204,21,.2); color:#fde047; border:1px solid rgba(250,204,21,.5); }}
  .pill-gold {{ background:var(--gold-bg); color:var(--gold); border:1px solid rgba(245,158,11,.45); }}
  .pill-good {{ background:var(--good-bg); color:var(--good); border:1px solid rgba(16,185,129,.4); }}
  .pill-muted {{ background:#334155; color:#94a3b8; }}
  .tbl-wrap {{ overflow-x:auto; }} table.slot-tbl {{ width:100%; border-collapse:collapse; font-size:.82rem; }}
  table.slot-tbl th {{ text-align:left; font-size:.7rem; text-transform:uppercase; color:var(--muted); background:rgba(15,23,42,.5); padding:8px 11px; border-bottom:1px solid var(--border); }}
  table.slot-tbl td {{ padding:10px 11px; border-bottom:1px solid rgba(51,65,85,.6); vertical-align:top; }}
  .tier-gold-row {{ background:rgba(245,158,11,.06); }} .tier-avoid-row {{ background:rgba(244,63,94,.035); }}
  .night-row {{ display:none; opacity:.88; }} body.show-night .night-row {{ display:table-row; }}
  .time-main {{ font-weight:700; font-size:.9rem; color:#f8fafc; }} .time-sub {{ font-size:.77rem; color:#cbd5e1; margin-top:2px; }}
  .slot-alert {{ margin-top:4px; font-size:.7rem; color:#fde047; font-weight:700; }}
  .sav-badge,.sav-mini {{ display:inline-block; padding:1px 6px; border-radius:5px; font-size:.69rem; font-weight:700; margin-left:3px; }}
  .sav-super {{ background:rgba(16,185,129,.25); color:#6ee7b7; border:1px solid rgba(16,185,129,.5); }}
  .sav-high {{ background:rgba(56,189,248,.2); color:#7dd3fc; border:1px solid rgba(56,189,248,.4); }}
  .sav-mid {{ background:#334155; color:#cbd5e1; }} .sav-low {{ background:rgba(244,63,94,.16); color:#fda4af; }}
  .ribbons {{ margin-top:5px; display:flex; flex-wrap:wrap; gap:4px; }}
  .ribbon {{ font-size:.66rem; font-weight:800; padding:2px 6px; border-radius:5px; }}
  .rib-apex {{ background:linear-gradient(90deg,#f59e0b,#eab308); color:#0f172a; }}
  .rib-ovr {{ background:rgba(192,132,252,.22); color:#e9d5ff; border:1px solid rgba(192,132,252,.5); }}
  .rib-best {{ background:rgba(16,185,129,.22); color:#6ee7b7; border:1px solid rgba(16,185,129,.5); }}
  .rib-night {{ background:#334155; color:#cbd5e1; }}
  .hora-pill {{ display:inline-block; padding:2px 8px; border-radius:6px; font-size:.77rem; }}
  .hp-top {{ background:rgba(16,185,129,.2); color:#6ee7b7; border:1px solid rgba(16,185,129,.45); }}
  .hp-mid {{ background:rgba(99,102,241,.2); color:#c7d2fe; border:1px solid rgba(99,102,241,.4); }}
  .hp-low {{ background:rgba(148,163,184,.14); color:#cbd5e1; border:1px solid #475569; }}
  .rank-badge {{ display:inline-block; background:#312e81; color:#e0e7ff; border:1px solid #6366f1; padding:1px 7px; border-radius:6px; font-size:.72rem; font-weight:800; }}
  .mrank-sub {{ font-size:.76rem; color:#e2e8f0; margin-top:2px; }} .intent-why {{ font-size:.7rem; color:#93c5fd; margin-top:3px; }}
  .tier-pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:.71rem; font-weight:800; text-transform:uppercase; }}
  .tier-gold {{ background:var(--gold-bg); color:var(--gold); border:1px solid rgba(245,158,11,.5); }}
  .tier-good {{ background:var(--good-bg); color:var(--good); border:1px solid rgba(16,185,129,.45); }}
  .tier-caution {{ background:var(--caut-bg); color:var(--caut); border:1px solid rgba(56,189,248,.4); }}
  .tier-avoid {{ background:var(--avoid-bg); color:var(--avoid); border:1px solid rgba(244,63,94,.45); }}
  .mini-bk {{ font-size:.7rem; color:var(--muted); margin-top:2px; }} .veto-line {{ margin-top:4px; font-size:.72rem; color:#fda4af; font-weight:600; }}
  .v4-pill {{ display:inline-block; padding:2px 7px; border-radius:6px; font-size:.71rem; font-weight:800; }}
  .v4-strong {{ background:rgba(16,185,129,.22); color:#6ee7b7; border:1px solid rgba(16,185,129,.5); }}
  .v4-solid {{ background:rgba(99,102,241,.22); color:#c7d2fe; border:1px solid rgba(99,102,241,.45); }}
  .v4-mixed {{ background:rgba(148,163,184,.16); color:#cbd5e1; border:1px solid #475569; }}
  .v5-row {{ display:flex; flex-wrap:wrap; gap:4px; margin-bottom:4px; }}
  .v5-chip {{ font-size:.68rem; font-weight:700; padding:1px 6px; border-radius:5px; }}
  .v5-hi {{ background:rgba(16,185,129,.22); color:#6ee7b7; border:1px solid rgba(16,185,129,.45); }}
  .v5-mid {{ background:rgba(99,102,241,.2); color:#c7d2fe; border:1px solid rgba(99,102,241,.4); }}
  .v5-lo {{ background:rgba(244,63,94,.16); color:#fda4af; border:1px solid rgba(244,63,94,.35); }}
  .hk-line {{ font-size:.76rem; color:#e2e8f0; margin-top:3px; }} .boost-row {{ display:flex; flex-wrap:wrap; gap:4px; margin-top:4px; }}
  .chip {{ font-size:.67rem; font-weight:700; padding:1px 6px; border-radius:5px; }}
  .chip-jup {{ background:rgba(250,204,21,.16); color:#fde047; }} .chip-abh {{ background:rgba(251,146,60,.2); color:#fdba74; }}
  .chip-dasa {{ background:rgba(168,85,247,.22); color:#e9d5ff; }} .chip-yk {{ background:rgba(45,212,191,.18); color:#5eead4; }}
  .v4-hi {{ font-size:.75rem; color:#6ee7b7; margin-bottom:2px; }} .v4-ca {{ font-size:.74rem; color:#fca5a5; margin-bottom:3px; }}
  .panch-mini {{ font-size:.76rem; color:#cbd5e1; margin-top:2px; }}
  .chart-detail {{ display:none; font-size:.69rem; color:#94a3b8; margin-top:4px; padding-top:4px; border-top:1px dotted #334155; font-family:ui-monospace,Menlo,monospace; }}
  body.show-charts .chart-detail {{ display:block; }}
  .dom-wrap {{ display:flex; flex-wrap:wrap; gap:4px; }}
  .dom-chip {{ font-size:.69rem; font-weight:700; padding:2px 7px; border-radius:6px; background:#334155; color:#e2e8f0; }}
  .dom-career {{ background:rgba(99,102,241,.25); color:#c7d2fe; }} .dom-wealth {{ background:rgba(245,158,11,.22); color:#fde68a; }}
  .dom-property {{ background:rgba(16,185,129,.22); color:#a7f3d0; }} .dom-partnerships {{ background:rgba(236,72,153,.22); color:#fbcfe8; }}
  .dom-action {{ background:rgba(249,115,22,.22); color:#fed7aa; }} .dom-learning {{ background:rgba(56,189,248,.22); color:#bae6fd; }}
  .dom-vehicles {{ background:rgba(148,163,184,.25); color:#f1f5f9; }} .dom-sadhana {{ background:rgba(168,85,247,.22); color:#e9d5ff; }}
  .muted {{ color:var(--muted); }} .empty-msg {{ text-align:center; color:var(--muted); padding:16px; }}
</style>
</head>
<body>
<div class="wrap">
  <header class="hero">
    <h1>{esc(range_title)} Personal Muhurta Calendar — V5 Live Vargas &amp; Intent Engine ({esc(city)})</h1>
    <div class="hero-sub">Engine: <strong>{esc(result['backend_label'])}</strong> · Verified JHora Varga Formulas: D2 (Uma Shambhu) · D4 · D9 · D10 (5–8) + Sensitive Natal Transit Alerts.</div>
    <div class="profile-grid">
      <div class="prof-box"><div class="prof-lbl">Natal Anchor &amp; Sensitive Points</div><strong>Kanya Lagna</strong> (20°30' Vi) · <strong>Simha Moon</strong> (14°01' Le)<br>BB: <strong>5°02' Cn</strong> · SL: <strong>9°00' Li</strong> · VL: <strong>20°30' Aq</strong> · IL: <strong>14°01' Cp</strong></div>
      <div class="prof-box"><div class="prof-lbl">Ashtakavarga Peak Signs (SAV / 337)</div>Peak: <strong>Ge 44 · Cn 33 · Vi 30 · Aq 29</strong><br>Good: Ta 28, Sc/Cp 27, Ar 26 · Low: Le/Li/Sg 24, <strong>Pi 21</strong></div>
      <div class="prof-box"><div class="prof-lbl">Natal Divisional Lagnas (V5 Resonance)</div><strong>D9 / D10 / D3:</strong> Karka (Cn) · <strong>D2 (US):</strong> Kumbha (Aq)<br><strong>D4 / D24:</strong> Meena (Pi) · <strong>D16:</strong> Vrishabha (Ta)</div>
      <div class="prof-box"><div class="prof-lbl">Active Dasas ({esc(range_title)})</div>Vimsottari: <strong>{esc(vim_str)}</strong> · Ashtottari: <strong>{esc(ash_str)}</strong><br>Moola: <strong>{esc(moo_str)}</strong> · Sudasa: <strong>{esc(sud_str)}</strong></div>
    </div>
  </header>
  <section class="intent-bar">
    <label for="fIntent">🎯 What are you doing today?</label>
    <select id="fIntent" onchange="applyIntent()">{intent_opts}</select>
    <span class="intent-desc" id="intentDesc">{esc(INTENT_META[def_intent]['tattva'])} — {esc(INTENT_META[def_intent]['desc'])}</span>
  </section>
  <section class="stats-row">
    <div class="stat-card" onclick="quickFilter('APEX')"><div class="stat-num c-apex">{stats['Apex']}</div><div class="stat-lbl">🏆 Prime Apex</div></div>
    <div class="stat-card" onclick="quickFilter('Gold')"><div class="stat-num c-gold">{stats['Gold']}</div><div class="stat-lbl">Gold Hora</div></div>
    <div class="stat-card" onclick="quickFilter('Good')"><div class="stat-num c-good">{stats['Good']}</div><div class="stat-lbl">Good Hora</div></div>
    <div class="stat-card" onclick="quickFilter('Caution')"><div class="stat-num c-caut">{stats['Caution']}</div><div class="stat-lbl">Caution</div></div>
    <div class="stat-card" onclick="quickFilter('Avoid')"><div class="stat-num c-avoid">{stats['Avoid']}</div><div class="stat-lbl">Avoid</div></div>
    <div class="stat-card" onclick="quickFilter('OVERRIDE')"><div class="stat-num c-ovr">{stats['Override']}</div><div class="stat-lbl">⚡ Overrides</div></div>
    <div class="stat-card" onclick="quickBoost('transit')"><div class="stat-num c-apex">{stats['alert_days']}</div><div class="stat-lbl">⚡ Transit Alert Days</div></div>
    <div class="stat-card" onclick="quickFilter('ALL')"><div class="stat-num">{stats['waking']}</div><div class="stat-lbl">Waking (+{stats['night']} Nt)</div></div>
  </section>
  {apex_section}
  <details class="lb-drawer">
    <summary>🏅 Top {top_n} Ranked Waking Hora Windows — {esc(range_title)} ({esc(INTENT_META[def_intent]['label'])})</summary>
    <div class="tbl-wrap"><table class="lb-tbl"><thead><tr><th>Rank</th><th>Date</th><th>Time</th><th>Rising Lagna</th><th>Hora</th><th>Live V5 (D9·D10)</th><th>Tier</th><th>Total (/25)</th></tr></thead><tbody>{''.join(lb_rows_html)}</tbody></table></div>
  </details>
  <div class="controls">
    <div class="ctrl-group"><label for="fTier">Tier</label><select id="fTier" onchange="applyFilters()"><option value="ALL">All Tiers</option><option value="APEX">🏆 Prime Apex</option><option value="Gold">Gold</option><option value="GOLD_GOOD">Gold + Good</option><option value="Good">Good</option><option value="Caution">Caution</option><option value="Avoid">Avoid</option><option value="OVERRIDE">⚡ Overrides</option></select></div>
    <div class="ctrl-group"><label for="fHora">Hora</label><select id="fHora" onchange="applyFilters()"><option value="ALL">All 7 Horas</option><option value="DASA">⚡ Active Dasa</option><option value="YK">★ Yogakaraka</option><option value="Mars">Mars</option><option value="Saturn">Saturn</option><option value="Mercury">Mercury</option><option value="Venus">Venus</option><option value="Sun">Sun</option><option value="Moon">Moon</option><option value="Jupiter">Jupiter</option></select></div>
    <div class="ctrl-group"><label for="fV4">V4</label><select id="fV4" onchange="applyFilters()"><option value="ALL">All Charts</option><option value="Strong">Strong (8–10)</option><option value="Solid">Solid (5–7)</option><option value="Mixed">Mixed (0–4)</option></select></div>
    <div class="ctrl-group"><label for="fDom">Domain</label><select id="fDom" onchange="applyFilters()"><option value="ALL">All Domains</option><option value="career">Career (D10)</option><option value="wealth">Wealth (D2)</option><option value="property">Property (D4)</option><option value="partnerships">Partnerships (D9)</option><option value="action">Action (D3)</option><option value="learning">Learning (D24)</option><option value="vehicles">Vehicles (D16)</option><option value="sadhana">Sadhana (D20)</option></select></div>
    <div class="ctrl-group"><label for="fBoost">Booster</label><select id="fBoost" onchange="applyFilters()"><option value="ALL">Any</option><option value="jup">♃ Jup→Lag</option><option value="abhijit">☀ Abhijit</option><option value="highsav">SAV ≥ 29</option><option value="transit">⚡ Sensitive Transit</option></select></div>
    <div class="ctrl-group"><label for="fSort">Order</label><select id="fSort" onchange="applySort()"><option value="chrono">Chronological</option><option value="rank">Best Ranked First</option></select></div>
    <button class="btn" id="btnNight" onclick="toggleNight()">🌙 Late Night</button>
    <button class="btn" id="btnCharts" onclick="toggleCharts()">🗺 D1 &amp; V5 Charts</button>
    <button class="btn" onclick="resetFilters()">↺ Reset</button>
    <button class="btn" onclick="window.print()">🖨 Print</button>
    <div class="vis-count" id="visCount"></div>
  </div>
  <main>{''.join(day_blocks_html)}</main>
</div>
<script>
const INTENT_META = {intent_meta_json};
function getIntentScore(row, intent) {{ return parseFloat(row.getAttribute('data-isc-' + intent) || '0'); }}
function applyIntent() {{
  const intent = document.getElementById('fIntent').value;
  const meta = INTENT_META[intent];
  document.getElementById('intentDesc').textContent = meta.tattva + ' — ' + meta.desc;
  const tierOrd = {{ Gold:4, Good:3, Caution:2, Avoid:1 }};
  document.querySelectorAll('.day-card').forEach(card => {{
    const rows = Array.from(card.querySelectorAll('.slot-row'));
    const wakes = rows.filter(r => r.dataset.night !== '1');
    wakes.sort((a, b) => {{
      const ta = tierOrd[a.dataset.tier] || 0, tb = tierOrd[b.dataset.tier] || 0;
      if (intent !== 'sadhana_study' && ta !== tb) return tb - ta;
      const sa = getIntentScore(a, intent), sb = getIntentScore(b, intent);
      if (sb !== sa) return sb - sa;
      return Number(b.dataset.dur) - Number(a.dataset.dur);
    }});
    wakes.forEach((r, idx) => {{
      r.dataset.curRank = idx + 1;
      const rb = r.querySelector('.rank-badge');
      if (rb) rb.textContent = '#' + (idx + 1) + ' Day';
    }});
    rows.forEach(r => {{
      const iv = r.querySelector('.isc-val'); if (iv) iv.textContent = getIntentScore(r, intent).toFixed(1);
      const iw = r.querySelector('.intent-why'); if (iw) iw.textContent = r.getAttribute('data-iwhy-' + intent) || '';
    }});
  }});
  applySort();
}}
function applySort() {{
  const mode = document.getElementById('fSort').value, intent = document.getElementById('fIntent').value;
  document.querySelectorAll('.day-card tbody').forEach(tb => {{
    const rs = Array.from(tb.querySelectorAll('.slot-row'));
    rs.sort((a, b) => {{
      if (mode === 'rank') {{
        const na = a.dataset.night === '1' ? 1 : 0, nb = b.dataset.night === '1' ? 1 : 0;
        if (na !== nb) return na - nb;
        return na === 0 ? Number(a.dataset.curRank || 999) - Number(b.dataset.curRank || 999) : getIntentScore(b, intent) - getIntentScore(a, intent);
      }}
      return Number(a.dataset.chrono) - Number(b.dataset.chrono);
    }});
    rs.forEach(r => tb.appendChild(r));
  }});
}}
function applyFilters() {{
  const t=document.getElementById('fTier').value, h=document.getElementById('fHora').value, v=document.getElementById('fV4').value, d=document.getElementById('fDom').value, b=document.getElementById('fBoost').value, sn=document.body.classList.contains('show-night');
  let vs=0, vd=0;
  document.querySelectorAll('.day-card').forEach(c => {{
    let dh=false;
    c.querySelectorAll('.slot-row').forEach(r => {{
      let ok = !(r.dataset.night==='1' && !sn);
      if (ok && t!=='ALL') {{ if(t==='APEX')ok=r.dataset.apex==='1'; else if(t==='OVERRIDE')ok=r.dataset.override==='1'; else if(t==='GOLD_GOOD')ok=(r.dataset.tier==='Gold'||r.dataset.tier==='Good'); else ok=r.dataset.tier===t; }}
      if (ok && h!=='ALL') {{ if(h==='DASA')ok=r.dataset.dasa==='1'; else if(h==='YK')ok=r.dataset.yk==='1'; else ok=r.dataset.hora===h; }}
      if (ok && v!=='ALL') ok = r.dataset.v4tier===v;
      if (ok && d!=='ALL') ok = r.dataset.domains.split(' ').includes(d);
      if (ok && b!=='ALL') ok = r.dataset.boosts.split(' ').includes(b);
      r.style.display = ok ? 'table-row' : 'none';
      if (ok) {{ dh=true; vs++; }}
    }});
    c.style.display = dh ? 'block' : 'none';
    if (dh) vd++;
  }});
  document.getElementById('visCount').textContent = `Showing ${{vs}} slots across ${{vd}} days`;
}}
function quickFilter(v) {{ document.getElementById('fTier').value=v; document.getElementById('fHora').value='ALL'; document.getElementById('fV4').value='ALL'; document.getElementById('fDom').value='ALL'; document.getElementById('fBoost').value='ALL'; applyFilters(); }}
function quickBoost(v) {{ document.getElementById('fTier').value='ALL'; document.getElementById('fHora').value='ALL'; document.getElementById('fV4').value='ALL'; document.getElementById('fDom').value='ALL'; document.getElementById('fBoost').value=v; applyFilters(); }}
function toggleNight() {{ document.body.classList.toggle('show-night'); document.getElementById('btnNight').classList.toggle('active'); applyFilters(); }}
function toggleCharts() {{ document.body.classList.toggle('show-charts'); document.getElementById('btnCharts').classList.toggle('active'); }}
function resetFilters() {{ document.getElementById('fTier').value='ALL'; document.getElementById('fHora').value='ALL'; document.getElementById('fV4').value='ALL'; document.getElementById('fDom').value='ALL'; document.getElementById('fBoost').value='ALL'; document.getElementById('fSort').value='chrono'; applySort(); if(document.body.classList.contains('show-night')) toggleNight(); applyFilters(); }}
function jumpToDay(iso) {{ resetFilters(); const el=document.getElementById('day-'+iso); if(el) el.scrollIntoView({{behavior:'smooth',block:'start'}}); }}
applyIntent(); applyFilters();
</script>
</body>
</html>"""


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
    sd, intent = result['start_date'], result['default_intent']
    tz_delta = dt.timedelta(hours=tz_offset_hours)
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')

    selected = []
    for d in result['days']:
        w_slots = [s for s in d['slots'] if not s['is_night']]
        has_gold = any(s['tier'] == 'Gold' for s in w_slots)
        for s in w_slots:
            keep = (
                s['is_apex'] if ics_filter == 'apex' else
                (s['tier'] == 'Gold') if ics_filter == 'gold' else
                (s['tier'] in ('Gold', 'Good')) if ics_filter == 'gold_good' else
                (s['is_apex'] or s['tier'] == 'Gold' or (not has_gold and s['tier'] == 'Good' and s['day_rank'] == 1))
            )
            if keep: selected.append(s)

    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Personal Muhurta Engine V5//Pushya Paksha//EN",
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        f"X-WR-CALNAME:Muhurta V5 ({INTENT_META[intent]['short']} · {sd.strftime('%b %Y')})",
        f"X-WR-TIMEZONE:{tz_name}",
    ]

    for s in selected:
        start_local = dt.datetime(sd.year, sd.month, sd.day) + dt.timedelta(minutes=round(s['start_abs']))
        end_local = dt.datetime(sd.year, sd.month, sd.day) + dt.timedelta(minutes=round(s['end_abs']))
        start_utc = (start_local - tz_delta).strftime('%Y%m%dT%H%M%SZ')
        end_utc = (end_local - tz_delta).strftime('%Y%m%dT%H%M%SZ')

        prefix = "🏆 APEX" if s['is_apex'] else ("★ GOLD" if s['tier'] == 'Gold' else "✓ #1 GOOD")
        top_doms = "/".join(lbl.split(' ')[0] for _, lbl in s['domains'][:2]) or "General"
        summary = f"{prefix} #{s['period_rank']} · {s['lagna_short']}(SAV {s['sav']}) · {s['hora_lord']} Hora [{s['active_score']:.1f}/25] — {top_doms}"

        v5_line = " | ".join(f"{vk}:{s['v5_map'][vk]['lagna']}({s['v5_map'][vk]['score']}/5)" for vk in ('D9', 'D10', 'D2', 'D4'))
        desc_parts = [
            f"Intent ({INTENT_META[intent]['label']}): {s['active_score']:.1f}/25 (V3 {s['v3']}/10 {s['tier']} | V4 {s['v4']}/10 {s['v4_tier']})",
            f"Live V5 Vargas: {v5_line}",
            f"Rank: #{s['day_rank']} Today | #{s['period_rank']} Period",
            f"Rising Lagna: {s['lagna_name']} (SAV {s['sav']})",
            f"Hora: {s['hora_lord']} ({s['hora_num_lbl']}, H{s['hora_h']} · {s['hora_note']}) | Karana: {s['kar']} ({s['klord']})",
            f"Panchanga: {s['tithi_short']} ({s['t_role']}) | {s['nak_full']} ({s['ta_lbl']}) | Yoga: {s['yoga']} | Moon: {s['moon_short']} ({s['c_lbl']}, BAV {s['mo_bav']})",
        ]
        if s['intents'][intent]['why']: desc_parts.append(f"Intent Adjustments: {' · '.join(s['intents'][intent]['why'])}")
        if s['alerts']: desc_parts.append(f"Sensitive Transits: {' · '.join(a['text'] for a in s['alerts'])}")
        if s['hi']: desc_parts.append(f"Highlights: {' · '.join(s['hi'])}")
        if s['ca']: desc_parts.append(f"Watch: {' · '.join(s['ca'])}")
        desc_parts.append(f"Live D1 ({s['lagna_short']}): {s['chart_summary']}")

        uid = f"muhurta-v5-{s['date_iso']}-{int(round(s['start_abs']))}-{s['lagna_short']}@personal-panchanga"
        lines.extend([
            "BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{stamp}", f"DTSTART:{start_utc}", f"DTEND:{end_utc}",
            _ics_fold(f"SUMMARY:{_ics_escape(summary)}"),
            _ics_fold(f"DESCRIPTION:{_ics_escape(chr(10).join(desc_parts))}"),
            "END:VEVENT",
        ])

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n", len(selected)


def run_self_test(profile: dict) -> bool:
    key_map = {
        'Lagna': 'Lagna', 'Sun': 'Sun - AK', 'Moon': 'Moon', 'Mars': 'Mars - PiK',
        'Mercury': 'Mercury - AmK/DK', 'Jupiter': 'Jupiter - BK', 'Venus': 'Venus - PK',
        'Saturn': 'Saturn - MK', 'Rahu': 'Rahu - GK', 'Ketu': 'Ketu'
    }
    lons = {p: profile['sensitive_points'][k]['lon'] for p, k in key_map.items()}
    methods = profile.get('varga_methods', {})
    all_ok = True
    print("=== V5 Divisional Chart Self-Test vs natal_profile.json ===")
    for varga in ('D2', 'D4', 'D9', 'D10'):
        hits = 0
        for p, lon in lons.items():
            got = RASHI_SHORT[calc_varga_rashi(lon, varga, methods)]
            exp = profile['vargas_16'][varga][p]
            if got == exp: hits += 1
            else: all_ok = False; print(f"  FAIL {varga} {p}: got {got}, expected {exp}")
        print(f"  {varga:3s} ({methods.get(varga, 'PARASHARA'):11s}): {hits}/10 exact matches")

    scorer = MuhurtaScorerV5(profile)
    full_v5 = {v: scorer.audit_live_varga(v, lons, full_planets=True) for v in ('D9', 'D10', 'D2', 'D4')}
    print("  Full 9-planet V5 audit:", {k: f"{v['lagna']} {v['score']}/5 ({','.join(v['notes'])})" for k, v in full_v5.items()})
    test_lons = dict(lons); test_lons['Jupiter'] = 95.5
    alerts = scorer.check_sensitive_transits(test_lons, full_planets=True)
    print("  Sensitive transit alert check:", [a['text'] for a in alerts])
    return all_ok


def verify_against_jhora(tsv_path: str, profile: dict, ayanamsa: str = 'TRUE_PUSHYA') -> None:
    jhora_data = JHoraTSVBackend(tsv_path).build_range()
    loc = profile['default_location']
    swe_data = SwissEphBackend(loc['lat'], loc['lon'], loc['tz_offset_hours'], ayanamsa).build_range(
        jhora_data['start_date'], jhora_data['end_date']
    )
    sr_diffs, ti_diffs, nk_diffs = [], [], []
    yoga_mismatches = 0
    for jd_day, sw_day in zip(jhora_data['days'], swe_data['days']):
        sr_diffs.append(abs(sw_day['sr'] - jd_day['sr']))
        ti_diffs.append(abs(sw_day['tithi_sr_end'] - jd_day['tithi_sr_end']))
        nk_diffs.append(abs(sw_day['nak_sr_end'] - jd_day['nak_sr_end']))
        if sw_day['yoga'] != jd_day['yoga']: yoga_mismatches += 1
    print(f"Verified {len(jhora_data['days'])} days ({jhora_data['start_date']} to {jhora_data['end_date']}) with {ayanamsa}:")
    print(f"  Sunrise max delta     : {max(sr_diffs):.2f} min (avg {sum(sr_diffs)/len(sr_diffs):.2f} min)")
    print(f"  Tithi end max delta   : {max(ti_diffs):.2f} min (avg {sum(ti_diffs)/len(ti_diffs):.2f} min)")
    print(f"  Nakshatra end max dlt : {max(nk_diffs):.2f} min (avg {sum(nk_diffs)/len(nk_diffs):.2f} min)")
    print(f"  Sunrise Yoga mismatch : {yoga_mismatches} days")


def main() -> None:
    ap = argparse.ArgumentParser(description="Phase 2 Personal Daily Panchanga & Muhurta Engine (V5)")
    ap.add_argument('--profile', default='natal_profile.json', help='Path to natal_profile.json')
    ap.add_argument('--start', help='Start date YYYY-MM-DD (uses Swiss Ephemeris)')
    ap.add_argument('--end', help='End date YYYY-MM-DD (uses Swiss Ephemeris)')
    ap.add_argument('--jhora-tsv', help='Path to Jagannatha Hora daily TSV (zero-dependency mode)')
    ap.add_argument('--verify-jhora', help='Compare Swiss Ephemeris output against a JHora TSV file')
    ap.add_argument('--self-test', action='store_true', help='Verify V5 divisional math & alerts against natal_profile.json')
    ap.add_argument('--intent', default='general', choices=list(INTENT_META.keys()), help='Default Pancha-Tattva task intent')
    ap.add_argument('--city', help='Display city name')
    ap.add_argument('--lat', type=float, help='Latitude (+N)')
    ap.add_argument('--lon', type=float, help='Longitude (+E)')
    ap.add_argument('--tz', type=float, help='UTC offset hours')
    ap.add_argument('--tz-name', help='IANA timezone name for .ics')
    ap.add_argument('--ayanamsa', default='TRUE_PUSHYA', help='TRUE_PUSHYA | LAHIRI | RAMAN | KP')
    ap.add_argument('--wake-end', default='22:30', help='Waking cutoff HH:MM')
    ap.add_argument('--hora-mode', default='equal', choices=['equal', 'mahakala'], help='Hora division: equal (JHora Hora Lord) or mahakala (Day/Night 1/12th)')
    ap.add_argument('--html', help='Output path for V5 HTML calendar')
    ap.add_argument('--ics', help='Output path for .ics file')
    ap.add_argument('--ics-filter', default='top1_and_gold', choices=['apex', 'gold', 'top1_and_gold', 'gold_good'])
    args = ap.parse_args()

    profile = load_profile(args.profile)
    loc = profile['default_location']
    city = args.city or loc['city']
    lat = args.lat if args.lat is not None else loc['lat']
    lon = args.lon if args.lon is not None else loc['lon']
    tz_off = args.tz if args.tz is not None else loc['tz_offset_hours']
    tz_name = args.tz_name or loc['tz_name']

    if args.self_test:
        raise SystemExit(0 if run_self_test(profile) else 1)
    if args.verify_jhora:
        verify_against_jhora(args.verify_jhora, profile, args.ayanamsa)
        return

    if args.jhora_tsv:
        astro_data = JHoraTSVBackend(args.jhora_tsv).build_range()
    elif args.start and args.end:
        astro_data = SwissEphBackend(lat, lon, tz_off, args.ayanamsa).build_range(
            dt.date.fromisoformat(args.start), dt.date.fromisoformat(args.end)
        )
    else:
        ap.error("Provide `--start YYYY-MM-DD --end YYYY-MM-DD`, `--jhora-tsv <file>`, or `--self-test`.")

    result = MuhurtaScorerV5(profile).evaluate_range(astro_data, wake_end_hhmm=args.wake_end, intent=args.intent, hora_mode=args.hora_mode)
    st = result['stats']
    print(f"[{result['backend_label']}] {result['start_date']} to {result['end_date']} | Intent={args.intent} | "
          f"Waking={st['waking']} (+{st['night']} Nt) | Apex={st['Apex']} Gold={st['Gold']} Good={st['Good']} "
          f"Caution={st['Caution']} Avoid={st['Avoid']} Override={st['Override']} | AlertDays={st['alert_days']}")

    if args.html:
        html_out = render_html(result, profile, city)
        with open(args.html, 'w', encoding='utf-8') as f: f.write(html_out)
        print(f"Wrote V5 HTML -> {args.html} ({len(html_out):,} bytes)")

    if args.ics:
        ics_out, n_ev = render_ics(result, tz_name, tz_off, args.ics_filter)
        with open(args.ics, 'w', encoding='utf-8', newline='') as f: f.write(ics_out)
        print(f"Wrote V5 ICS  -> {args.ics} ({n_ev} events, filter={args.ics_filter})")

    if not args.html and not args.ics:
        print(f"\nTop 8 Ranked Waking Hora Windows ({INTENT_META[args.intent]['label']}):")
        for s in result['all_waking_sorted'][:8]:
            flag = " [APEX]" if s['is_apex'] else ""
            v5s = f"D9:{s['v5_map']['D9']['lagna']}({s['v5_map']['D9']['score']}) D10:{s['v5_map']['D10']['lagna']}({s['v5_map']['D10']['score']}) D2:{s['v5_map']['D2']['lagna']}({s['v5_map']['D2']['score']})"
            print(f"  #{s['period_rank']:2d} | {s['date_str']:12s} ({s['day_name'][:3]}) {s['time_str']} ({s['dur_m']:2d}m) | "
                  f"{s['lagna_short']}(SAV{s['sav']}) | {s['hora_lord']:7s}(H{s['hora_h']}) | {v5s} | "
                  f"{s['tier']:4s} {s['active_score']:.1f}/25{flag}")


if __name__ == '__main__':
    main()
