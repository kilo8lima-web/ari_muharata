#!/usr/bin/env python3
"""
Phase 3 Personal Muhurta "Today Dashboard" Builder
==================================================
Wraps `panchanga_engine_v5.py` into a live, self-contained single-page web app
(`index.html` / `today-muhurta-dashboard.html`) with:
  • Real-time IST clock & Vedic-day resolver (pre-sunrise maps to prior Vedic day)
  • Active Planetary Hora live countdown timer (`HH:MM:SS`) & progress bar
  • Real-time Window Status (Active Apex/Gold/Good vs Exclusion vs Quiet)
  • Live countdowns to Next Good/Gold & Next Prime Apex windows
  • Interactive 24-hour visual day strip (Sunrise → Next Sunrise) with live NOW needle
  • 6-Intent PVR Pancha-Tattva pill switcher (re-ranks live in-browser)
  • 3 Views: Today Dashboard · 7-Day Rolling Planner · Full Calendar & Apex Radar
  • Built-in Clock Simulator (preview any date/time) & In-Browser `.ics` Export
  • Also outputs `muhurta.ics` (subscribable feed) & `schedule.json`

Usage (Swiss Ephemeris rolling 31-day window for GitHub Actions / daily cron):
  python build_dashboard.py --rolling-days 31 \
      --out-html index.html --out-ics muhurta.ics --out-json schedule.json

Usage (Zero-dependency JHora TSV + optional Dec 29–31 bridge):
  python build_dashboard.py --jhora-tsv "Jan 27" \
      --dec-bridge december-2026-muhurta-calendar-kolkata-v4.html \
      --out-html today-muhurta-dashboard.html --out-json muhurta-schedule.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
from typing import Dict, List, Optional, Tuple

import panchanga_engine_v5 as eng


# ---------------------------------------------------------------------------
# Helpers: Serialize Evaluated Range + All 24 Horas & Exclusions per Day
# ---------------------------------------------------------------------------

def build_day_horas_dual(day_name: str, sr_rel: float, ss_rel: float, next_sr_rel: float,
                         profile: dict, active_dasa_lords: set) -> Tuple[List[dict], List[dict]]:
    """Return (horas_equal, horas_mahakala) matching JHora's 'Hora Lord' & 'Mahakala Hora'."""
    start_idx = eng.CHALDEAN.index(eng.VARA_LORD[day_name])
    hora_notes = profile['power_planets']['hora_notes']
    y_karakas = set(profile['power_planets']['yogakarakas'])
    strong = set(profile['power_planets']['strong_hora_lords'])

    def mk(lord: str, label: str, is_day: bool, s: float, e: float) -> dict:
        return {
            'lord': lord, 'label': label, 'is_day': is_day,
            'start_min': round(s, 2), 'end_min': round(e, 2),
            'note': hora_notes[lord],
            'is_dasa': lord in active_dasa_lords,
            'is_yk': lord in y_karakas,
            'is_strong': lord in strong,
        }

    # 1. Equal 1/24th of Sunrise-to-Next-Sunrise (JHora primary 'Hora Lord')
    eq_len = (next_sr_rel - sr_rel) / 24.0
    horas_eq = [
        mk(eng.CHALDEAN[(start_idx + k) % 7], f"H{k + 1}", (sr_rel + (k + 0.5) * eq_len) < ss_rel,
           sr_rel + k * eq_len, sr_rel + (k + 1) * eq_len)
        for k in range(24)
    ]

    # 2. Unequal 1/12th Day + 1/12th Night (JHora 'Mahakala Hora')
    day_len = (ss_rel - sr_rel) / 12.0
    night_len = (next_sr_rel - ss_rel) / 12.0
    horas_mk = (
        [mk(eng.CHALDEAN[(start_idx + k) % 7], f"Day H{k + 1}", True,
            sr_rel + k * day_len, sr_rel + (k + 1) * day_len) for k in range(12)]
        + [mk(eng.CHALDEAN[(start_idx + 12 + k) % 7], f"Night H{k + 1}", False,
              ss_rel + k * night_len, ss_rel + (k + 1) * night_len) for k in range(12)]
    )
    return horas_eq, horas_mk


def serialize_engine_result(result: dict, astro_data: dict, profile: dict) -> List[dict]:
    days_payload = []
    for d, dm in zip(result['days'], astro_data['days']):
        i = dm['day_idx']
        off = i * 1440.0
        sr_rel = dm['sr'] - off
        ss_rel = dm['ss'] - off
        next_sr_rel = dm['next_sr'] - off

        act_dasa = eng.get_active_dasas(profile, dm['date_iso'])
        active_dasa_lords = set()
        for sys_k in ('ashtottari', 'vimsottari', 'moola'):
            if sys_k in act_dasa:
                active_dasa_lords.update([act_dasa[sys_k]['md'], act_dasa[sys_k]['ad']])
        active_dasa_lords -= {'Rahu', 'Ketu'}

        horas_eq, horas_mk = build_day_horas_dual(dm['day_name'], sr_rel, ss_rel, next_sr_rel, profile, active_dasa_lords)

        exclusions = [
            {'name': 'Rahu Kalam', 'start_min': round(dm['rahu'][0] - off, 1), 'end_min': round(dm['rahu'][1] - off, 1), 'label': d['rahu']},
            {'name': 'Yama Gandam', 'start_min': round(dm['yama'][0] - off, 1), 'end_min': round(dm['yama'][1] - off, 1), 'label': d['yama']},
            {'name': 'Gulika Kalam', 'start_min': round(dm['gulika'][0] - off, 1), 'end_min': round(dm['gulika'][1] - off, 1), 'label': d['gulika']},
        ]
        for idx_d, (ds, de) in enumerate(dm['durs'], 1):
            exclusions.append({
                'name': f"Durmuhurtam {idx_d}", 'start_min': round(ds - off, 1), 'end_min': round(de - off, 1),
                'label': f"{eng.fmt_hm_local(ds, i)}–{eng.fmt_hm_local(de, i)}"
            })
        for idx_v, (vs, ve) in enumerate(dm['varjyas'], 1):
            exclusions.append({
                'name': f"Varjyam {idx_v}", 'start_min': round(vs - off, 1), 'end_min': round(ve - off, 1),
                'label': f"{eng.fmt_hm_local(vs, i)}–{eng.fmt_hm_local(ve, i)}"
            })

        slots_payload = []
        for s in d['slots']:
            slots_payload.append({
                'start_min': round(s['start_abs'] - off, 1),
                'end_min': round(s['end_abs'] - off, 1),
                'time_str': s['time_str'],
                'dur_m': s['dur_m'],
                'is_night': s['is_night'],
                'lagna_name': s['lagna_name'],
                'lagna_short': s['lagna_short'],
                'sav': s['sav'],
                'moon_short': s['moon_short'],
                'mo_bav': s['mo_bav'],
                'c_lbl': s['c_lbl'],
                'tithi_short': s['tithi_short'],
                't_role': s['t_role'],
                'nak_full': s['nak_full'],
                'ta_lbl': s['ta_lbl'],
                'yoga': s['yoga'],
                'c_pts': s['c_pts'], 'ta_pts': s['ta_pts'], 'ti_pts': s['ti_pts'], 'y_pts': s['y_pts'],
                'v3': s['v3'], 'tier': s['tier'], 'vetoes': s['vetoes'],
                'kar': s['kar'], 'klord': s['klord'],
                'hora_lord': s['hora_lord'], 'hora_num_lbl': s['hora_num_lbl'],
                'hora_h': s['hora_h'], 'hora_note': s['hora_note'],
                'is_dasa_hora': s['is_dasa_hora'], 'is_yk_hora': s['is_yk_hora'],
                'v4': s['v4'], 'v4_tier': s['v4_tier'],
                'mp': s['mp'], 'sp': s['sp'], 'bp': s['bp'], 'kp': s['kp'], 'hp': s['hp'],
                'hi': s['hi'], 'ca': s['ca'], 'jb': s['jb'], 'abh': s['abh'],
                'is_apex': s['is_apex'], 'is_override': s['is_override'],
                'domains': s['domains'],
                'chart_summary': s['chart_summary'],
                'v5': {
                    vk: {'lagna': s['v5_map'][vk]['lagna'], 'score': s['v5_map'][vk]['score'], 'mini': s['v5_map'][vk]['mini']}
                    for vk in ('D9', 'D10', 'D2', 'D4')
                },
                'alerts': [a['text'] for a in s['alerts']],
                'intents': {
                    ik: {'score': s['intents'][ik]['score'], 'why': s['intents'][ik]['why']}
                    for ik in eng.INTENT_META
                },
            })

        days_payload.append({
            'date_iso': d['date_iso'],
            'full_date': d['full_date'],
            'day_name': d['day_name'],
            'vara_lord': d['vara_lord'],
            'sr_min': round(sr_rel, 1),
            'ss_min': round(ss_rel, 1),
            'next_sr_min': round(next_sr_rel, 1),
            'sr': d['sr'], 'ss': d['ss'],
            'sunrise_tithi': d['sunrise_tithi'],
            'sunrise_nak': d['sunrise_nak'],
            'yoga': d['yoga'], 'yoga_status': d['yoga_status'],
            'moon_hdr': d['moon_hdr'],
            'alerts': [a['text'] for a in d['alerts']],
            'dasas': {k: f"{v['md']} / {v['ad']}" for k, v in act_dasa.items()},
            'horas': horas_eq,
            'horas_mahakala': horas_mk,
            'exclusions': exclusions,
            'slots': slots_payload,
        })
    return days_payload


# ---------------------------------------------------------------------------
# Bridge Loader: Dec 29–31, 2026 (Evaluated Through Full V5 Scorer)
# ---------------------------------------------------------------------------

def build_dec29_31_payload(dec_html_path: str, profile: dict, hora_mode: str = 'equal') -> List[dict]:
    """Build exact V5-scored Dec 29–31, 2026 day payloads so the dashboard is live today."""
    with open(dec_html_path, 'r', encoding='utf-8') as f:
        dec4 = f.read()
    idx = dec4.find('{"day": 21')
    start = dec4.rfind('[', 0, idx)
    end = dec4.find('];', idx)
    dec_all = json.loads(dec4[start:end + 1])
    dec_target = [d for d in dec_all if d['day'] in (29, 30, 31)]

    def pm(s: str) -> float:
        h, m = map(int, s.replace('(+1)', '').strip().split(':'))
        return h * 60 + m + (1440 if '(+1)' in s else 0)

    # Exact Dec 28 -> Jan 1 Tithi, Karana, and Nakshatra timelines (d_idx: Dec 28=0, 29=1, 30=2, 31=3, Jan 1=4)
    tithi_segs = [
        (21, 0 * 1440 + pm("14:59"), 1 * 1440 + pm("13:26")),
        (22, 1 * 1440 + pm("13:26"), 2 * 1440 + pm("12:37")),
        (23, 2 * 1440 + pm("12:37"), 3 * 1440 + pm("12:33")),
        (24, 3 * 1440 + pm("12:33"), 4 * 1440 + pm("13:11")),
    ]
    karana_segs = []
    for tnum, s, e in tithi_segs:
        mid = (s + e) / 2.0
        karana_segs.append((eng.get_karana_name(tnum, 0), s, mid))
        karana_segs.append((eng.get_karana_name(tnum, 1), mid, e))

    # PPha=11 ends Dec 29 13:43, UPha=12 ends Dec 30 13:33, Hast=13 ends Dec 31 14:06, Chit=14 ends Jan 1 15:19
    nak_segs = [
        (11, 0 * 1440 + pm("14:28"), 1 * 1440 + pm("13:43")),
        (12, 1 * 1440 + pm("13:43"), 2 * 1440 + pm("13:33")),
        (13, 2 * 1440 + pm("13:33"), 3 * 1440 + pm("14:06")),
        (14, 3 * 1440 + pm("14:06"), 4 * 1440 + pm("15:19")),
    ]
    base_planets = {'Sun': 9, 'Mars': 5, 'Mercury': 9, 'Jupiter': 5, 'Venus': 7, 'Saturn': 12, 'Rahu': 10, 'Ketu': 4}
    tithi_lbl_map = {'K6 Shashthi': 21, 'K7 Sapthami': 22, 'K8 Ashtami': 23, 'K9 Navami': 24}

    scorer = eng.MuhurtaScorerV5(profile)
    days_payload = []

    for d in dec_target:
        day_num = d['day']
        d_idx = day_num - 28  # 29->1, 30->2, 31->3
        off = d_idx * 1440.0
        date_obj = dt.date(2026, 12, day_num)
        date_iso = date_obj.isoformat()
        day_name = d['weekday']
        sr_rel = pm(d['sunrise'])
        ss_rel = pm(d['sunset'])
        next_sr_rel = 1440.0 + pm("6:20")
        sr, ss, next_sr = off + sr_rel, off + ss_rel, off + next_sr_rel
        yoga = d['yoga']

        act_dasa = eng.get_active_dasas(profile, date_iso)
        active_dasa_lords = set()
        for sys_k in ('ashtottari', 'vimsottari', 'moola'):
            if sys_k in act_dasa:
                active_dasa_lords.update([act_dasa[sys_k]['md'], act_dasa[sys_k]['ad']])
        active_dasa_lords -= {'Rahu', 'Ketu'}

        horas_eq, horas_mk = build_day_horas_dual(day_name, sr_rel, ss_rel, next_sr_rel, profile, active_dasa_lords)
        active_h_list = horas_mk if hora_mode == 'mahakala' else horas_eq
        hora_segs = [((h['lord'], h['label']), off + h['start_min'], off + h['end_min']) for h in active_h_list]

        exclusions = []
        for nb in d['neg_blocks']:
            parts = nb['label'].split('–')
            s_m, e_m = pm(parts[0]), pm(parts[1])
            if e_m < s_m:
                e_m += 1440
            exclusions.append({'name': nb['name'], 'start_min': round(s_m, 1), 'end_min': round(e_m, 1), 'label': nb['label']})

        # Approximate sunrise-to-sunrise Lagna end bounds for V5 Lagna degree interpolation
        wake_cut = off + 22 * 60 + 30
        day_alerts = []
        seen_al = set()

        # Check midday Moon sensitive-point transit
        mid_t = (sr + ss) / 2.0
        n_m, ns_m, ne_m = eng.lookup_seg_full(nak_segs, mid_t)
        m_lon_mid = ((n_m - 1) + max(0.0, min(0.999, (mid_t - ns_m) / max(1.0, ne_m - ns_m)))) * (360.0 / 27.0)
        for al in scorer.check_sensitive_transits({'Moon': m_lon_mid}, full_planets=False):
            day_alerts.append(al['text']); seen_al.add(al['text'])

        slots_payload = []
        for s in d['slots']:
            cs0 = off + pm(s['start'])
            ce0 = off + pm(s['end'])
            if ce0 < cs0:
                ce0 += 1440

            cut_pts = {cs0, ce0}
            if cs0 < wake_cut < ce0:
                cut_pts.add(wake_cut)
            for _, hs, he in hora_segs:
                if cs0 < hs < ce0: cut_pts.add(hs)
                if cs0 < he < ce0: cut_pts.add(he)
            for _, ks, ke in karana_segs:
                if cs0 < ks < ce0: cut_pts.add(ks)
                if cs0 < ke < ce0: cut_pts.add(ke)
            cut_pts = sorted(cut_pts)

            lr = eng.RASHI_NUM_FROM_SHORT[s['lagna_short']]
            m_short = s['moon'].split('(')[1].replace(')', '').strip()
            mr = eng.RASHI_NUM_FROM_SHORT[m_short]
            tnum = tithi_lbl_map[s['tithi']]
            tier = s['tier']
            v3 = s['score']
            vetoes = list(s.get('p_vetoes') or [])
            if s.get('y_veto'):
                vetoes.append(s['y_veto'])
            c_lbl = f"{s['moon_house']} {'Strong' if s['c'] == 3 else ('Good' if s['c'] == 2 else 'Neutral')}"

            for cs, ce in zip(cut_pts[:-1], cut_pts[1:]):
                dur_m = int(round(ce - cs))
                if dur_m < 7:
                    continue
                is_night = (ce > wake_cut + 0.5)
                smid = (cs + ce) / 2.0
                kar = eng.lookup_seg(karana_segs, smid)
                klord = eng.KARANA_LORD[kar]
                hora_lord, hora_num_lbl = eng.lookup_seg(hora_segs, smid)
                pmap = dict(base_planets); pmap['Moon'] = mr
                v4, mp, sp, bp, kp, hp, hi, ca, jb, abh, ph = scorer.audit_muhurta_chart(lr, pmap, kar, hora_lord)
                if ph['Venus'] in (1, 4, 7, 10):
                    hi.append(f"Malavya Venus (Own Li, H{ph['Venus']})")
                v4_tier = 'Strong' if v4 >= 8 else ('Solid' if v4 >= 5 else 'Mixed')
                is_apex = (tier == 'Gold' and v4 >= 8)
                is_override = (tier == 'Avoid' and len(vetoes) == 1 and v4 >= 8 and mp >= 3)
                domains = scorer.compute_domains(lr, tnum, yoga, kar, hora_lord, ph)

                # Interpolate Lagna & Moon degrees for V5 live Vargas
                nnum, ns, ne = eng.lookup_seg_full(nak_segs, smid)
                moon_lon = ((nnum - 1) + max(0.0, min(0.999, (smid - ns) / max(1.0, ne - ns)))) * (360.0 / 27.0)
                l_frac = max(0.05, min(0.95, (smid - cs0) / max(120.0, ce0 - cs0) + 0.25))
                lag_lon = ((lr - 1) * 30.0 + l_frac * 30.0) % 360.0
                lons = {'Lagna': lag_lon, 'Moon': moon_lon % 360.0}
                v5_map = {v: scorer.audit_live_varga(v, lons, full_planets=False) for v in ('D9', 'D10', 'D2', 'D4')}
                sl_alerts = [a['text'] for a in scorer.check_sensitive_transits(lons, full_planets=False)]
                for atxt in sl_alerts:
                    if not is_night and atxt not in seen_al:
                        day_alerts.append(atxt); seen_al.add(atxt)

                house_occ: Dict[int, List[str]] = {}
                p_abbr = {'Sun': 'Su', 'Moon': 'Mo', 'Mars': 'Ma', 'Mercury': 'Me', 'Jupiter': 'Ju', 'Venus': 'Ve', 'Saturn': 'Sa', 'Rahu': 'Ra', 'Ketu': 'Ke'}
                for pl, hnum in ph.items():
                    house_occ.setdefault(hnum, []).append(p_abbr[pl])
                chart_summary = " · ".join(f"H{h}:{','.join(house_occ[h])}" for h in sorted(house_occ))

                tmp_slot = {
                    'lr': lr, 'tnum': tnum, 'nnum': nnum, 'yoga': yoga, 'kar': kar, 'hora_lord': hora_lord,
                    'v3': v3, 'v4': v4, 'sav': scorer.sav[lr], 't_role': scorer.tithi_roles[tnum][0],
                }
                intents = scorer.compute_intent_scores(tmp_slot, ph, v5_map)

                slots_payload.append({
                    'start_min': round(cs - off, 1), 'end_min': round(ce - off, 1),
                    'time_str': f"{eng.fmt_hm_local(cs, d_idx)}–{eng.fmt_hm_local(ce, d_idx)}",
                    'dur_m': dur_m, 'is_night': is_night,
                    'lagna_name': s['lagna'], 'lagna_short': s['lagna_short'], 'sav': scorer.sav[lr],
                    'moon_short': m_short, 'mo_bav': scorer.mo_bav[mr], 'c_lbl': c_lbl,
                    'tithi_short': s['tithi'], 't_role': scorer.tithi_roles[tnum][0],
                    'nak_full': s['nakshatra'].split('(')[0].strip(), 'ta_lbl': s['tara'], 'yoga': yoga,
                    'c_pts': s['c'], 'ta_pts': s['ta'], 'ti_pts': s['ti'], 'y_pts': s['y'],
                    'v3': v3, 'tier': tier, 'vetoes': vetoes,
                    'kar': kar, 'klord': klord, 'hora_lord': hora_lord, 'hora_num_lbl': hora_num_lbl,
                    'hora_h': ph[hora_lord], 'hora_note': scorer.hora_notes[hora_lord],
                    'is_dasa_hora': hora_lord in active_dasa_lords, 'is_yk_hora': hora_lord in scorer.yogakarakas,
                    'v4': v4, 'v4_tier': v4_tier, 'mp': mp, 'sp': sp, 'bp': bp, 'kp': kp, 'hp': hp,
                    'hi': hi, 'ca': ca, 'jb': jb, 'abh': abh,
                    'is_apex': is_apex, 'is_override': is_override,
                    'domains': domains, 'chart_summary': chart_summary,
                    'v5': {vk: {'lagna': v5_map[vk]['lagna'], 'score': v5_map[vk]['score'], 'mini': v5_map[vk]['mini']} for vk in ('D9', 'D10', 'D2', 'D4')},
                    'alerts': sl_alerts,
                    'intents': {ik: {'score': intents[ik]['score'], 'why': intents[ik]['why']} for ik in eng.INTENT_META},
                })

        moons_seen = []
        for sl in slots_payload:
            tok = f"{sl['moon_short']}({sl['mo_bav']})"
            if not moons_seen or moons_seen[-1] != tok:
                moons_seen.append(tok)

        days_payload.append({
            'date_iso': date_iso,
            'full_date': f"Dec {day_num}, 2026 ({day_name[:3]})",
            'day_name': day_name,
            'vara_lord': eng.VARA_LORD[day_name],
            'sr_min': round(sr_rel, 1), 'ss_min': round(ss_rel, 1), 'next_sr_min': round(next_sr_rel, 1),
            'sr': eng.fmt_hm_local(sr, d_idx), 'ss': eng.fmt_hm_local(ss, d_idx),
            'sunrise_tithi': d['sunrise_tithi'], 'sunrise_nak': d['sunrise_nak'],
            'yoga': yoga, 'yoga_status': 'Good',
            'moon_hdr': " → ".join(moons_seen),
            'alerts': day_alerts[:3],
            'dasas': {k: f"{v['md']} / {v['ad']}" for k, v in act_dasa.items()},
            'horas': horas_eq,
            'horas_mahakala': horas_mk,
            'exclusions': exclusions,
            'slots': slots_payload,
        })
    return days_payload



# ---------------------------------------------------------------------------
# Bridge Loader B: Re-Hydrate Any V5 HTML Calendar (`--v5-html`)
# ---------------------------------------------------------------------------

def load_v5_html_payload(v5_html_path: str, profile: dict) -> List[dict]:
    """Parse all days, 24 Horas, exclusions, and V5 slots from a generated V5 HTML calendar."""
    with open(v5_html_path, 'r', encoding='utf-8') as f:
        ht = f.read()

    def unesc(s: str) -> str:
        return html.unescape(re.sub(r'<[^>]+>', '', s)).strip()

    def pm(s: str) -> float:
        s = s.strip()
        off = 1440.0 if '(+1)' in s else 0.0
        h, m = map(int, s.replace('(+1)', '').strip().split(':'))
        return h * 60.0 + m + off

    sections = list(re.finditer(r'<section class="day-card" id="day-(\d{4}-\d{2}-\d{2})"[^>]*>(.*?)</section>', ht, re.S))
    raw_days = []
    for m in sections:
        iso, sec = m.group(1), m.group(2)
        h3 = re.search(r'<h3>(.*?)<span class="vara-tag">Vara:\s*([^<]+)</span></h3>', sec, re.S)
        full_date = unesc(h3.group(1))
        vara_lord = h3.group(2).strip()
        d_obj = dt.date.fromisoformat(iso)
        day_name = eng.WEEKDAY_NAMES[d_obj.weekday()]

        sub = re.search(r'<div class="day-sub">(.*?)</div>', sec, re.S).group(1)
        m_sun = re.search(r'☀\s*(\d{2}:\d{2})\s*–\s*(\d{2}:\d{2})\s*·\s*Moon:\s*<strong>(.*?)</strong>\s*·\s*Sunrise:\s*(.*?)\s*·\s*(.*?)\s*·\s*Yoga:\s*<span class="y-(\w+)">(.*?)</span>', sub, re.S)
        sr_s, ss_s = m_sun.group(1), m_sun.group(2)
        moon_hdr = unesc(m_sun.group(3))
        sr_tithi = unesc(m_sun.group(4))
        sr_nak = unesc(m_sun.group(5))
        y_stat = {'good': 'Good', 'bad': 'Bad', 'veto': 'Veto'}[m_sun.group(6).lower()]
        yoga = unesc(m_sun.group(7))
        raw_days.append((iso, full_date, day_name, vara_lord, sr_s, ss_s, moon_hdr, sr_tithi, sr_nak, yoga, y_stat, sec))

    days_payload = []
    for idx_d, (iso, full_date, day_name, vara_lord, sr_s, ss_s, moon_hdr, sr_tithi, sr_nak, yoga, y_stat, sec) in enumerate(raw_days):
        sr_rel = pm(sr_s)
        ss_rel = pm(ss_s)
        next_sr_s = raw_days[idx_d + 1][4] if idx_d + 1 < len(raw_days) else sr_s
        next_sr_rel = 1440.0 + pm(next_sr_s)

        act_dasa = eng.get_active_dasas(profile, iso)
        active_dasa_lords = set()
        for sys_k in ('ashtottari', 'vimsottari', 'moola'):
            if sys_k in act_dasa:
                active_dasa_lords.update([act_dasa[sys_k]['md'], act_dasa[sys_k]['ad']])
        active_dasa_lords -= {'Rahu', 'Ketu'}
        horas_eq, horas_mk = build_day_horas_dual(day_name, sr_rel, ss_rel, next_sr_rel, profile, active_dasa_lords)

        alerts = [unesc(x).replace('⚡', '').strip() for x in re.findall(r'<span class="alert-chip">(.*?)</span>', sec, re.S)]

        exclusions = []
        eb = re.search(r'<div class="excl-bar">(.*?)</div>', sec, re.S)
        if eb:
            for sp in re.findall(r'<span>([^<]+)</span>', eb.group(1)):
                sp = html.unescape(sp).strip()
                m_ex = re.match(r'^(Rahu|Yama|Gulika|Dur|Varjya)\s+(.+)$', sp)
                if not m_ex:
                    continue
                kind, rngs = m_ex.group(1), m_ex.group(2).strip()
                if rngs == 'None':
                    continue
                name_map = {'Rahu': 'Rahu Kalam', 'Yama': 'Yama Gandam', 'Gulika': 'Gulika Kalam', 'Dur': 'Durmuhurtam', 'Varjya': 'Varjyam'}
                for idx_r, part in enumerate([x.strip() for x in rngs.split(',')], 1):
                    p2 = part.split('–')
                    if len(p2) != 2:
                        continue
                    s_m, e_m = pm(p2[0]), pm(p2[1])
                    if e_m < s_m:
                        e_m += 1440.0
                    nm = name_map[kind] if kind in ('Rahu', 'Yama', 'Gulika') else f"{name_map[kind]} {idx_r}"
                    exclusions.append({'name': nm, 'start_min': round(s_m, 1), 'end_min': round(e_m, 1), 'label': part})

        slots_payload = []
        for rm in re.finditer(r'<tr class="slot-row ([^"]*)"([^>]*)>(.*?)</tr>', sec, re.S):
            attrs, body = rm.group(2), rm.group(3)
            def attr(k: str) -> str:
                mm = re.search(rf'{k}="([^"]*)"', attrs)
                return html.unescape(mm.group(1)) if mm else ''

            tier = attr('data-tier')
            is_apex = attr('data-apex') == '1'
            is_override = attr('data-override') == '1'
            v4_tier = attr('data-v4tier')
            hora_lord = attr('data-hora')
            is_dasa = attr('data-dasa') == '1'
            is_yk = attr('data-yk') == '1'
            is_night = attr('data-night') == '1'
            dur_m = int(attr('data-dur'))
            v3 = int(attr('data-v3'))
            v4 = int(attr('data-v4'))

            intents = {}
            for ik in eng.INTENT_META:
                sc = float(attr(f'data-isc-{ik}') or '0')
                w_raw = attr(f'data-iwhy-{ik}')
                intents[ik] = {'score': sc, 'why': [x.strip() for x in w_raw.split('·') if x.strip()] if w_raw else []}

            time_str = unesc(re.search(r'<div class="time-main">(.*?)</div>', body, re.S).group(1))
            tparts = time_str.split('–')
            st_m, en_m = pm(tparts[0]), pm(tparts[1])
            if en_m < st_m:
                en_m += 1440.0

            tsub = re.search(r'<div class="time-sub">(.*?)</div>', body, re.S).group(1)
            lagna_name = unesc(re.search(r'<strong>(.*?)</strong>', tsub).group(1))
            lagna_short = lagna_name.split('(')[1].replace(')', '').strip()
            sav = int(re.search(r'SAV\s*(\d+)', tsub).group(1))

            hora_h = int(re.search(r'Hora</strong>\s*·\s*H(\d+)', body).group(1))
            mbk_h = unesc(re.search(r'<td class="col-hora">.*?<div class="mini-bk">(.*?)</div>', body, re.S).group(1))
            hp_parts = [x.strip() for x in mbk_h.split('·', 1)]
            hora_num_lbl = hp_parts[0]
            hora_note = hp_parts[1] if len(hp_parts) > 1 else profile['power_planets']['hora_notes'][hora_lord]

            m_kar = re.search(r'Karana:\s*<strong>([^<]+)</strong>\s*\(([^)]+)\)', body)
            kar, klord = m_kar.group(1).strip(), m_kar.group(2).strip()

            m_bk = re.search(r'V3:\d+/10\s*\(C(\d+)·T(\d+)·Ti(\d+)·Y(\d+)\)\s*·\s*V4:M(\d+)S(\d+)B(\d+)K(\d+)H(\d+)', body)
            c_pts, ta_pts, ti_pts, y_pts, mp, sp_i, bp, kp, hp = map(int, m_bk.groups())

            m_veto = re.search(r'<div class="veto-line">Veto:\s*(.*?)</div>', body, re.S)
            vetoes = [x.strip() for x in unesc(m_veto.group(1)).split(',') if x.strip()] if m_veto else []

            v5 = {}
            for vm in re.finditer(r'<span class="v5-chip [^"]+" title="([^"]*)">(D\d+):([A-Za-z]+)\s*(\d+)/5</span>', body):
                v5[vm.group(2)] = {'lagna': vm.group(3), 'score': int(vm.group(4)), 'mini': html.unescape(vm.group(1))}

            m_hi = re.search(r'<div class="v4-hi">\+\s*(.*?)</div>', body, re.S)
            hi = [x.strip() for x in unesc(m_hi.group(1)).split('·') if x.strip()] if m_hi else []
            m_ca = re.search(r'<div class="v4-ca">⚠\s*(.*?)</div>', body, re.S)
            ca = [x.strip() for x in unesc(m_ca.group(1)).split('·') if x.strip()] if m_ca else []

            pms = re.findall(r'<div class="panch-mini">(.*?)</div>', body, re.S)
            m_p1 = re.search(r'<strong>([^<]+)</strong>\s*\(([^)]+)\)\s*·\s*([^(]+)\(([^)]+)\)', pms[0])
            tithi_short, t_role = html.unescape(m_p1.group(1)).strip(), html.unescape(m_p1.group(2)).strip()
            nak_full, ta_lbl = html.unescape(m_p1.group(3)).strip(), html.unescape(m_p1.group(4)).strip()

            m_p2 = re.search(r'Moon:\s*<strong>([^<]+)</strong>\s*\(([^,]+),\s*BAV\s*(\d+)\)', pms[1])
            moon_short, c_lbl, mo_bav = m_p2.group(1).strip(), html.unescape(m_p2.group(2)).strip(), int(m_p2.group(3))

            m_ch = re.search(r'D1\s*\([^)]+\):\s*(.*?)<br>', body, re.S)
            chart_summary = unesc(m_ch.group(1)) if m_ch else ''

            domains = [(dm_m.group(1), html.unescape(dm_m.group(2)))
                       for dm_m in re.finditer(r'<span class="dom-chip dom-([^"]+)">([^<]+)</span>', body)]
            sl_alerts = [unesc(x).replace('⚡', '').strip() for x in re.findall(r'<div class="slot-alert">(.*?)</div>', body, re.S)]

            slots_payload.append({
                'start_min': round(st_m, 1), 'end_min': round(en_m, 1),
                'time_str': time_str, 'dur_m': dur_m, 'is_night': is_night,
                'lagna_name': lagna_name, 'lagna_short': lagna_short, 'sav': sav,
                'moon_short': moon_short, 'mo_bav': mo_bav, 'c_lbl': c_lbl,
                'tithi_short': tithi_short, 't_role': t_role,
                'nak_full': nak_full, 'ta_lbl': ta_lbl, 'yoga': yoga,
                'c_pts': c_pts, 'ta_pts': ta_pts, 'ti_pts': ti_pts, 'y_pts': y_pts,
                'v3': v3, 'tier': tier, 'vetoes': vetoes,
                'kar': kar, 'klord': klord, 'hora_lord': hora_lord, 'hora_num_lbl': hora_num_lbl,
                'hora_h': hora_h, 'hora_note': hora_note,
                'is_dasa_hora': is_dasa, 'is_yk_hora': is_yk,
                'v4': v4, 'v4_tier': v4_tier, 'mp': mp, 'sp': sp_i, 'bp': bp, 'kp': kp, 'hp': hp,
                'hi': hi, 'ca': ca, 'jb': 'chip-jup' in body, 'abh': 'chip-abh' in body,
                'is_apex': is_apex, 'is_override': is_override,
                'domains': domains, 'chart_summary': chart_summary,
                'v5': v5, 'alerts': sl_alerts, 'intents': intents,
            })

        days_payload.append({
            'date_iso': iso, 'full_date': full_date, 'day_name': day_name, 'vara_lord': vara_lord,
            'sr_min': round(sr_rel, 1), 'ss_min': round(ss_rel, 1), 'next_sr_min': round(next_sr_rel, 1),
            'sr': sr_s, 'ss': ss_s, 'sunrise_tithi': sr_tithi, 'sunrise_nak': sr_nak,
            'yoga': yoga, 'yoga_status': y_stat, 'moon_hdr': moon_hdr, 'alerts': alerts,
            'dasas': {k: f"{v['md']} / {v['ad']}" for k, v in act_dasa.items()},
            'horas': horas_eq, 'horas_mahakala': horas_mk, 'exclusions': exclusions, 'slots': slots_payload,
        })
    return days_payload


# ---------------------------------------------------------------------------
# Phase 3 Single-Page "Today Dashboard" Renderer
# ---------------------------------------------------------------------------

def render_dashboard_html(payload: dict) -> str:
    data_json = json.dumps(payload, separators=(',', ':')).replace('</', '<\\/')
    city = html.escape(payload['meta']['city'])
    range_lbl = f"{payload['meta']['start_date']} to {payload['meta']['end_date']}"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Today Muhurta Dashboard — Live Hora &amp; V5 Panchanga ({city})</title>
<style>
  :root {{
    --bg:#0b1120; --surface:#111c33; --card:#172540; --card2:#121e35; --border:#273756;
    --text:#f1f5f9; --muted:#94a3b8; --accent:#6366f1; --accent2:#38bdf8;
    --gold:#f59e0b; --gold-bg:rgba(245,158,11,.16); --good:#10b981; --good-bg:rgba(16,185,129,.15);
    --caut:#38bdf8; --caut-bg:rgba(56,189,248,.14); --avoid:#f43f5e; --avoid-bg:rgba(244,63,94,.14);
    --apex:#fde047; --ovr:#c084fc;
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Inter,sans-serif; background:var(--bg); color:var(--text); line-height:1.45; }}
  .app {{ max-width:1420px; margin:0 auto; padding:14px 14px 64px; }}

  /* Top Bar */
  .topbar {{ display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:12px;
    background:linear-gradient(135deg,#171c42 0%,#0f1930 60%,#0f292e 100%);
    border:1px solid var(--border); border-radius:16px; padding:14px 18px; margin-bottom:14px; }}
  .brand h1 {{ margin:0; font-size:1.25rem; letter-spacing:-.01em; display:flex; align-items:center; gap:8px; }}
  .brand-sub {{ font-size:.78rem; color:var(--muted); margin-top:2px; }}
  .clock-box {{ display:flex; align-items:center; gap:10px; flex-wrap:wrap; }}
  .live-clock {{ background:rgba(11,17,32,.75); border:1px solid #33486e; border-radius:10px; padding:6px 12px; text-align:right; }}
  .clock-time {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:1.15rem; font-weight:800; color:#f8fafc; letter-spacing:.03em; }}
  .clock-date {{ font-size:.7rem; color:#93c5fd; }}
  .live-dot {{ display:inline-block; width:8px; height:8px; border-radius:50%; background:#10b981; margin-right:5px; box-shadow:0 0 8px #10b981; animation:pulse 1.8s infinite; }}
  .sim-dot {{ background:#f59e0b; box-shadow:0 0 8px #f59e0b; }}
  @keyframes pulse {{ 0%,100% {{ opacity:1; }} 50% {{ opacity:.35; }} }}

  .btn {{ background:#1b2a47; color:var(--text); border:1px solid #3b4f75; border-radius:8px; padding:7px 11px; font-size:.78rem; font-weight:600; cursor:pointer; transition:all .12s; }}
  .btn:hover {{ border-color:#818cf8; background:#233559; }}
  .btn.active {{ background:#312e81; border-color:#818cf8; color:#e0e7ff; }}
  .btn-primary {{ background:linear-gradient(90deg,#4f46e5,#0ea5e9); border-color:transparent; color:#fff; }}
  .btn-primary:hover {{ filter:brightness(1.1); }}

  /* Simulator Drawer */
  .sim-bar {{ display:none; background:#1c1936; border:1px solid rgba(245,158,11,.5); border-radius:11px; padding:10px 14px; margin-bottom:12px; align-items:center; gap:10px; flex-wrap:wrap; font-size:.8rem; }}
  .sim-bar.open {{ display:flex; }}
  .sim-bar input {{ background:#0b1120; color:#f8fafc; border:1px solid #475569; border-radius:7px; padding:5px 8px; font-size:.8rem; }}

  /* Intent Pill Bar */
  .intent-wrap {{ background:var(--surface); border:1px solid var(--border); border-radius:14px; padding:11px 14px; margin-bottom:14px; }}
  .intent-top {{ display:flex; flex-wrap:wrap; align-items:center; gap:8px; }}
  .intent-lbl {{ font-size:.76rem; font-weight:800; text-transform:uppercase; letter-spacing:.06em; color:#93c5fd; margin-right:4px; }}
  .intent-pill {{ background:#172540; color:#cbd5e1; border:1px solid #314468; border-radius:999px; padding:5px 12px; font-size:.78rem; font-weight:700; cursor:pointer; transition:all .12s; }}
  .intent-pill:hover {{ border-color:#818cf8; color:#fff; }}
  .intent-pill.active {{ background:linear-gradient(90deg,#4f46e5,#0284c7); border-color:transparent; color:#fff; box-shadow:0 2px 10px rgba(79,70,229,.35); }}
  .intent-sub {{ font-size:.76rem; color:var(--muted); margin-top:7px; }}

  /* Navigation Tabs */
  .nav-tabs {{ display:flex; gap:8px; margin-bottom:14px; flex-wrap:wrap; align-items:center; }}
  .tab-btn {{ background:var(--surface); color:#cbd5e1; border:1px solid var(--border); border-radius:10px; padding:8px 16px; font-size:.85rem; font-weight:700; cursor:pointer; }}
  .tab-btn.active {{ background:#263760; border-color:#818cf8; color:#fff; }}
  .tab-right {{ margin-left:auto; display:flex; gap:6px; align-items:center; flex-wrap:wrap; }}
  .day-select {{ background:var(--surface); color:#f8fafc; border:1px solid #3b4f75; border-radius:8px; padding:6px 10px; font-size:.8rem; font-weight:600; }}

  .view-panel {{ display:none; }}
  .view-panel.active {{ display:block; }}

  /* Live 3-Card Hero Grid */
  .live-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(310px,1fr)); gap:12px; margin-bottom:14px; }}
  .live-card {{ background:var(--card); border:1px solid var(--border); border-radius:14px; padding:15px 17px; position:relative; overflow:hidden; }}
  .live-card.state-apex {{ border-color:rgba(253,224,71,.7); background:linear-gradient(145deg,rgba(245,158,11,.14),var(--card)); }}
  .live-card.state-gold {{ border-color:rgba(245,158,11,.6); background:linear-gradient(145deg,rgba(245,158,11,.1),var(--card)); }}
  .live-card.state-good {{ border-color:rgba(16,185,129,.55); background:linear-gradient(145deg,rgba(16,185,129,.1),var(--card)); }}
  .live-card.state-excl {{ border-color:rgba(244,63,94,.65); background:linear-gradient(145deg,rgba(244,63,94,.13),var(--card)); }}
  .card-kicker {{ font-size:.69rem; font-weight:800; text-transform:uppercase; letter-spacing:.07em; color:#38bdf8; margin-bottom:6px; display:flex; justify-content:space-between; align-items:center; }}
  .hora-title {{ font-size:1.35rem; font-weight:800; color:#f8fafc; display:flex; align-items:center; gap:8px; flex-wrap:wrap; }}
  .countdown-big {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:1.55rem; font-weight:800; color:#fde047; margin:6px 0 4px; letter-spacing:.03em; }}
  .prog-track {{ height:7px; background:#0b1120; border-radius:999px; overflow:hidden; margin:8px 0; border:1px solid #263654; }}
  .prog-fill {{ height:100%; background:linear-gradient(90deg,#6366f1,#10b981); transition:width .4s linear; }}
  .card-meta {{ font-size:.78rem; color:#cbd5e1; margin-top:4px; }}
  .next-item {{ background:rgba(11,17,32,.55); border:1px solid #283a5c; border-radius:10px; padding:9px 11px; margin-top:8px; cursor:pointer; transition:border-color .12s; }}
  .next-item:hover {{ border-color:#818cf8; }}
  .next-row {{ display:flex; justify-content:space-between; align-items:center; gap:8px; }}
  .next-cd {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-weight:800; font-size:.88rem; color:#6ee7b7; }}
  .next-cd.apex-cd {{ color:#fde047; }}

  /* 24-Hour Visual Timeline Strip */
  .strip-card {{ background:var(--surface); border:1px solid var(--border); border-radius:14px; padding:13px 16px; margin-bottom:14px; }}
  .strip-hdr {{ display:flex; justify-content:space-between; align-items:center; font-size:.78rem; color:var(--muted); margin-bottom:8px; flex-wrap:wrap; gap:8px; }}
  .legend {{ display:flex; gap:10px; flex-wrap:wrap; font-size:.7rem; }}
  .leg-dot {{ display:inline-block; width:9px; height:9px; border-radius:2px; margin-right:4px; vertical-align:middle; }}
  .timeline-bar {{ position:relative; height:36px; background:#0b1120; border:1px solid #2b3c5e; border-radius:9px; overflow:hidden; }}
  .tl-seg {{ position:absolute; top:3px; bottom:3px; border-radius:4px; cursor:pointer; transition:filter .12s; }}
  .tl-seg:hover {{ filter:brightness(1.25); z-index:4; }}
  .tl-excl {{ background:repeating-linear-gradient(45deg,rgba(244,63,94,.28),rgba(244,63,94,.28) 4px,rgba(244,63,94,.12) 4px,rgba(244,63,94,.12) 8px); top:0; bottom:0; border-radius:0; border-left:1px solid rgba(244,63,94,.4); border-right:1px solid rgba(244,63,94,.4); }}
  .tl-apex {{ background:linear-gradient(180deg,#fde047,#f59e0b); z-index:3; }}
  .tl-gold {{ background:#f59e0b; z-index:2; }}
  .tl-good {{ background:#10b981; z-index:2; }}
  .tl-caution {{ background:#38bdf8; opacity:.75; z-index:2; }}
  .tl-avoid {{ background:#64748b; opacity:.45; z-index:1; }}
  .tl-sunset {{ position:absolute; top:0; bottom:0; width:2px; background:rgba(251,146,60,.8); z-index:5; pointer-events:none; }}
  .tl-now {{ position:absolute; top:-2px; bottom:-2px; width:3px; background:#fff; box-shadow:0 0 10px #fff, 0 0 16px #38bdf8; z-index:6; pointer-events:none; }}
  .tl-axis {{ display:flex; justify-content:space-between; font-size:.69rem; color:var(--muted); margin-top:5px; font-family:ui-monospace,Menlo,monospace; }}

  /* Day Metadata & Slots Table */
  .day-info {{ background:var(--card2); border:1px solid var(--border); border-radius:14px; padding:13px 16px; margin-bottom:14px; }}
  .day-info-top {{ display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:10px; }}
  .day-info h2 {{ margin:0 0 4px; font-size:1.08rem; }}
  .dasa-strip {{ display:flex; flex-wrap:wrap; gap:8px; margin-top:8px; font-size:.74rem; color:#cbd5e1; }}
  .dasa-pill {{ background:rgba(99,102,241,.16); border:1px solid rgba(99,102,241,.35); padding:2px 8px; border-radius:6px; }}
  .alert-bar {{ margin-top:8px; padding:7px 10px; border-radius:8px; background:rgba(245,158,11,.12); border:1px solid rgba(251,191,36,.4); font-size:.76rem; color:#fde68a; display:flex; flex-wrap:wrap; gap:8px; align-items:center; }}
  .alert-chip {{ background:rgba(11,17,32,.75); padding:2px 8px; border-radius:5px; font-weight:700; color:#fef08a; }}
  .excl-row {{ margin-top:8px; padding-top:8px; border-top:1px dashed #2b3c5e; display:flex; flex-wrap:wrap; gap:10px; font-size:.73rem; color:#94a3b8; }}

  .toolbar {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:10px; }}
  .toolbar select {{ background:var(--surface); color:var(--text); border:1px solid #3b4f75; border-radius:8px; padding:6px 9px; font-size:.78rem; }}

  .tbl-card {{ background:var(--card); border:1px solid var(--border); border-radius:14px; overflow:hidden; margin-bottom:16px; }}
  .tbl-wrap {{ overflow-x:auto; }}
  table.slot-tbl {{ width:100%; border-collapse:collapse; font-size:.81rem; }}
  table.slot-tbl th {{ text-align:left; font-size:.69rem; text-transform:uppercase; letter-spacing:.05em; color:var(--muted); background:rgba(11,17,32,.55); padding:9px 11px; border-bottom:1px solid var(--border); }}
  table.slot-tbl td {{ padding:10px 11px; border-bottom:1px solid rgba(39,55,86,.75); vertical-align:top; }}
  table.slot-tbl tr:last-child td {{ border-bottom:none; }}
  .row-now {{ outline:2px solid #38bdf8; background:rgba(56,189,248,.11) !important; }}
  .tier-gold-row {{ background:rgba(245,158,11,.06); }}
  .tier-avoid-row {{ background:rgba(244,63,94,.035); }}

  /* Badges & Chips */
  .pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:.7rem; font-weight:800; text-transform:uppercase; }}
  .tier-gold {{ background:var(--gold-bg); color:var(--gold); border:1px solid rgba(245,158,11,.5); }}
  .tier-good {{ background:var(--good-bg); color:var(--good); border:1px solid rgba(16,185,129,.45); }}
  .tier-caution {{ background:var(--caut-bg); color:var(--caut); border:1px solid rgba(56,189,248,.4); }}
  .tier-avoid {{ background:var(--avoid-bg); color:var(--avoid); border:1px solid rgba(244,63,94,.45); }}
  .rib {{ display:inline-block; font-size:.65rem; font-weight:800; padding:2px 6px; border-radius:5px; margin-right:4px; margin-top:4px; }}
  .rib-apex {{ background:linear-gradient(90deg,#f59e0b,#eab308); color:#0f172a; }}
  .rib-now {{ background:#38bdf8; color:#0b1120; }}
  .rib-best {{ background:rgba(16,185,129,.22); color:#6ee7b7; border:1px solid rgba(16,185,129,.5); }}
  .rib-ovr {{ background:rgba(192,132,252,.22); color:#e9d5ff; border:1px solid rgba(192,132,252,.5); }}
  .rib-night {{ background:#334155; color:#cbd5e1; }}
  .sav {{ display:inline-block; padding:1px 6px; border-radius:5px; font-size:.68rem; font-weight:700; margin-left:3px; }}
  .sav-super {{ background:rgba(16,185,129,.25); color:#6ee7b7; }}
  .sav-high {{ background:rgba(56,189,248,.2); color:#7dd3fc; }}
  .sav-mid {{ background:#2a3b5c; color:#cbd5e1; }}
  .sav-low {{ background:rgba(244,63,94,.16); color:#fda4af; }}
  .v5-chip {{ display:inline-block; font-size:.67rem; font-weight:700; padding:1px 6px; border-radius:5px; margin:0 4px 4px 0; }}
  .v5-hi {{ background:rgba(16,185,129,.22); color:#6ee7b7; border:1px solid rgba(16,185,129,.45); }}
  .v5-mid {{ background:rgba(99,102,241,.2); color:#c7d2fe; border:1px solid rgba(99,102,241,.4); }}
  .v5-lo {{ background:rgba(244,63,94,.16); color:#fda4af; border:1px solid rgba(244,63,94,.35); }}
  .hora-tag {{ display:inline-block; padding:2px 8px; border-radius:6px; font-size:.77rem; font-weight:700; }}
  .hp-top {{ background:rgba(16,185,129,.2); color:#6ee7b7; border:1px solid rgba(16,185,129,.45); }}
  .hp-mid {{ background:rgba(99,102,241,.2); color:#c7d2fe; border:1px solid rgba(99,102,241,.4); }}
  .hp-low {{ background:rgba(148,163,184,.15); color:#cbd5e1; border:1px solid #475569; }}
  .chip {{ display:inline-block; font-size:.66rem; font-weight:700; padding:1px 6px; border-radius:5px; margin:3px 4px 0 0; }}
  .chip-jup {{ background:rgba(250,204,21,.16); color:#fde047; }}
  .chip-abh {{ background:rgba(251,146,60,.2); color:#fdba74; }}
  .chip-dasa {{ background:rgba(168,85,247,.22); color:#e9d5ff; }}
  .chip-yk {{ background:rgba(45,212,191,.18); color:#5eead4; }}
  .dom-chip {{ display:inline-block; font-size:.68rem; font-weight:700; padding:2px 7px; border-radius:6px; margin:0 4px 4px 0; background:#263757; color:#e2e8f0; }}
  .dom-career {{ background:rgba(99,102,241,.26); color:#c7d2fe; }}
  .dom-wealth {{ background:rgba(245,158,11,.22); color:#fde68a; }}
  .dom-property {{ background:rgba(16,185,129,.22); color:#a7f3d0; }}
  .dom-partnerships {{ background:rgba(236,72,153,.22); color:#fbcfe8; }}
  .dom-action {{ background:rgba(249,115,22,.22); color:#fed7aa; }}
  .dom-learning {{ background:rgba(56,189,248,.22); color:#bae6fd; }}
  .dom-vehicles {{ background:rgba(148,163,184,.25); color:#f1f5f9; }}
  .dom-sadhana {{ background:rgba(168,85,247,.22); color:#e9d5ff; }}
  .hi-txt {{ font-size:.74rem; color:#6ee7b7; }}
  .ca-txt {{ font-size:.73rem; color:#fca5a5; }}
  .why-txt {{ font-size:.7rem; color:#93c5fd; margin-top:3px; }}
  .mini {{ font-size:.71rem; color:var(--muted); margin-top:2px; }}
  .chart-line {{ display:none; font-size:.68rem; color:#94a3b8; margin-top:5px; padding-top:4px; border-top:1px dotted #334155; font-family:ui-monospace,Menlo,monospace; }}
  body.show-charts .chart-line {{ display:block; }}

  /* 7-Day Grid & Apex Grid */
  .week-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(310px,1fr)); gap:12px; }}
  .week-card {{ background:var(--card); border:1px solid var(--border); border-radius:13px; padding:14px 16px; cursor:pointer; transition:border-color .14s,transform .12s; }}
  .week-card:hover {{ border-color:#818cf8; transform:translateY(-2px); }}
  .week-card.is-today {{ border-color:#38bdf8; box-shadow:0 0 0 1px rgba(56,189,248,.35); }}
  .week-top {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:6px; gap:8px; }}
  .week-best {{ background:rgba(11,17,32,.6); border:1px solid #2b3e63; border-radius:9px; padding:8px 10px; margin-top:8px; }}

  .apex-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(295px,1fr)); gap:12px; margin-bottom:18px; }}
  .apex-card {{ background:linear-gradient(145deg,rgba(245,158,11,.1),var(--card)); border:1px solid rgba(250,204,21,.42); border-radius:12px; padding:12px 14px; cursor:pointer; }}
  .apex-card:hover {{ border-color:var(--apex); }}
  .y-good {{ color:#34d399; font-weight:700; }} .y-bad {{ color:#fbbf24; font-weight:700; }} .y-veto {{ color:#fb7185; font-weight:700; }}
  .muted {{ color:var(--muted); }}
</style>
</head>
<body>
<div class="app">
  <!-- Top Bar -->
  <header class="topbar">
    <div class="brand">
      <h1>🪐 Personal Muhurta Today Dashboard <span style="font-size:.7rem;background:#312e81;color:#c7d2fe;padding:2px 8px;border-radius:999px;">V5 LIVE</span></h1>
      <div class="brand-sub">{city} · Pushya Paksha · D2(US)/D4/D9/D10(5–8) · Dataset: {range_lbl}</div>
    </div>
    <div class="clock-box">
      <div class="live-clock">
        <div class="clock-time"><span class="live-dot" id="clockDot"></span><span id="clockTime">--:--:--</span> <span style="font-size:.72rem;color:#94a3b8;">IST</span></div>
        <div class="clock-date" id="clockDate">Loading IST clock...</div>
      </div>
      <button class="btn" id="btnSim" onclick="toggleSim()">⏱ Simulate Time</button>
      <button class="btn btn-primary" onclick="downloadActiveIcs()">📅 Download .ics</button>
    </div>
  </header>

  <!-- Optional Time Simulator Bar -->
  <div class="sim-bar" id="simBar">
    <strong>⏱ Time-Travel Simulator (IST):</strong>
    <input type="date" id="simDate">
    <input type="time" id="simTime" value="21:30">
    <button class="btn btn-primary" onclick="applySim()">Apply Simulated Time</button>
    <button class="btn" onclick="quickSim('2027-01-02','21:35')">Try Jan 2 Prime Apex</button>
    <button class="btn" onclick="quickSim('2026-12-31','20:30')">Try Dec 31 Evening</button>
    <button class="btn" onclick="clearSim()">↺ Back to Live IST</button>
  </div>

  <!-- Task-Intent Pill Switcher -->
  <section class="intent-wrap">
    <div class="intent-top">
      <span class="intent-lbl">🎯 Intent:</span>
      <div id="intentPills" style="display:flex;flex-wrap:wrap;gap:6px;"></div>
    </div>
    <div class="intent-sub" id="intentDesc"></div>
  </section>

  <!-- Navigation Tabs + Day Picker -->
  <nav class="nav-tabs">
    <button class="tab-btn active" id="tabToday" onclick="switchTab('today')">📍 Today Dashboard</button>
    <button class="tab-btn" id="tabWeek" onclick="switchTab('week')">📆 7-Day Planner</button>
    <button class="tab-btn" id="tabRadar" onclick="switchTab('radar')">🏆 Apex Radar &amp; Top 25</button>
    <div class="tab-right">
      <button class="btn" onclick="stepDay(-1)">← Prev</button>
      <select class="day-select" id="dayPicker" onchange="selectDay(this.value)"></select>
      <button class="btn" onclick="jumpToday()">Today</button>
      <button class="btn" onclick="stepDay(1)">Next →</button>
    </div>
  </nav>

  <!-- VIEW 1: TODAY DASHBOARD -->
  <section class="view-panel active" id="view-today">
    <div class="live-grid">
      <div class="live-card" id="cardHora"></div>
      <div class="live-card" id="cardNow"></div>
      <div class="live-card" id="cardNext"></div>
    </div>

    <div class="strip-card">
      <div class="strip-hdr">
        <strong id="stripTitle">24-Hour Vedic Day Timeline (Sunrise → Next Sunrise)</strong>
        <div class="legend">
          <span><span class="leg-dot" style="background:#fde047;"></span>Apex</span>
          <span><span class="leg-dot" style="background:#f59e0b;"></span>Gold</span>
          <span><span class="leg-dot" style="background:#10b981;"></span>Good</span>
          <span><span class="leg-dot" style="background:#38bdf8;"></span>Caution</span>
          <span><span class="leg-dot" style="background:#f43f5e;"></span>Exclusion</span>
          <span><span class="leg-dot" style="background:#fb923c;"></span>Sunset</span>
        </div>
      </div>
      <div class="timeline-bar" id="timelineBar"></div>
      <div class="tl-axis" id="timelineAxis"></div>
    </div>

    <div class="day-info" id="dayInfoCard"></div>

    <div class="toolbar">
      <select id="fTier" onchange="renderDaySlots()">
        <option value="ALL">All Tiers</option>
        <option value="GOLD_GOOD">Gold + Good Only</option>
        <option value="APEX">🏆 Prime Apex Only</option>
        <option value="Gold">Gold</option>
        <option value="Good">Good</option>
        <option value="OVERRIDE">⚡ Chart Overrides</option>
      </select>
      <select id="fSort" onchange="renderDaySlots()">
        <option value="chrono">Order: Chronological</option>
        <option value="rank">Order: Best Ranked First</option>
      </select>
      <button class="btn" id="btnNight" onclick="toggleNight()">🌙 Show Late Night</button>
      <button class="btn" id="btnCharts" onclick="toggleCharts()">🗺 D1 &amp; V5 Charts</button>
      <span class="mini" id="slotVisCount" style="margin-left:auto;"></span>
    </div>

    <div class="tbl-card">
      <div class="tbl-wrap">
        <table class="slot-tbl">
          <thead>
            <tr>
              <th>Time &amp; Rising Lagna</th>
              <th>Exact Hora &amp; Karana</th>
              <th>Intent Score &amp; V3 / V4</th>
              <th>V5 Live Vargas &amp; Chart Audit</th>
              <th>16-Varga Domains</th>
            </tr>
          </thead>
          <tbody id="daySlotsBody"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- VIEW 2: 7-DAY PLANNER -->
  <section class="view-panel" id="view-week">
    <div style="margin-bottom:10px;font-size:.86rem;color:#cbd5e1;" id="weekHdr"></div>
    <div class="week-grid" id="weekGrid"></div>
  </section>

  <!-- VIEW 3: APEX RADAR & FULL LEADERBOARD -->
  <section class="view-panel" id="view-radar">
    <h3 style="margin:0 0 10px;color:#fde047;">🏆 All Prime Apex Hora Windows (V3 10/10 Gold + V4 8–10/10 Strong)</h3>
    <div class="apex-grid" id="apexGrid"></div>
    <div class="tbl-card">
      <div style="padding:12px 16px;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
        <strong id="lbTitle">🏅 Top 25 Ranked Waking Hora Windows</strong>
        <span class="mini">Click any row to open that day in Today View</span>
      </div>
      <div class="tbl-wrap">
        <table class="slot-tbl">
          <thead>
            <tr><th>Rank</th><th>Date</th><th>Time (IST)</th><th>Rising Lagna</th><th>Hora &amp; Karana</th><th>Live V5 (D9·D10·D2)</th><th>Tier</th><th>Intent Score</th></tr>
          </thead>
          <tbody id="lbBody"></tbody>
        </table>
      </div>
    </div>
  </section>
</div>

<script>
const DATA = {data_json};
const INTENTS = DATA.intents;
const DAYS = DATA.days;
const DAY_MAP = Object.fromEntries(DAYS.map((d, i) => [d.date_iso, i]));
const TZ_OFF_MIN = Math.round((DATA.meta.tz_offset_hours || 5.5) * 60);

let currentIntent = DATA.meta.default_intent || 'general';
let selectedDateIso = DAYS[0].date_iso;
let showNight = false;
let horaMode = DATA.meta.hora_mode || 'equal'; // 'equal' = JHora Hora Lord, 'mahakala' = Day/Night 1/12th
let simIstMs = null; // null = Live IST; otherwise simulated epoch ms representing IST wall clock

const PLANET_ICON = {{ Sun:'☀️', Moon:'🌙', Mars:'♂️', Mercury:'☿️', Jupiter:'♃', Venus:'♀️', Saturn:'♄' }};
const TIER_ORD = {{ Gold:4, Good:3, Caution:2, Avoid:1 }};

function esc(s) {{
  return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
}}

/* Get current wall-clock date/time in configured timezone (IST = UTC+5:30) */
function getNowParts() {{
  const wallMs = simIstMs !== null ? simIstMs : (Date.now() + TZ_OFF_MIN * 60000);
  const d = new Date(wallMs);
  const yyyy = d.getUTCFullYear();
  const mm = String(d.getUTCMonth() + 1).padStart(2, '0');
  const dd = String(d.getUTCDate()).padStart(2, '0');
  const hh = d.getUTCHours(), mi = d.getUTCMinutes(), ss = d.getUTCSeconds();
  return {{
    wallMs,
    iso: `${{yyyy}}-${{mm}}-${{dd}}`,
    hh, mi, ss,
    minOfDay: hh * 60 + mi + ss / 60.0,
    hhmmss: `${{String(hh).padStart(2,'0')}}:${{String(mi).padStart(2,'0')}}:${{String(ss).padStart(2,'0')}}`,
    prettyDate: d.toLocaleDateString('en-US', {{ weekday:'short', month:'short', day:'numeric', year:'numeric', timeZone:'UTC' }})
  }};
}}

/* Resolve which Vedic day owns `now`: before today's sunrise belongs to yesterday's Vedic day (+1440 min) */
function resolveVedicNow(now) {{
  let idx = DAY_MAP[now.iso];
  if (idx !== undefined) {{
    const dayObj = DAYS[idx];
    if (now.minOfDay < dayObj.sr_min && idx > 0) {{
      return {{ dayIdx: idx - 1, day: DAYS[idx - 1], relMin: now.minOfDay + 1440, inRange: true }};
    }}
    return {{ dayIdx: idx, day: dayObj, relMin: now.minOfDay, inRange: true }};
  }}
  // Check if just after last day's midnight before next sunrise
  const last = DAYS[DAYS.length - 1];
  const lastNext = new Date(Date.parse(last.date_iso + 'T00:00:00Z') + 86400000).toISOString().slice(0, 10);
  if (now.iso === lastNext && now.minOfDay < (last.next_sr_min - 1440)) {{
    return {{ dayIdx: DAYS.length - 1, day: last, relMin: now.minOfDay + 1440, inRange: true }};
  }}
  return {{ dayIdx: 0, day: DAYS[0], relMin: DAYS[0].sr_min + 60, inRange: false }};
}}

function fmtCountdown(sec) {{
  if (sec <= 0) return '00:00:00';
  sec = Math.floor(sec);
  const d = Math.floor(sec / 86400);
  const h = Math.floor((sec % 86400) / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  const hms = `${{String(h).padStart(2,'0')}}:${{String(m).padStart(2,'0')}}:${{String(s).padStart(2,'0')}}`;
  return d > 0 ? `${{d}}d ${{hms}}` : hms;
}}

function fmtMinHHMM(min) {{
  const off = Math.floor(min / 1440);
  const m = Math.round(min % 1440);
  const hh = String(Math.floor(m / 60) % 24).padStart(2, '0');
  const mm = String(m % 60).padStart(2, '0');
  return `${{hh}}:${{mm}}${{off > 0 ? ' (+1)' : ''}}`;
}}

function slotEpochMs(dateIso, relMin) {{
  return Date.parse(dateIso + 'T00:00:00Z') + relMin * 60000;
}}

function slotRankSort(a, b) {{
  const ap = (b.is_apex ? 1 : 0) - (a.is_apex ? 1 : 0);
  if (ap !== 0) return ap;
  const ta = TIER_ORD[a.tier] || 0, tb = TIER_ORD[b.tier] || 0;
  if (currentIntent !== 'sadhana_study' && tb !== ta) return tb - ta;
  const sa = a.intents[currentIntent].score, sb = b.intents[currentIntent].score;
  if (sb !== sa) return sb - sa;
  if (b.v4 !== a.v4) return b.v4 - a.v4;
  return b.dur_m - a.dur_m;
}}

function getDayRankedSlots(day) {{
  const wakes = day.slots.filter(s => !s.is_night).slice().sort(slotRankSort);
  const rankMap = new Map();
  wakes.forEach((s, i) => rankMap.set(s, i + 1));
  return {{ wakes, rankMap }};
}}

/* Build Intent Pills & Day Picker */
function initChrome() {{
  const pillBox = document.getElementById('intentPills');
  pillBox.innerHTML = Object.entries(INTENTS).map(([k, m]) =>
    `<button class="intent-pill ${{k === currentIntent ? 'active' : ''}}" data-intent="${{k}}" onclick="setIntent('${{k}}')">${{esc(m.short)}} <span style="opacity:.75;font-weight:500;">(${{esc(m.varga)}})</span></button>`
  ).join('');
  updateIntentDesc();

  const picker = document.getElementById('dayPicker');
  picker.innerHTML = DAYS.map(d => `<option value="${{d.date_iso}}">${{esc(d.full_date)}}</option>`).join('');

  // Auto-select current Vedic day if inside dataset
  const vn = resolveVedicNow(getNowParts());
  selectedDateIso = vn.day.date_iso;
  picker.value = selectedDateIso;

  document.getElementById('simDate').min = DAYS[0].date_iso;
  document.getElementById('simDate').max = DAYS[DAYS.length - 1].date_iso;
  document.getElementById('simDate').value = selectedDateIso;
}}

function updateIntentDesc() {{
  const m = INTENTS[currentIntent];
  document.getElementById('intentDesc').innerHTML = `<strong>${{esc(m.label)}}:</strong> ${{esc(m.tattva)}} — ${{esc(m.desc)}}`;
}}

function setIntent(k) {{
  currentIntent = k;
  document.querySelectorAll('.intent-pill').forEach(el => el.classList.toggle('active', el.dataset.intent === k));
  updateIntentDesc();
  renderAll();
}}

function switchTab(tab) {{
  ['today','week','radar'].forEach(t => {{
    document.getElementById('view-' + t).classList.toggle('active', t === tab);
    document.getElementById('tab' + t[0].toUpperCase() + t.slice(1)).classList.toggle('active', t === tab);
  }});
}}

function selectDay(iso) {{
  if (DAY_MAP[iso] === undefined) return;
  selectedDateIso = iso;
  document.getElementById('dayPicker').value = iso;
  renderAll();
}}

function stepDay(delta) {{
  const cur = DAY_MAP[selectedDateIso] || 0;
  const nxt = Math.max(0, Math.min(DAYS.length - 1, cur + delta));
  selectDay(DAYS[nxt].date_iso);
}}

function jumpToday() {{
  const vn = resolveVedicNow(getNowParts());
  selectDay(vn.day.date_iso);
  switchTab('today');
}}

function openDayInToday(iso) {{
  selectDay(iso);
  switchTab('today');
  window.scrollTo({{ top: 0, behavior: 'smooth' }});
}}

function toggleHoraMode() {{
  horaMode = (horaMode === 'equal') ? 'mahakala' : 'equal';
  tickLive();
}}

function toggleNight() {{
  showNight = !showNight;
  document.getElementById('btnNight').classList.toggle('active', showNight);
  renderDaySlots();
}}

function toggleCharts() {{
  document.body.classList.toggle('show-charts');
  document.getElementById('btnCharts').classList.toggle('active');
}}

/* Clock Simulator */
function toggleSim() {{
  document.getElementById('simBar').classList.toggle('open');
  document.getElementById('btnSim').classList.toggle('active');
}}
function applySim() {{
  const dv = document.getElementById('simDate').value;
  const tv = document.getElementById('simTime').value || '12:00';
  if (!dv) return;
  simIstMs = Date.parse(`${{dv}}T${{tv}}:00Z`);
  const vn = resolveVedicNow(getNowParts());
  selectedDateIso = vn.day.date_iso;
  document.getElementById('dayPicker').value = selectedDateIso;
  renderAll();
}}
function quickSim(dv, tv) {{
  document.getElementById('simDate').value = dv;
  document.getElementById('simTime').value = tv;
  applySim();
}}
function clearSim() {{
  simIstMs = null;
  jumpToday();
}}

/* Live Tick (runs every 1s) */
function tickLive() {{
  const now = getNowParts();
  document.getElementById('clockTime').textContent = now.hhmmss;
  const dot = document.getElementById('clockDot');
  dot.classList.toggle('sim-dot', simIstMs !== null);
  const vn = resolveVedicNow(now);
  const vTag = vn.inRange ? `Vedic Day: ${{vn.day.full_date}}` : `Outside dataset (viewing ${{selectedDateIso}})`;
  document.getElementById('clockDate').textContent = `${{simIstMs !== null ? '[SIM] ' : ''}}${{now.prettyDate}} · ${{vTag}}`;

  renderLiveCards(now, vn);
  updateTimelineNeedle(now, vn);
}}

function renderLiveCards(now, vn) {{
  const vDay = vn.day;
  const rel = vn.relMin;

  // 1. Active Planetary Hora Card (Supports BOTH JHora Equal Hora & Mahakala Hora)
  const eqList = vDay.horas;
  const mkList = vDay.horas_mahakala || vDay.horas;
  const primaryList = horaMode === 'mahakala' ? mkList : eqList;
  const altList = horaMode === 'mahakala' ? eqList : mkList;

  const findH = (lst) => lst.find(h => rel >= h.start_min && rel < h.end_min) || (rel < lst[0].start_min ? lst[0] : lst[lst.length - 1]);
  const curH = findH(primaryList);
  const altH = findH(altList);
  const hIdx = primaryList.indexOf(curH);
  const nextDayList = vn.dayIdx + 1 < DAYS.length ? (horaMode === 'mahakala' ? (DAYS[vn.dayIdx + 1].horas_mahakala || DAYS[vn.dayIdx + 1].horas) : DAYS[vn.dayIdx + 1].horas) : null;
  const nxtH = primaryList[hIdx + 1] || (nextDayList ? nextDayList[0] : null);

  const remSecH = Math.max(0, (curH.end_min - rel) * 60);
  const pctH = Math.max(0, Math.min(100, ((rel - curH.start_min) / Math.max(1, curH.end_min - curH.start_min)) * 100));
  const hBadges = (curH.is_dasa ? '<span class="chip chip-dasa">⚡ Active Dasa</span>' : '') +
                  (curH.is_yk ? '<span class="chip chip-yk">★ Yogakaraka</span>' : '');
  const modeTitle = horaMode === 'mahakala' ? 'Mahakala Hora (Day/Night)' : 'JHora Hora Lord (Equal 1h)';
  const altLabel = horaMode === 'mahakala' ? 'JHora Hora (Equal)' : 'Mahakala Hora';

  document.getElementById('cardHora').innerHTML = `
    <div class="card-kicker">
      <span>${{modeTitle}}</span>
      <span><button class="btn" style="padding:2px 7px;font-size:.66rem;" onclick="toggleHoraMode()" title="Switch between JHora Equal Hora and Mahakala Day/Night Hora">⇄ ${{horaMode === 'mahakala' ? 'Switch to Equal' : 'Switch to Mahakala'}}</button></span>
    </div>
    <div class="hora-title">${{PLANET_ICON[curH.lord] || '🪐'}} ${{esc(curH.lord)}} Hora <span style="font-size:.76rem;color:#93c5fd;font-weight:700;">${{esc(curH.label)}} · ${{fmtMinHHMM(curH.start_min)}}–${{fmtMinHHMM(curH.end_min)}}</span> ${{hBadges}}</div>
    <div class="countdown-big">${{vn.inRange ? fmtCountdown(remSecH) : '—'}} <span style="font-size:.76rem;color:#94a3b8;font-weight:500;">remaining</span></div>
    <div class="prog-track"><div class="prog-fill" style="width:${{pctH.toFixed(1)}}%"></div></div>
    <div class="card-meta">Natal Power: <strong>${{esc(curH.note)}}</strong></div>
    <div class="card-meta">Next: <strong>${{nxtH ? (PLANET_ICON[nxtH.lord] + ' ' + nxtH.lord + ' (' + nxtH.label + ') at ' + fmtMinHHMM(curH.end_min)) : 'Next Sunrise'}}</strong></div>
    <div class="card-meta" style="color:#93c5fd;margin-top:5px;padding-top:5px;border-top:1px dotted #33486e;">${{altLabel}}: <strong>${{PLANET_ICON[altH.lord] || ''}} ${{esc(altH.lord)}}</strong> (${{esc(altH.label)}} · ${{fmtMinHHMM(altH.start_min)}}–${{fmtMinHHMM(altH.end_min)}})</div>
  `;

  // 2. Right-Now Window Status Card
  const cardNow = document.getElementById('cardNow');
  cardNow.className = 'live-card';
  const curExcl = vDay.exclusions.find(e => rel >= e.start_min && rel < e.end_min);
  const curSlot = vDay.slots.find(s => rel >= s.start_min && rel < s.end_min);

  if (curExcl) {{
    cardNow.classList.add('state-excl');
    const remE = Math.max(0, (curExcl.end_min - rel) * 60);
    cardNow.innerHTML = `
      <div class="card-kicker" style="color:#fda4af;"><span>⛔ Right Now — Exclusion Active</span><span>${{esc(curExcl.label)}}</span></div>
      <div class="hora-title" style="color:#fecdd3;">${{esc(curExcl.name)}}</div>
      <div class="countdown-big" style="color:#fb7185;">${{fmtCountdown(remE)}} <span style="font-size:.76rem;color:#fda4af;font-weight:500;">until clear</span></div>
      <div class="card-meta">Hold new starts, launches, and commitments until ${{fmtMinHHMM(curExcl.end_min)}} IST. Use this window for prep, testing, or routine work.</div>
    `;
  }} else if (curSlot) {{
    const sc = curSlot.intents[currentIntent].score;
    const stCls = curSlot.is_apex ? 'state-apex' : (curSlot.tier === 'Gold' ? 'state-gold' : (curSlot.tier === 'Good' ? 'state-good' : ''));
    if (stCls) cardNow.classList.add(stCls);
    const remS = Math.max(0, (curSlot.end_min - rel) * 60);
    const statusLbl = curSlot.is_apex ? '🏆 PRIME APEX WINDOW LIVE' : (curSlot.tier === 'Gold' ? '★ GOLD WINDOW LIVE' : (curSlot.tier === 'Good' ? '✓ GOOD WINDOW LIVE' : `${{curSlot.tier.toUpperCase()}} WINDOW`));
    cardNow.innerHTML = `
      <div class="card-kicker"><span>${{statusLbl}}</span><span>${{esc(curSlot.time_str)}}</span></div>
      <div class="hora-title">${{esc(curSlot.lagna_name)}} <span class="sav sav-high">SAV ${{curSlot.sav}}</span> <span style="font-size:.95rem;color:#fde047;">${{sc.toFixed(1)}}/25</span></div>
      <div class="countdown-big">${{fmtCountdown(remS)}} <span style="font-size:.76rem;color:#94a3b8;font-weight:500;">window left</span></div>
      <div class="card-meta">Karana: <strong>${{esc(curSlot.kar)}}</strong> · V3 ${{curSlot.v3}}/10 (${{curSlot.tier}}) · V4 ${{curSlot.v4}}/10 · D9:${{curSlot.v5.D9.lagna}}(${{curSlot.v5.D9.score}}) D10:${{curSlot.v5.D10.lagna}}(${{curSlot.v5.D10.score}})</div>
      <div class="card-meta" style="color:#6ee7b7;">${{curSlot.vetoes.length ? ('⚠ Veto: ' + esc(curSlot.vetoes.join(', '))) : esc(curSlot.hi.slice(0,2).join(' · ') || 'Clean Panchaka Rahita window')}}</div>
    `;
  }} else {{
    cardNow.innerHTML = `
      <div class="card-kicker"><span>⏸ Right Now — Between Muhurta Windows</span><span>${{esc(vDay.full_date)}}</span></div>
      <div class="hora-title" style="font-size:1.15rem;">Standard / Non-Panchaka Time</div>
      <div class="card-meta" style="margin-top:8px;">No Panchaka Rahita window is active at this minute. Focus on preparation, execution of ongoing work, or wait for the next ranked window on the right →</div>
      <div class="card-meta">Day Yoga: <strong class="y-${{vDay.yoga_status.toLowerCase()}}">${{esc(vDay.yoga)}}</strong> · Moon: <strong>${{esc(vDay.moon_hdr)}}</strong></div>
    `;
  }}

  // 3. Next Best Window Countdowns (across all 34 days from `now.wallMs`)
  let nextGood = null, nextGold = null, nextApex = null;
  for (const d of DAYS) {{
    for (const s of d.slots) {{
      if (s.is_night) continue;
      const sMs = slotEpochMs(d.date_iso, s.start_min);
      if (sMs <= now.wallMs) continue;
      if (!nextGood && (s.tier === 'Gold' || s.tier === 'Good')) nextGood = {{ d, s, sMs }};
      if (!nextGold && s.tier === 'Gold') nextGold = {{ d, s, sMs }};
      if (!nextApex && s.is_apex) nextApex = {{ d, s, sMs }};
      if (nextGood && nextGold && nextApex) break;
    }}
    if (nextGood && nextGold && nextApex) break;
  }}

  function nextBlock(label, item, isApex) {{
    if (!item) return `<div class="next-item"><div class="mini">${{label}}: None remaining in dataset</div></div>`;
    const cd = fmtCountdown((item.sMs - now.wallMs) / 1000);
    const sc = item.s.intents[currentIntent].score;
    return `
      <div class="next-item" onclick="openDayInToday('${{item.d.date_iso}}')">
        <div class="next-row">
          <strong style="font-size:.78rem;">${{label}}</strong>
          <span class="next-cd ${{isApex ? 'apex-cd' : ''}}">in ${{cd}}</span>
        </div>
        <div class="mini" style="color:#e2e8f0;margin-top:3px;">
          <strong>${{esc(item.d.full_date)}}</strong> · ${{esc(item.s.time_str)}} · ${{esc(item.s.lagna_short)}}(SAV ${{item.s.sav}}) · ${{esc(item.s.hora_lord)}} Hora · <strong>${{sc.toFixed(1)}}/25</strong>
        </div>
      </div>`;
  }}

  document.getElementById('cardNext').innerHTML = `
    <div class="card-kicker"><span>⏳ Next Waking Windows (${{esc(INTENTS[currentIntent].short)}})</span><span>Click to jump</span></div>
    ${{nextBlock('✓ Next Good/Gold', nextGood, false)}}
    ${{nextGold && (!nextGood || nextGold.sMs !== nextGood.sMs) ? nextBlock('★ Next Gold', nextGold, false) : ''}}
    ${{nextBlock('🏆 Next Prime Apex', nextApex, true)}}
  `;
}}

function renderTimeline() {{
  const d = DAYS[DAY_MAP[selectedDateIso]];
  const span = d.next_sr_min - d.sr_min;
  const pct = m => Math.max(0, Math.min(100, ((m - d.sr_min) / span) * 100));

  document.getElementById('stripTitle').textContent = `24-Hour Vedic Day Timeline — ${{d.full_date}} (Sunrise ${{d.sr}} → Next Sunrise)`;

  let segs = '';
  for (const e of d.exclusions) {{
    const l = pct(e.start_min), r = pct(e.end_min);
    if (r > l) segs += `<div class="tl-seg tl-excl" style="left:${{l}}%;width:${{r - l}}%;" title="${{esc(e.name)}} (${{esc(e.label)}})"></div>`;
  }}
  d.slots.forEach((s, idx) => {{
    const l = pct(s.start_min), r = pct(s.end_min);
    const cls = s.is_apex ? 'tl-apex' : ('tl-' + s.tier.toLowerCase());
    const sc = s.intents[currentIntent].score;
    segs += `<div class="tl-seg ${{cls}}" style="left:${{l}}%;width:${{Math.max(.5, r - l)}}%;" onclick="scrollSlot(${{idx}})" title="${{esc(s.time_str)}} · ${{esc(s.lagna_name)}} · ${{esc(s.hora_lord)}} Hora · ${{s.tier}} (${{sc.toFixed(1)}}/25)"></div>`;
  }});
  segs += `<div class="tl-sunset" style="left:${{pct(d.ss_min)}}%;" title="Sunset ${{d.ss}}"></div>`;
  segs += `<div class="tl-now" id="tlNowNeedle" style="display:none;"></div>`;
  document.getElementById('timelineBar').innerHTML = segs;

  const mid1 = d.sr_min + span * 0.25, mid2 = d.sr_min + span * 0.5, mid3 = d.sr_min + span * 0.75;
  document.getElementById('timelineAxis').innerHTML =
    `<span>☀ ${{d.sr}}</span><span>${{fmtMinHHMM(mid1)}}</span><span>🌇 ${{d.ss}}</span><span>${{fmtMinHHMM(mid3)}}</span><span>☀ ${{fmtMinHHMM(d.next_sr_min)}}</span>`;
}}

function updateTimelineNeedle(now, vn) {{
  const needle = document.getElementById('tlNowNeedle');
  if (!needle) return;
  if (vn.inRange && vn.day.date_iso === selectedDateIso) {{
    const d = vn.day;
    const p = Math.max(0, Math.min(100, ((vn.relMin - d.sr_min) / (d.next_sr_min - d.sr_min)) * 100));
    needle.style.left = p + '%';
    needle.style.display = 'block';
  }} else {{
    needle.style.display = 'none';
  }}
}}

function scrollSlot(idx) {{
  const row = document.getElementById('slot-row-' + idx);
  if (row) {{
    row.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
  }} else if (!showNight) {{
    toggleNight();
    setTimeout(() => {{
      const r2 = document.getElementById('slot-row-' + idx);
      if (r2) r2.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
    }}, 50);
  }}
}}

function renderDayInfo() {{
  const d = DAYS[DAY_MAP[selectedDateIso]];
  const {{ wakes }} = getDayRankedSlots(d);
  const top = wakes[0];
  const yCls = 'y-' + d.yoga_status.toLowerCase();
  const alertHtml = d.alerts.length
    ? `<div class="alert-bar"><strong>⚡ Sensitive Natal Transits (±3°):</strong> ${{d.alerts.map(a => `<span class="alert-chip">${{esc(a)}}</span>`).join('')}}</div>`
    : '';
  const exclHtml = d.exclusions.map(e => `<span><strong>${{esc(e.name)}}:</strong> ${{esc(e.label)}}</span>`).join('');
  const bestHtml = top
    ? `<div style="text-align:right;font-size:.8rem;"><div style="color:#6ee7b7;font-weight:800;">★ Best Today (${{esc(INTENTS[currentIntent].short)}}): ${{top.intents[currentIntent].score.toFixed(1)}}/25</div><div>${{esc(top.time_str)}} · ${{esc(top.lagna_short)}} · ${{esc(top.hora_lord)}} Hora</div></div>`
    : '<div class="mini">No waking Panchaka Rahita windows</div>';

  document.getElementById('dayInfoCard').innerHTML = `
    <div class="day-info-top">
      <div>
        <h2>${{esc(d.full_date)}} <span style="font-size:.74rem;background:#263759;padding:2px 8px;border-radius:6px;margin-left:6px;">Vara: ${{esc(d.vara_lord)}}</span></h2>
        <div class="mini" style="font-size:.8rem;color:#cbd5e1;">
          ☀ ${{d.sr}} – ${{d.ss}} · Moon: <strong>${{esc(d.moon_hdr)}}</strong> · Sunrise: ${{esc(d.sunrise_tithi)}} · ${{esc(d.sunrise_nak)}} · Yoga: <span class="${{yCls}}">${{esc(d.yoga)}}</span>
        </div>
      </div>
      ${{bestHtml}}
    </div>
    <div class="dasa-strip">
      <span class="dasa-pill">Vimsottari: <strong>${{esc(d.dasas.vimsottari || '—')}}</strong></span>
      <span class="dasa-pill">Ashtottari: <strong>${{esc(d.dasas.ashtottari || '—')}}</strong></span>
      <span class="dasa-pill">Moola: <strong>${{esc(d.dasas.moola || '—')}}</strong></span>
      <span class="dasa-pill">Sudasa: <strong>${{esc(d.dasas.sudasa || '—')}}</strong></span>
    </div>
    ${{alertHtml}}
    <div class="excl-row"><span><strong>Exclusions:</strong></span>${{exclHtml}}</div>
  `;
}}

function renderDaySlots() {{
  const d = DAYS[DAY_MAP[selectedDateIso]];
  const tierF = document.getElementById('fTier').value;
  const sortMode = document.getElementById('fSort').value;
  const {{ rankMap }} = getDayRankedSlots(d);
  const vn = resolveVedicNow(getNowParts());

  let list = d.slots.map((s, origIdx) => ({{ s, origIdx, rk: rankMap.get(s) || 999 }}));
  list = list.filter(({{ s }}) => {{
    if (s.is_night && !showNight) return false;
    if (tierF === 'APEX') return s.is_apex;
    if (tierF === 'GOLD_GOOD') return s.tier === 'Gold' || s.tier === 'Good';
    if (tierF === 'OVERRIDE') return s.is_override;
    if (tierF !== 'ALL') return s.tier === tierF;
    return true;
  }});

  if (sortMode === 'rank') {{
    list.sort((a, b) => {{
      if (a.s.is_night !== b.s.is_night) return a.s.is_night ? 1 : -1;
      return slotRankSort(a.s, b.s);
    }});
  }}

  document.getElementById('slotVisCount').textContent = `Showing ${{list.length}} of ${{d.slots.length}} Hora slots`;

  const body = document.getElementById('daySlotsBody');
  if (!list.length) {{
    body.innerHTML = '<tr><td colspan="5" style="text-align:center;color:#94a3b8;padding:18px;">No slots match current filter on this day.</td></tr>';
    return;
  }}

  body.innerHTML = list.map(({{ s, origIdx, rk }}) => {{
    const isLiveNow = vn.inRange && vn.day.date_iso === d.date_iso && vn.relMin >= s.start_min && vn.relMin < s.end_min;
    const savCls = s.sav >= 33 ? 'sav-super' : (s.sav >= 29 ? 'sav-high' : (s.sav >= 26 ? 'sav-mid' : 'sav-low'));
    const hpCls = s.hp === 2 ? 'hp-top' : (s.hp === 1 ? 'hp-mid' : 'hp-low');
    const ic = s.intents[currentIntent];

    let ribs = '';
    if (isLiveNow) ribs += '<span class="rib rib-now">● LIVE NOW</span>';
    if (s.is_apex) ribs += '<span class="rib rib-apex">🏆 PRIME APEX</span>';
    if (s.is_override) ribs += '<span class="rib rib-ovr">⚡ OVERRIDE</span>';
    if (rk === 1 && !s.is_night && (s.tier === 'Gold' || s.tier === 'Good')) ribs += '<span class="rib rib-best">★ #1 TODAY</span>';
    if (s.is_night) ribs += '<span class="rib rib-night">🌙 Late Night</span>';

    const boosts = (s.jb ? '<span class="chip chip-jup">♃ Jup→Lag</span>' : '') +
                   (s.abh ? '<span class="chip chip-abh">☀ Abhijit</span>' : '') +
                   (s.is_dasa_hora ? '<span class="chip chip-dasa">⚡ Active Dasa</span>' : (s.is_yk_hora ? `<span class="chip chip-yk">★ ${{s.hora_lord}} YK</span>` : ''));

    const v5Html = ['D9','D10','D2','D4'].map(vk => {{
      const vd = s.v5[vk];
      const vc = vd.score >= 4 ? 'v5-hi' : (vd.score >= 2 ? 'v5-mid' : 'v5-lo');
      return `<span class="v5-chip ${{vc}}" title="${{esc(vd.mini)}}">${{vk}}:${{vd.lagna}} ${{vd.score}}/5</span>`;
    }}).join('');
    const v5Full = ['D9','D10','D2','D4'].map(vk => `${{vk}}(${{s.v5[vk].lagna}}): ${{s.v5[vk].mini}}`).join(' | ');
    const domHtml = s.domains.length
      ? s.domains.map(([dk, dl]) => `<span class="dom-chip dom-${{dk}}">${{esc(dl)}}</span>`).join('')
      : '<span class="mini">General Routine</span>';

    return `
      <tr id="slot-row-${{origIdx}}" class="tier-${{s.tier.toLowerCase()}}-row ${{isLiveNow ? 'row-now' : ''}}">
        <td>
          <div style="font-weight:800;font-size:.9rem;">${{esc(s.time_str)}}</div>
          <div class="mini" style="color:#cbd5e1;">${{s.dur_m}}m · <strong>${{esc(s.lagna_name)}}</strong> <span class="sav ${{savCls}}">SAV ${{s.sav}}</span></div>
          <div>${{ribs}}</div>
          ${{s.alerts.length ? `<div style="font-size:.69rem;color:#fde047;margin-top:4px;font-weight:700;">⚡ ${{esc(s.alerts[0])}}</div>` : ''}}
        </td>
        <td>
          <div class="hora-tag ${{hpCls}}">${{PLANET_ICON[s.hora_lord] || ''}} ${{esc(s.hora_lord)}} Hora · H${{s.hora_h}}</div>
          <div class="mini">${{esc(s.hora_num_lbl)}} · ${{esc(s.hora_note)}}</div>
          <div class="mini" style="color:#e2e8f0;margin-top:3px;">Karana: <strong>${{esc(s.kar)}}</strong> (${{esc(s.klord)}})</div>
          <div>${{boosts}}</div>
        </td>
        <td>
          <div style="font-weight:800;font-size:.9rem;color:#f8fafc;">${{!s.is_night ? `#${{rk}} · ` : ''}}${{ic.score.toFixed(1)}}/25</div>
          <div style="margin-top:3px;"><span class="pill tier-${{s.tier.toLowerCase()}}">${{s.tier}}</span> <span class="mini" style="color:#c7d2fe;font-weight:700;">V4 ${{s.v4}}/10</span></div>
          <div class="mini">V3:${{s.v3}}/10 · M${{s.mp}}S${{s.sp}}B${{s.bp}}K${{s.kp}}H${{s.hp}}</div>
          ${{ic.why.length ? `<div class="why-txt">${{esc(ic.why.join(' · '))}}</div>` : ''}}
          ${{s.vetoes.length ? `<div class="ca-txt" style="margin-top:3px;font-weight:700;">Veto: ${{esc(s.vetoes.join(', '))}}</div>` : ''}}
        </td>
        <td>
          <div>${{v5Html}}</div>
          ${{s.hi.length ? `<div class="hi-txt">+ ${{esc(s.hi.join(' · '))}}</div>` : ''}}
          ${{s.ca.length ? `<div class="ca-txt">⚠ ${{esc(s.ca.join(' · '))}}</div>` : ''}}
          <div class="mini" style="color:#cbd5e1;margin-top:3px;"><strong>${{esc(s.tithi_short)}}</strong> (${{esc(s.t_role)}}) · ${{esc(s.nak_full)}} (${{esc(s.ta_lbl)}})</div>
          <div class="mini">Moon: <strong>${{s.moon_short}}</strong> (${{esc(s.c_lbl)}}, BAV ${{s.mo_bav}}) · Yoga: ${{esc(s.yoga)}}</div>
          <div class="chart-line">D1 (${{s.lagna_short}}): ${{esc(s.chart_summary)}}<br>V5: ${{esc(v5Full)}}</div>
        </td>
        <td>${{domHtml}}</td>
      </tr>`;
  }}).join('');
}}

function renderWeekView() {{
  const startIdx = DAY_MAP[selectedDateIso] || 0;
  const slice = DAYS.slice(startIdx, startIdx + 7);
  const vn = resolveVedicNow(getNowParts());
  document.getElementById('weekHdr').innerHTML =
    `7-Day Rolling Forecast from <strong>${{esc(slice[0].full_date)}}</strong> · Ranked for <strong>${{esc(INTENTS[currentIntent].label)}}</strong> (click any day to open full timeline)`;

  document.getElementById('weekGrid').innerHTML = slice.map(d => {{
    const {{ wakes }} = getDayRankedSlots(d);
    const best = wakes[0];
    const apexC = wakes.filter(s => s.is_apex).length;
    const goldC = wakes.filter(s => s.tier === 'Gold').length;
    const goodC = wakes.filter(s => s.tier === 'Good').length;
    const isT = vn.inRange && vn.day.date_iso === d.date_iso;
    const badge = apexC ? `<span class="rib rib-apex">🏆 ${{apexC}} Apex</span>` :
                  (goldC ? `<span class="pill tier-gold">★ ${{goldC}} Gold</span>` :
                  (goodC ? `<span class="pill tier-good">✓ ${{goodC}} Good</span>` : `<span class="mini">Quiet</span>`));

    return `
      <div class="week-card ${{isT ? 'is-today' : ''}}" onclick="openDayInToday('${{d.date_iso}}')">
        <div class="week-top">
          <strong>${{esc(d.full_date)}} ${{isT ? '<span class="rib rib-now">TODAY</span>' : ''}}</strong>
          <div>${{badge}}</div>
        </div>
        <div class="mini" style="color:#cbd5e1;">Moon: <strong>${{esc(d.moon_hdr)}}</strong> · Yoga: <span class="y-${{d.yoga_status.toLowerCase()}}">${{esc(d.yoga)}}</span></div>
        <div class="mini">${{esc(d.sunrise_tithi)}} · ${{esc(d.sunrise_nak)}}</div>
        ${{d.alerts.length ? `<div style="font-size:.71rem;color:#fde047;margin-top:4px;font-weight:700;">⚡ ${{esc(d.alerts[0])}}</div>` : ''}}
        <div class="week-best">
          ${{best ? `
            <div style="display:flex;justify-content:space-between;font-size:.8rem;">
              <strong>#1: ${{esc(best.time_str)}}</strong>
              <strong style="color:#6ee7b7;">${{best.intents[currentIntent].score.toFixed(1)}}/25</strong>
            </div>
            <div class="mini" style="color:#e2e8f0;">${{esc(best.lagna_name)}} (SAV ${{best.sav}}) · ${{esc(best.hora_lord)}} Hora · <span class="pill tier-${{best.tier.toLowerCase()}}" style="font-size:.62rem;padding:1px 6px;">${{best.tier}}</span></div>
          ` : '<div class="mini">No waking Panchaka Rahita windows</div>'}}
        </div>
      </div>`;
  }}).join('');
}}

function renderRadarView() {{
  const allWake = [];
  const allApex = [];
  for (const d of DAYS) {{
    for (const s of d.slots) {{
      if (s.is_night) continue;
      allWake.push({{ d, s }});
      if (s.is_apex) allApex.push({{ d, s }});
    }}
  }}
  allWake.sort((a, b) => slotRankSort(a.s, b.s));
  allApex.sort((a, b) => slotRankSort(a.s, b.s));

  document.getElementById('apexGrid').innerHTML = allApex.map(({{ d, s }}, idx) => `
    <div class="apex-card" onclick="openDayInToday('${{d.date_iso}}')">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
        <strong style="color:#fef08a;font-size:.86rem;">#${{idx + 1}} · ${{esc(d.full_date)}}</strong>
        <span style="font-size:.74rem;font-weight:800;background:rgba(250,204,21,.2);color:#fde047;padding:2px 8px;border-radius:999px;">${{s.intents[currentIntent].score.toFixed(1)}}/25</span>
      </div>
      <div style="font-size:.9rem;margin:4px 0;"><strong>${{esc(s.time_str)}}</strong> <span class="mini">(${{s.dur_m}}m)</span> · ${{esc(s.lagna_name)}} <span class="sav sav-high">SAV ${{s.sav}}</span></div>
      <div class="mini" style="color:#e2e8f0;">${{PLANET_ICON[s.hora_lord] || ''}} <strong>${{esc(s.hora_lord)}} Hora</strong> (H${{s.hora_h}}) · Karana: ${{esc(s.kar)}}</div>
      <div class="mini" style="color:#c7d2fe;">V5: D9:${{s.v5.D9.lagna}}(${{s.v5.D9.score}}) · D10:${{s.v5.D10.lagna}}(${{s.v5.D10.score}}) · D2:${{s.v5.D2.lagna}}(${{s.v5.D2.score}})</div>
      ${{s.intents[currentIntent].why.length ? `<div class="why-txt">${{esc(s.intents[currentIntent].why.join(' · '))}}</div>` : ''}}
    </div>
  `).join('');

  document.getElementById('lbTitle').textContent = `🏅 Top 25 Ranked Waking Hora Windows — ${{INTENTS[currentIntent].label}}`;
  document.getElementById('lbBody').innerHTML = allWake.slice(0, 25).map(({{ d, s }}, i) => `
    <tr onclick="openDayInToday('${{d.date_iso}}')" style="cursor:pointer;" class="tier-${{s.tier.toLowerCase()}}-row">
      <td><strong>#${{i + 1}}</strong></td>
      <td><strong>${{esc(d.full_date)}}</strong></td>
      <td><strong>${{esc(s.time_str)}}</strong> <span class="mini">(${{s.dur_m}}m)</span></td>
      <td>${{esc(s.lagna_name)}} <span class="sav sav-mid">SAV ${{s.sav}}</span></td>
      <td><strong>${{esc(s.hora_lord)}}</strong> (H${{s.hora_h}}) · ${{esc(s.kar)}}</td>
      <td>D9:${{s.v5.D9.lagna}}(${{s.v5.D9.score}}) · D10:${{s.v5.D10.lagna}}(${{s.v5.D10.score}}) · D2:${{s.v5.D2.lagna}}(${{s.v5.D2.score}})</td>
      <td>${{s.is_apex ? '<span class="rib rib-apex">🏆 APEX</span>' : `<span class="pill tier-${{s.tier.toLowerCase()}}">${{s.tier}}</span>`}}</td>
      <td><strong>${{s.intents[currentIntent].score.toFixed(1)}}/25</strong> <span class="mini">(V3:${{s.v3}} V4:${{s.v4}})</span></td>
    </tr>
  `).join('');
}}

/* Client-Side RFC 5545 .ics Download for the Active Intent */
function downloadActiveIcs() {{
  const stamp = new Date().toISOString().replace(/[-:]/g, '').slice(0, 15) + 'Z';
  const escIcs = s => String(s).replace(/\\\\/g,'\\\\\\\\').replace(/\\n/g,'\\\\n').replace(/,/g,'\\\\,').replace(/;/g,'\\\\;');
  const fmtUtc = ms => new Date(ms - TZ_OFF_MIN * 60000).toISOString().replace(/[-:]/g, '').slice(0, 15) + 'Z';

  const lines = [
    'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Personal Muhurta V5 Dashboard//EN',
    'CALSCALE:GREGORIAN', 'METHOD:PUBLISH',
    `X-WR-CALNAME:Muhurta V5 (${{INTENTS[currentIntent].short}})`,
    `X-WR-TIMEZONE:${{DATA.meta.tz_name || 'Asia/Kolkata'}}`
  ];

  for (const d of DAYS) {{
    const {{ wakes }} = getDayRankedSlots(d);
    const hasGold = wakes.some(s => s.tier === 'Gold');
    wakes.forEach((s, idx) => {{
      const keep = s.is_apex || s.tier === 'Gold' || (!hasGold && s.tier === 'Good' && idx === 0);
      if (!keep) return;
      const st = fmtUtc(slotEpochMs(d.date_iso, s.start_min));
      const en = fmtUtc(slotEpochMs(d.date_iso, s.end_min));
      const pre = s.is_apex ? '🏆 APEX' : (s.tier === 'Gold' ? '★ GOLD' : '✓ #1 GOOD');
      const sc = s.intents[currentIntent].score.toFixed(1);
      const sum = `${{pre}} · ${{s.lagna_short}}(SAV ${{s.sav}}) · ${{s.hora_lord}} Hora [${{sc}}/25] — ${{INTENTS[currentIntent].short}}`;
      const desc = `Intent (${{INTENTS[currentIntent].label}}): ${{sc}}/25 (V3 ${{s.v3}}/10 ${{s.tier}} | V4 ${{s.v4}}/10)\\n` +
        `V5: D9:${{s.v5.D9.lagna}}(${{s.v5.D9.score}}/5) | D10:${{s.v5.D10.lagna}}(${{s.v5.D10.score}}/5) | D2:${{s.v5.D2.lagna}}(${{s.v5.D2.score}}/5) | D4:${{s.v5.D4.lagna}}(${{s.v5.D4.score}}/5)\\n` +
        `Karana: ${{s.kar}} (${{s.klord}}) | ${{s.tithi_short}} | ${{s.nak_full}} (${{s.ta_lbl}}) | Yoga: ${{s.yoga}}\\n` +
        `D1 (${{s.lagna_short}}): ${{s.chart_summary}}`;
      lines.push('BEGIN:VEVENT', `UID:muhurta-${{d.date_iso}}-${{Math.round(s.start_min)}}-${{currentIntent}}@panchanga`,
        `DTSTAMP:${{stamp}}`, `DTSTART:${{st}}`, `DTEND:${{en}}`,
        `SUMMARY:${{escIcs(sum)}}`, `DESCRIPTION:${{escIcs(desc)}}`, 'END:VEVENT');
    }});
  }}
  lines.push('END:VCALENDAR');
  const blob = new Blob([lines.join('\\r\\n') + '\\r\\n'], {{ type: 'text/calendar;charset=utf-8' }});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `muhurta-v5-${{currentIntent}}.ics`;
  a.click();
}}

function renderAll() {{
  renderTimeline();
  renderDayInfo();
  renderDaySlots();
  renderWeekView();
  renderRadarView();
  tickLive();
}}

initChrome();
renderAll();
setInterval(tickLive, 1000);
</script>
</body>
</html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description="Phase 3 Live 'Today Dashboard' Web App Builder")
    ap.add_argument('--profile', default='natal_profile.json', help='Path to natal_profile.json')
    ap.add_argument('--rolling-days', type=int, help='Build N rolling days starting from today (Swiss Ephemeris)')
    ap.add_argument('--start', help='Start date YYYY-MM-DD (Swiss Ephemeris)')
    ap.add_argument('--end', help='End date YYYY-MM-DD (Swiss Ephemeris)')
    ap.add_argument('--jhora-tsv', help='Path to JHora TSV (zero-dependency mode)')
    ap.add_argument('--dec-bridge', help='Optional path to Dec V4 HTML to prepend Dec 29–31, 2026')
    ap.add_argument('--v5-html', help='Optional path to existing V5 HTML calendar to re-hydrate')
    ap.add_argument('--intent', default='general', choices=list(eng.INTENT_META.keys()))
    ap.add_argument('--hora-mode', default='equal', choices=['equal', 'mahakala'], help='equal (JHora Hora Lord) or mahakala (Day/Night 1/12th)')
    ap.add_argument('--city', help='Override city name')
    ap.add_argument('--lat', type=float, help='Override latitude')
    ap.add_argument('--lon', type=float, help='Override longitude')
    ap.add_argument('--tz', type=float, help='Override UTC offset hours')
    ap.add_argument('--tz-name', help='Override IANA timezone name')
    ap.add_argument('--ayanamsa', default='TRUE_PUSHYA')
    ap.add_argument('--out-html', default='today-muhurta-dashboard.html', help='Output Today Dashboard HTML path')
    ap.add_argument('--out-ics', help='Optional output .ics calendar path')
    ap.add_argument('--out-json', help='Optional output schedule.json path')
    ap.add_argument('--ics-filter', default='top1_and_gold', choices=['apex', 'gold', 'top1_and_gold', 'gold_good'])
    args = ap.parse_args()

    profile = eng.load_profile(args.profile)
    loc = profile['default_location']
    city = args.city or loc['city']
    lat = args.lat if args.lat is not None else loc['lat']
    lon = args.lon if args.lon is not None else loc['lon']
    tz_off = args.tz if args.tz is not None else loc['tz_offset_hours']
    tz_name = args.tz_name or loc['tz_name']

    days_payload: List[dict] = []
    if args.dec_bridge:
        days_payload.extend(build_dec29_31_payload(args.dec_bridge, profile, hora_mode=args.hora_mode))

    result = None
    backend_lbl = "V5 Re-Hydrated HTML"
    if args.v5_html:
        days_payload.extend(load_v5_html_payload(args.v5_html, profile))
        backend_lbl = f"V5 Calendar ({os.path.basename(args.v5_html)})"
    elif args.jhora_tsv:
        astro_data = eng.JHoraTSVBackend(args.jhora_tsv).build_range()
        result = eng.MuhurtaScorerV5(profile).evaluate_range(astro_data, intent=args.intent, hora_mode=args.hora_mode)
        days_payload.extend(serialize_engine_result(result, astro_data, profile))
        backend_lbl = result['backend_label']
    elif args.rolling_days:
        tz_now = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=tz_off)
        # Always include yesterday so pre-sunrise hours (00:00–06:30) resolve to the active Vedic day!
        sd = tz_now.date() - dt.timedelta(days=1)
        ed = tz_now.date() + dt.timedelta(days=args.rolling_days - 1)
        astro_data = eng.SwissEphBackend(lat, lon, tz_off, args.ayanamsa).build_range(sd, ed)
        result = eng.MuhurtaScorerV5(profile).evaluate_range(astro_data, intent=args.intent, hora_mode=args.hora_mode)
        days_payload.extend(serialize_engine_result(result, astro_data, profile))
        backend_lbl = result['backend_label']
    elif args.start and args.end:
        sd, ed = dt.date.fromisoformat(args.start), dt.date.fromisoformat(args.end)
        astro_data = eng.SwissEphBackend(lat, lon, tz_off, args.ayanamsa).build_range(sd, ed)
        result = eng.MuhurtaScorerV5(profile).evaluate_range(astro_data, intent=args.intent, hora_mode=args.hora_mode)
        days_payload.extend(serialize_engine_result(result, astro_data, profile))
        backend_lbl = result['backend_label']
    else:
        ap.error("Specify `--rolling-days N`, `--start/--end`, `--jhora-tsv <file>`, or `--v5-html <file>`.")

    # Deduplicate by date_iso (keep later if overlap) and sort
    by_iso = {d['date_iso']: d for d in days_payload}
    days_payload = [by_iso[k] for k in sorted(by_iso.keys())]

    payload = {
        'meta': {
            'city': city, 'lat': lat, 'lon': lon,
            'tz_offset_hours': tz_off, 'tz_name': tz_name,
            'ayanamsa': args.ayanamsa,
            'default_intent': args.intent,
            'hora_mode': args.hora_mode,
            'start_date': days_payload[0]['date_iso'],
            'end_date': days_payload[-1]['date_iso'],
            'generated_utc': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'backend': backend_lbl,
        },
        'intents': eng.INTENT_META,
        'days': days_payload,
    }

    html_out = render_dashboard_html(payload)
    with open(args.out_html, 'w', encoding='utf-8') as f:
        f.write(html_out)
    print(f"Wrote Today Dashboard -> {args.out_html} ({len(html_out):,} bytes, {len(days_payload)} days: {payload['meta']['start_date']} to {payload['meta']['end_date']})")

    if args.out_json:
        with open(args.out_json, 'w', encoding='utf-8') as f:
            json.dump(payload, f, indent=2)
        print(f"Wrote Schedule JSON   -> {args.out_json} ({os.path.getsize(args.out_json):,} bytes)")

    if args.out_ics and result is not None:
        ics_out, n_ev = eng.render_ics(result, tz_name, tz_off, args.ics_filter)
        with open(args.out_ics, 'w', encoding='utf-8', newline='') as f:
            f.write(ics_out)
        print(f"Wrote ICS Feed        -> {args.out_ics} ({n_ev} events)")


if __name__ == '__main__':
    main()
