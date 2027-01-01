#!/usr/bin/env python3
"""
Personal Muhurta "Today Dashboard" Builder (V6 — Unified PVR Score + North Indian 8-Chart Drawer)
=================================================================================================
Wraps `panchanga_engine_v5.py` into a live, self-contained single-page web app with:
  • Single Unified PVR Foundation Score (0–20) matching JHora (Pushya Paksha + Equal Hora)
  • Live IST clock, Vedic-day pre-sunrise rollover (always includes yesterday), & Equal/Mahakala Hora toggle
  • Automatic Divisional Spotlights (D10 Business, D2 Finance, D3 Action, D4 Home, D7 Creative,
    D9 Relations, D16 Vehicles) showing exact Sub-Hora Sniper timestamps with Sandhi buffers
  • Domain Filter Chips (filter without altering the unified PVR ranking)
  • Click-to-Inspect North Indian Diamond Kundli Drawer showing all 8 live charts (D1 + 7 Vargas)
    with interactive Sub-Hora Sniper Window switcher per Varga
  • 3 Views: Today Dashboard · 7-Day Planner · Apex Radar & Top 25 + Time Simulator + .ics Export
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
from typing import Dict, List, Tuple

import panchanga_engine_v5 as eng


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

    eq_len = (next_sr_rel - sr_rel) / 24.0
    horas_eq = [
        mk(eng.CHALDEAN[(start_idx + k) % 7], f"H{k + 1}", (sr_rel + (k + 0.5) * eq_len) < ss_rel,
           sr_rel + k * eq_len, sr_rel + (k + 1) * eq_len)
        for k in range(24)
    ]
    day_len, night_len = (ss_rel - sr_rel) / 12.0, (next_sr_rel - ss_rel) / 12.0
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
        sr_rel, ss_rel, next_sr_rel = dm['sr'] - off, dm['ss'] - off, dm['next_sr'] - off
        act_dasa = eng.get_active_dasas(profile, dm['date_iso'])
        dasa_lords = {act_dasa[k][m] for k in ('ashtottari', 'vimsottari', 'moola') if k in act_dasa for m in ('md', 'ad')} - {'Rahu', 'Ketu'}
        horas_eq, horas_mk = build_day_horas_dual(dm['day_name'], sr_rel, ss_rel, next_sr_rel, profile, dasa_lords)

        exclusions = [
            {'name': 'Rahu Kalam', 'start_min': round(dm['rahu'][0] - off, 1), 'end_min': round(dm['rahu'][1] - off, 1), 'label': d['rahu']},
            {'name': 'Yama Gandam', 'start_min': round(dm['yama'][0] - off, 1), 'end_min': round(dm['yama'][1] - off, 1), 'label': d['yama']},
            {'name': 'Gulika Kalam', 'start_min': round(dm['gulika'][0] - off, 1), 'end_min': round(dm['gulika'][1] - off, 1), 'label': d['gulika']},
        ]
        for idx_d, (ds, de) in enumerate(dm['durs'], 1):
            exclusions.append({'name': f"Durmuhurtam {idx_d}", 'start_min': round(ds - off, 1), 'end_min': round(de - off, 1), 'label': f"{eng.fmt_hm_local(ds, i)}–{eng.fmt_hm_local(de, i)}"})
        for idx_v, (vs, ve) in enumerate(dm['varjyas'], 1):
            exclusions.append({'name': f"Varjyam {idx_v}", 'start_min': round(vs - off, 1), 'end_min': round(ve - off, 1), 'label': f"{eng.fmt_hm_local(vs, i)}–{eng.fmt_hm_local(ve, i)}"})

        slots_payload = []
        for s in d['slots']:
            slots_payload.append({
                'start_min': round(s['start_abs'] - off, 1), 'end_min': round(s['end_abs'] - off, 1),
                'time_str': s['time_str'], 'dur_m': s['dur_m'], 'is_night': s['is_night'],
                'lr': s['lr'], 'lagna_name': s['lagna_name'], 'lagna_short': s['lagna_short'], 'sav': s['sav'],
                'moon_short': s['moon_short'], 'mo_bav': s['mo_bav'], 'c_lbl': s['c_lbl'],
                'tithi_short': s['tithi_short'], 't_role': s['t_role'], 'tithi_lord': s['tithi_lord'],
                'nak_full': s['nak_full'], 'nak_lord': s['nak_lord'], 'ta_lbl': s['ta_lbl'], 'yoga': s['yoga'],
                'panch_score': s['panch_score'], 'd1_score': s['d1_score'], 'pvr_score': s['pvr_score'],
                'c_pts': s['c_pts'], 'ta_pts': s['ta_pts'], 'ti_pts': s['ti_pts'], 'y_pts': s['y_pts'], 'kv_pts': s['kv_pts'],
                'd1_bk': s['d1_breakdown'], 'tier': s['tier'], 'vetoes': s['vetoes'],
                'kar': s['kar'], 'klord': s['klord'], 'hora_lord': s['hora_lord'], 'hora_num_lbl': s['hora_num_lbl'],
                'hora_h': s['hora_h'], 'hora_note': s['hora_note'],
                'is_dasa_hora': s['is_dasa_hora'], 'is_yk_hora': s['is_yk_hora'],
                'hi': s['hi'], 'ca': s['ca'], 'jb': s['jb'], 'abh': s['abh'],
                'is_apex': s['is_apex'], 'is_override': s['is_override'],
                'd1_houses': s['d1_houses'], 'vargas': s['vargas'], 'spotlights': s['spotlights'],
                'cond_flags': s['cond_flags'], 'alerts': [a['text'] for a in s['alerts']],
                'chart_summary': s['chart_summary'],
            })

        days_payload.append({
            'date_iso': d['date_iso'], 'full_date': d['full_date'], 'day_name': d['day_name'], 'vara_lord': d['vara_lord'],
            'sr_min': round(sr_rel, 1), 'ss_min': round(ss_rel, 1), 'next_sr_min': round(next_sr_rel, 1),
            'sr': d['sr'], 'ss': d['ss'], 'sunrise_tithi': d['sunrise_tithi'], 'sunrise_nak': d['sunrise_nak'],
            'yoga': d['yoga'], 'yoga_status': d['yoga_status'], 'moon_hdr': d['moon_hdr'],
            'alerts': [a['text'] for a in d['alerts']],
            'dasas': {k: f"{v['md']} / {v['ad']}" for k, v in act_dasa.items()},
            'horas': horas_eq, 'horas_mahakala': horas_mk, 'exclusions': exclusions, 'slots': slots_payload,
        })
    return days_payload


def render_dashboard_html(payload: dict) -> str:
    data_json = json.dumps(payload, separators=(',', ':')).replace('</', '<\\/')
    city = html.escape(payload['meta']['city'])
    n_days = len(payload['days'])
    built_ist = html.escape(payload['meta'].get('generated_ist', payload['meta'].get('generated_utc', '')))
    range_lbl = f"{n_days} Days: {payload['meta']['start_date']} → {payload['meta']['end_date']} · Updated {built_ist}"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">
<meta http-equiv="Pragma" content="no-cache">
<meta http-equiv="Expires" content="0">
<title>Personal Muhurta Dashboard V6 — Unified PVR + 8-Chart North Indian Kundli ({city})</title>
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
  .app {{ max-width:1440px; margin:0 auto; padding:14px 14px 64px; }}
  .topbar {{ display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:12px;
    background:linear-gradient(135deg,#171c42 0%,#0f1930 60%,#0f292e 100%);
    border:1px solid var(--border); border-radius:16px; padding:14px 18px; margin-bottom:14px; }}
  .brand h1 {{ margin:0; font-size:1.22rem; display:flex; align-items:center; gap:8px; flex-wrap:wrap; }}
  .brand-sub {{ font-size:.76rem; color:var(--muted); margin-top:2px; }}
  .clock-box {{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; }}
  .live-clock {{ background:rgba(11,17,32,.78); border:1px solid #33486e; border-radius:10px; padding:6px 12px; text-align:right; }}
  .clock-time {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:1.12rem; font-weight:800; color:#f8fafc; }}
  .clock-date {{ font-size:.69rem; color:#93c5fd; }}
  .live-dot {{ display:inline-block; width:8px; height:8px; border-radius:50%; background:#10b981; margin-right:5px; box-shadow:0 0 8px #10b981; animation:pulse 1.8s infinite; }}
  .sim-dot {{ background:#f59e0b; box-shadow:0 0 8px #f59e0b; }}
  @keyframes pulse {{ 0%,100% {{ opacity:1; }} 50% {{ opacity:.35; }} }}
  .btn {{ background:#1b2a47; color:var(--text); border:1px solid #3b4f75; border-radius:8px; padding:6px 11px; font-size:.77rem; font-weight:600; cursor:pointer; transition:all .12s; }}
  .btn:hover {{ border-color:#818cf8; background:#233559; }}
  .btn.active {{ background:#312e81; border-color:#818cf8; color:#e0e7ff; }}
  .btn-primary {{ background:linear-gradient(90deg,#4f46e5,#0ea5e9); border-color:transparent; color:#fff; }}
  .sim-bar {{ display:none; background:#1c1936; border:1px solid rgba(245,158,11,.5); border-radius:11px; padding:10px 14px; margin-bottom:12px; align-items:center; gap:9px; flex-wrap:wrap; font-size:.79rem; }}
  .sim-bar.open {{ display:flex; }}
  .sim-bar input {{ background:#0b1120; color:#f8fafc; border:1px solid #475569; border-radius:7px; padding:5px 8px; font-size:.79rem; }}

  /* Domain Filter Chips */
  .domain-bar {{ background:var(--surface); border:1px solid var(--border); border-radius:14px; padding:11px 14px; margin-bottom:14px; }}
  .domain-top {{ display:flex; flex-wrap:wrap; align-items:center; gap:6px; }}
  .domain-lbl {{ font-size:.74rem; font-weight:800; text-transform:uppercase; letter-spacing:.06em; color:#93c5fd; margin-right:4px; }}
  .dom-btn {{ background:#172540; color:#cbd5e1; border:1px solid #314468; border-radius:999px; padding:5px 11px; font-size:.76rem; font-weight:700; cursor:pointer; transition:all .12s; }}
  .dom-btn:hover {{ border-color:#818cf8; color:#fff; }}
  .dom-btn.active {{ background:linear-gradient(90deg,#4f46e5,#0284c7); border-color:transparent; color:#fff; box-shadow:0 2px 10px rgba(79,70,229,.35); }}
  .domain-sub {{ font-size:.74rem; color:var(--muted); margin-top:6px; }}

  .nav-tabs {{ display:flex; gap:8px; margin-bottom:14px; flex-wrap:wrap; align-items:center; }}
  .tab-btn {{ background:var(--surface); color:#cbd5e1; border:1px solid var(--border); border-radius:10px; padding:8px 15px; font-size:.83rem; font-weight:700; cursor:pointer; }}
  .tab-btn.active {{ background:#263760; border-color:#818cf8; color:#fff; }}
  .tab-right {{ margin-left:auto; display:flex; gap:6px; align-items:center; flex-wrap:wrap; }}
  .day-select {{ background:var(--surface); color:#f8fafc; border:1px solid #3b4f75; border-radius:8px; padding:6px 10px; font-size:.79rem; font-weight:600; }}
  .view-panel {{ display:none; }} .view-panel.active {{ display:block; }}

  /* Live Hero Cards */
  .live-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(310px,1fr)); gap:12px; margin-bottom:14px; }}
  .live-card {{ background:var(--card); border:1px solid var(--border); border-radius:14px; padding:14px 16px; }}
  .live-card.state-apex {{ border-color:rgba(253,224,71,.7); background:linear-gradient(145deg,rgba(245,158,11,.14),var(--card)); }}
  .live-card.state-gold {{ border-color:rgba(245,158,11,.6); background:linear-gradient(145deg,rgba(245,158,11,.1),var(--card)); }}
  .live-card.state-good {{ border-color:rgba(16,185,129,.55); background:linear-gradient(145deg,rgba(16,185,129,.1),var(--card)); }}
  .live-card.state-excl {{ border-color:rgba(244,63,94,.65); background:linear-gradient(145deg,rgba(244,63,94,.13),var(--card)); }}
  .card-kicker {{ font-size:.68rem; font-weight:800; text-transform:uppercase; letter-spacing:.07em; color:#38bdf8; margin-bottom:6px; display:flex; justify-content:space-between; align-items:center; gap:6px; }}
  .hora-title {{ font-size:1.25rem; font-weight:800; color:#f8fafc; display:flex; align-items:center; gap:7px; flex-wrap:wrap; }}
  .countdown-big {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:1.48rem; font-weight:800; color:#fde047; margin:5px 0 4px; }}
  .prog-track {{ height:7px; background:#0b1120; border-radius:999px; overflow:hidden; margin:7px 0; border:1px solid #263654; }}
  .prog-fill {{ height:100%; background:linear-gradient(90deg,#6366f1,#10b981); transition:width .4s linear; }}
  .card-meta {{ font-size:.77rem; color:#cbd5e1; margin-top:4px; }}
  .next-item {{ background:rgba(11,17,32,.55); border:1px solid #283a5c; border-radius:10px; padding:8px 10px; margin-top:7px; cursor:pointer; }}
  .next-item:hover {{ border-color:#818cf8; }}
  .next-row {{ display:flex; justify-content:space-between; align-items:center; gap:8px; }}
  .next-cd {{ font-family:ui-monospace,Menlo,monospace; font-weight:800; font-size:.86rem; color:#6ee7b7; }}
  .next-cd.apex-cd {{ color:#fde047; }}

  /* Timeline Strip */
  .strip-card {{ background:var(--surface); border:1px solid var(--border); border-radius:14px; padding:12px 15px; margin-bottom:14px; }}
  .strip-hdr {{ display:flex; justify-content:space-between; align-items:center; font-size:.77rem; color:var(--muted); margin-bottom:7px; flex-wrap:wrap; gap:8px; }}
  .legend {{ display:flex; gap:9px; flex-wrap:wrap; font-size:.69rem; }}
  .leg-dot {{ display:inline-block; width:9px; height:9px; border-radius:2px; margin-right:4px; vertical-align:middle; }}
  .timeline-bar {{ position:relative; height:34px; background:#0b1120; border:1px solid #2b3c5e; border-radius:9px; overflow:hidden; }}
  .tl-seg {{ position:absolute; top:3px; bottom:3px; border-radius:4px; cursor:pointer; }}
  .tl-seg:hover {{ filter:brightness(1.25); z-index:4; }}
  .tl-excl {{ background:repeating-linear-gradient(45deg,rgba(244,63,94,.28),rgba(244,63,94,.28) 4px,rgba(244,63,94,.12) 4px,rgba(244,63,94,.12) 8px); top:0; bottom:0; border-radius:0; border-left:1px solid rgba(244,63,94,.4); border-right:1px solid rgba(244,63,94,.4); }}
  .tl-apex {{ background:linear-gradient(180deg,#fde047,#f59e0b); z-index:3; }}
  .tl-gold {{ background:#f59e0b; z-index:2; }} .tl-good {{ background:#10b981; z-index:2; }}
  .tl-caution {{ background:#38bdf8; opacity:.75; z-index:2; }} .tl-avoid {{ background:#64748b; opacity:.45; z-index:1; }}
  .tl-sunset {{ position:absolute; top:0; bottom:0; width:2px; background:rgba(251,146,60,.8); z-index:5; pointer-events:none; }}
  .tl-now {{ position:absolute; top:-2px; bottom:-2px; width:3px; background:#fff; box-shadow:0 0 10px #fff, 0 0 16px #38bdf8; z-index:6; pointer-events:none; }}
  .tl-axis {{ display:flex; justify-content:space-between; font-size:.68rem; color:var(--muted); margin-top:5px; font-family:ui-monospace,Menlo,monospace; }}

  /* Day Info & Slots Table */
  .day-info {{ background:var(--card2); border:1px solid var(--border); border-radius:14px; padding:12px 15px; margin-bottom:14px; }}
  .day-info-top {{ display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:10px; }}
  .day-info h2 {{ margin:0 0 4px; font-size:1.05rem; }}
  .dasa-strip {{ display:flex; flex-wrap:wrap; gap:7px; margin-top:7px; font-size:.73rem; color:#cbd5e1; }}
  .dasa-pill {{ background:rgba(99,102,241,.16); border:1px solid rgba(99,102,241,.35); padding:2px 8px; border-radius:6px; }}
  .alert-bar {{ margin-top:7px; padding:6px 10px; border-radius:8px; background:rgba(245,158,11,.12); border:1px solid rgba(251,191,36,.4); font-size:.75rem; color:#fde68a; display:flex; flex-wrap:wrap; gap:7px; align-items:center; }}
  .alert-chip {{ background:rgba(11,17,32,.75); padding:2px 8px; border-radius:5px; font-weight:700; color:#fef08a; }}
  .excl-row {{ margin-top:7px; padding-top:7px; border-top:1px dashed #2b3c5e; display:flex; flex-wrap:wrap; gap:10px; font-size:.72rem; color:#94a3b8; }}
  .toolbar {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:10px; }}
  .toolbar select {{ background:var(--surface); color:var(--text); border:1px solid #3b4f75; border-radius:8px; padding:6px 9px; font-size:.77rem; }}
  .tbl-card {{ background:var(--card); border:1px solid var(--border); border-radius:14px; overflow:hidden; margin-bottom:16px; }}
  .tbl-wrap {{ overflow-x:auto; }}
  table.slot-tbl {{ width:100%; border-collapse:collapse; font-size:.8rem; }}
  table.slot-tbl th {{ text-align:left; font-size:.68rem; text-transform:uppercase; letter-spacing:.05em; color:var(--muted); background:rgba(11,17,32,.55); padding:9px 11px; border-bottom:1px solid var(--border); }}
  table.slot-tbl td {{ padding:10px 11px; border-bottom:1px solid rgba(39,55,86,.75); vertical-align:top; }}
  table.slot-tbl tbody tr:hover {{ background:rgba(99,102,241,.08); }}
  .row-now {{ outline:2px solid #38bdf8; background:rgba(56,189,248,.11) !important; }}
  .tier-gold-row {{ background:rgba(245,158,11,.055); }}
  .tier-avoid-row {{ background:rgba(244,63,94,.03); }}

  /* Badges, Spotlights & Chips */
  .pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:.69rem; font-weight:800; text-transform:uppercase; }}
  .tier-gold {{ background:var(--gold-bg); color:var(--gold); border:1px solid rgba(245,158,11,.5); }}
  .tier-good {{ background:var(--good-bg); color:var(--good); border:1px solid rgba(16,185,129,.45); }}
  .tier-caution {{ background:var(--caut-bg); color:var(--caut); border:1px solid rgba(56,189,248,.4); }}
  .tier-avoid {{ background:var(--avoid-bg); color:var(--avoid); border:1px solid rgba(244,63,94,.45); }}
  .rib {{ display:inline-block; font-size:.64rem; font-weight:800; padding:2px 6px; border-radius:5px; margin-right:4px; margin-top:4px; }}
  .rib-apex {{ background:linear-gradient(90deg,#f59e0b,#eab308); color:#0f172a; }}
  .rib-now {{ background:#38bdf8; color:#0b1120; }}
  .rib-best {{ background:rgba(16,185,129,.22); color:#6ee7b7; border:1px solid rgba(16,185,129,.5); }}
  .rib-ovr {{ background:rgba(192,132,252,.22); color:#e9d5ff; border:1px solid rgba(192,132,252,.5); }}
  .rib-night {{ background:#334155; color:#cbd5e1; }}
  .sav {{ display:inline-block; padding:1px 6px; border-radius:5px; font-size:.67rem; font-weight:700; margin-left:3px; }}
  .sav-super {{ background:rgba(16,185,129,.25); color:#6ee7b7; }} .sav-high {{ background:rgba(56,189,248,.2); color:#7dd3fc; }}
  .sav-mid {{ background:#2a3b5c; color:#cbd5e1; }} .sav-low {{ background:rgba(244,63,94,.16); color:#fda4af; }}
  .hora-tag {{ display:inline-block; padding:2px 8px; border-radius:6px; font-size:.76rem; font-weight:700; }}
  .hp-top {{ background:rgba(16,185,129,.2); color:#6ee7b7; border:1px solid rgba(16,185,129,.45); }}
  .hp-mid {{ background:rgba(99,102,241,.2); color:#c7d2fe; border:1px solid rgba(99,102,241,.4); }}
  .hp-low {{ background:rgba(148,163,184,.15); color:#cbd5e1; border:1px solid #475569; }}
  .chip {{ display:inline-block; font-size:.65rem; font-weight:700; padding:1px 6px; border-radius:5px; margin:3px 4px 0 0; }}
  .chip-jup {{ background:rgba(250,204,21,.16); color:#fde047; }} .chip-abh {{ background:rgba(251,146,60,.2); color:#fdba74; }}
  .chip-dasa {{ background:rgba(168,85,247,.22); color:#e9d5ff; }} .chip-yk {{ background:rgba(45,212,191,.18); color:#5eead4; }}
  .chip-cond {{ background:rgba(244,63,94,.18); color:#fda4af; }}
  .sp-card {{ display:inline-flex; align-items:center; gap:5px; padding:4px 8px; border-radius:8px; font-size:.72rem; margin:0 5px 5px 0; cursor:pointer; border:1px solid rgba(16,185,129,.45); background:rgba(16,185,129,.14); color:#d1fae5; }}
  .sp-card.sp-good {{ border-color:rgba(99,102,241,.45); background:rgba(99,102,241,.15); color:#e0e7ff; }}
  .sp-card:hover {{ filter:brightness(1.2); }}
  .sp-time {{ font-family:ui-monospace,Menlo,monospace; font-size:.68rem; color:#fde68a; font-weight:700; }}
  .hi-txt {{ font-size:.73rem; color:#6ee7b7; }} .ca-txt {{ font-size:.72rem; color:#fca5a5; }}
  .mini {{ font-size:.7rem; color:var(--muted); margin-top:2px; }}

  /* Week & Apex Views */
  .week-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(310px,1fr)); gap:12px; }}
  .week-card {{ background:var(--card); border:1px solid var(--border); border-radius:13px; padding:13px 15px; cursor:pointer; transition:border-color .14s; }}
  .week-card:hover {{ border-color:#818cf8; }}
  .week-card.is-today {{ border-color:#38bdf8; box-shadow:0 0 0 1px rgba(56,189,248,.35); }}
  .week-top {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:5px; gap:8px; }}
  .week-best {{ background:rgba(11,17,32,.6); border:1px solid #2b3e63; border-radius:9px; padding:8px 10px; margin-top:7px; }}
  .apex-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(295px,1fr)); gap:12px; margin-bottom:16px; }}
  .apex-card {{ background:linear-gradient(145deg,rgba(245,158,11,.1),var(--card)); border:1px solid rgba(250,204,21,.42); border-radius:12px; padding:12px 14px; cursor:pointer; }}
  .y-good {{ color:#34d399; font-weight:700; }} .y-bad {{ color:#fbbf24; font-weight:700; }} .y-veto {{ color:#fb7185; font-weight:700; }}

  /* Click-to-Inspect North Indian 8-Chart Drawer Modal */
  .drawer-backdrop {{ display:none; position:fixed; inset:0; background:rgba(5,10,22,.82); z-index:100; overflow-y:auto; padding:18px 12px 48px; }}
  .drawer-backdrop.open {{ display:block; }}
  .drawer-box {{ max-width:1320px; margin:0 auto; background:#0f1930; border:1px solid #3b4f75; border-radius:18px; overflow:hidden; box-shadow:0 24px 70px rgba(0,0,0,.65); }}
  .drawer-hdr {{ display:flex; justify-content:space-between; align-items:flex-start; gap:12px; padding:15px 20px; background:linear-gradient(135deg,#1a1f47,#0f2630); border-bottom:1px solid #2a3c60; flex-wrap:wrap; }}
  .drawer-hdr h2 {{ margin:0; font-size:1.1rem; }}
  .drawer-body {{ padding:16px 18px 22px; }}
  .legend-bar {{ font-size:.71rem; color:#94a3b8; margin-bottom:12px; display:flex; flex-wrap:wrap; gap:12px; }}
  .charts-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(290px,1fr)); gap:14px; }}
  .kundli-card {{ background:#16233d; border:1px solid #2a3d63; border-radius:13px; padding:12px; display:flex; flex-direction:column; gap:7px; }}
  .kundli-card.k-prime {{ border-color:rgba(16,185,129,.65); box-shadow:0 0 0 1px rgba(16,185,129,.22); }}
  .kundli-card.k-focus {{ border-color:#fde047; box-shadow:0 0 0 2px rgba(253,224,71,.3); }}
  .k-hdr {{ display:flex; justify-content:space-between; align-items:center; gap:6px; }}
  .k-title {{ font-weight:800; font-size:.86rem; color:#f8fafc; }}
  .k-score {{ font-size:.72rem; font-weight:800; padding:2px 8px; border-radius:999px; }}
  .ks-hi {{ background:rgba(16,185,129,.22); color:#6ee7b7; }}
  .ks-mid {{ background:rgba(99,102,241,.22); color:#c7d2fe; }}
  .ks-lo {{ background:rgba(244,63,94,.18); color:#fda4af; }}
  .k-svg-wrap {{ display:flex; justify-content:center; }}
  .k-svg-wrap svg {{ width:100%; max-width:240px; height:auto; display:block; }}
  .sub-pills {{ display:flex; flex-wrap:wrap; gap:4px; }}
  .sub-pill {{ background:#0d1629; color:#cbd5e1; border:1px solid #31456b; border-radius:6px; padding:3px 6px; font-size:.66rem; font-family:ui-monospace,Menlo,monospace; cursor:pointer; }}
  .sub-pill.active {{ background:#312e81; border-color:#818cf8; color:#fff; font-weight:700; }}
  .sub-pill.best-sub {{ border-color:#10b981; }}
</style>
</head>
<body>
<div class="app">
  <header class="topbar">
    <div class="brand">
      <h1>🪐 Personal Muhurta Dashboard <span style="font-size:.69rem;background:#312e81;color:#c7d2fe;padding:2px 8px;border-radius:999px;">V6 · PVR UNIFIED + 8 CHARTS</span></h1>
      <div class="brand-sub">{city} · Pushya Paksha · Equal JHora Hora · D1 + D10 / D2 / D3 / D4 / D7 / D9 / D16 · {range_lbl}</div>
    </div>
    <div class="clock-box">
      <div class="live-clock">
        <div class="clock-time"><span class="live-dot" id="clockDot"></span><span id="clockTime">--:--:--</span> <span style="font-size:.7rem;color:#94a3b8;">IST</span></div>
        <div class="clock-date" id="clockDate">Loading IST clock...</div>
      </div>
      <button class="btn" id="btnSim" onclick="toggleSim()">⏱ Simulate</button>
      <button class="btn btn-primary" onclick="downloadActiveIcs()">📅 Download .ics</button>
    </div>
  </header>

  <div class="sim-bar" id="simBar">
    <strong>⏱ Time Simulator (IST):</strong>
    <input type="date" id="simDate">
    <input type="time" id="simTime" value="10:30">
    <button class="btn btn-primary" onclick="applySim()">Apply</button>
    <button class="btn" onclick="clearSim()">↺ Back to Live IST</button>
  </div>

  <!-- Domain Filter Chips (Never alters the Unified PVR Score!) -->
  <section class="domain-bar">
    <div class="domain-top">
      <span class="domain-lbl">🧭 Action Filter:</span>
      <div id="domainChips" style="display:flex;flex-wrap:wrap;gap:6px;"></div>
    </div>
    <div class="domain-sub" id="domainDesc"></div>
  </section>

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

  <!-- VIEW 1: TODAY -->
  <section class="view-panel active" id="view-today">
    <div class="live-grid">
      <div class="live-card" id="cardHora"></div>
      <div class="live-card" id="cardNow"></div>
      <div class="live-card" id="cardNext"></div>
    </div>

    <div class="strip-card">
      <div class="strip-hdr">
        <strong id="stripTitle">24-Hour Vedic Day Timeline</strong>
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
        <option value="rank">Order: Best PVR Score First</option>
      </select>
      <button class="btn" id="btnNight" onclick="toggleNight()">🌙 Show Late Night</button>
      <span class="mini" id="slotVisCount" style="margin-left:auto;"></span>
    </div>

    <div class="tbl-card">
      <div class="tbl-wrap">
        <table class="slot-tbl">
          <thead>
            <tr>
              <th>Time &amp; Rising Lagna</th>
              <th>Equal Hora &amp; Karana</th>
              <th>Unified PVR Score (/20)</th>
              <th>Best Action Areas (Sub-Hora Snipers)</th>
              <th>Inspect</th>
            </tr>
          </thead>
          <tbody id="daySlotsBody"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- VIEW 2: 7-DAY PLANNER -->
  <section class="view-panel" id="view-week">
    <div style="margin-bottom:10px;font-size:.84rem;color:#cbd5e1;" id="weekHdr"></div>
    <div class="week-grid" id="weekGrid"></div>
  </section>

  <!-- VIEW 3: APEX RADAR & TOP 25 -->
  <section class="view-panel" id="view-radar">
    <h3 style="margin:0 0 10px;color:#fde047;">🏆 Prime Apex Hora Windows (Unified PVR Gold ≥ 16.5/20)</h3>
    <div class="apex-grid" id="apexGrid"></div>
    <div class="tbl-card">
      <div style="padding:11px 15px;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
        <strong id="lbTitle">🏅 Top 25 Ranked Waking Hora Windows</strong>
        <span class="mini">Click any row to open that day &amp; inspect its 8 North Indian charts</span>
      </div>
      <div class="tbl-wrap">
        <table class="slot-tbl">
          <thead>
            <tr><th>Rank</th><th>Date</th><th>Time (IST)</th><th>Rising Lagna</th><th>Equal Hora &amp; Karana</th><th>Best Action Sub-Windows</th><th>Tier</th><th>PVR (/20)</th></tr>
          </thead>
          <tbody id="lbBody"></tbody>
        </table>
      </div>
    </div>
  </section>
</div>

<!-- CLICK-TO-INSPECT 8-CHART NORTH INDIAN KUNDLI DRAWER -->
<div class="drawer-backdrop" id="chartDrawer" onclick="if(event.target===this)closeDrawer()">
  <div class="drawer-box">
    <div class="drawer-hdr">
      <div>
        <h2 id="drawerTitle">Live 8-Chart North Indian Kundli Analysis</h2>
        <div class="mini" id="drawerSub" style="color:#cbd5e1;font-size:.77rem;margin-top:3px;"></div>
      </div>
      <button class="btn" onclick="closeDrawer()">✕ Close</button>
    </div>
    <div class="drawer-body">
      <div class="legend-bar">
        <span><strong>North Indian Legend:</strong> Top diamond = H1 (Lagna), counter-clockwise H1→H12</span>
        <span><strong>↑</strong> Exalted · <strong>*</strong> Own Sign · <strong>↓</strong> Debilitated · <strong>ᴿ</strong> Retrograde · <strong>ᶜ</strong> Combust · <strong>⚔</strong> War Loss</span>
        <span style="color:#6ee7b7;"><strong>Green tint</strong> = Primary Karya House(s)</span>
      </div>
      <div class="charts-grid" id="drawerCharts"></div>
    </div>
  </div>
</div>

<script>
const DATA = {data_json};
const VMETA = DATA.varga_meta;
const VORDER = DATA.varga_order;
const TZ_OFF_MIN = Math.round((DATA.meta.tz_offset_hours || 5.5) * 60);
const ALL_DAYS = DATA.days;
const PREV_DAY_BAK = DATA.prev_day || null;
const _liveWall = new Date(Date.now() + TZ_OFF_MIN * 60000);
const _liveTodayIso = `${{_liveWall.getUTCFullYear()}}-${{String(_liveWall.getUTCMonth()+1).padStart(2,'0')}}-${{String(_liveWall.getUTCDate()).padStart(2,'0')}}`;
const _futureDays = ALL_DAYS.filter(d => d.date_iso >= _liveTodayIso);
const DAYS = _futureDays.length ? _futureDays : ALL_DAYS;
const PREV_DAY = ALL_DAYS.find(d => d.date_iso < DAYS[0].date_iso && Date.parse(DAYS[0].date_iso + 'T00:00:00Z') - Date.parse(d.date_iso + 'T00:00:00Z') === 86400000) || PREV_DAY_BAK;
const DAY_MAP = Object.fromEntries(DAYS.map((d, i) => [d.date_iso, i]));
const RASHI_SHORT = ['','Ar','Ta','Ge','Cn','Le','Vi','Li','Sc','Sg','Cp','Aq','Pi'];
const PLANET_ICON = {{ Sun:'☀️', Moon:'🌙', Mars:'♂️', Mercury:'☿️', Jupiter:'♃', Venus:'♀️', Saturn:'♄' }};
const TIER_ORD = {{ Gold:4, Good:3, Caution:2, Avoid:1 }};

let activeDomain = 'ALL'; // 'ALL' or one of VORDER ('D10','D2','D3','D4','D7','D9','D16')
let selectedDateIso = DAYS[0].date_iso;
let showNight = false;
let horaMode = DATA.meta.hora_mode || 'equal';
let simIstMs = null;
let drawerState = {{ dayIso: null, slotIdx: null, focusVarga: null, subIdx: {{}} }};

function esc(s) {{
  return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
}}

function getNowParts() {{
  const wallMs = simIstMs !== null ? simIstMs : (Date.now() + TZ_OFF_MIN * 60000);
  const d = new Date(wallMs);
  const yyyy = d.getUTCFullYear(), mm = String(d.getUTCMonth() + 1).padStart(2, '0'), dd = String(d.getUTCDate()).padStart(2, '0');
  const hh = d.getUTCHours(), mi = d.getUTCMinutes(), ss = d.getUTCSeconds();
  return {{
    wallMs, iso: `${{yyyy}}-${{mm}}-${{dd}}`, hh, mi, ss,
    minOfDay: hh * 60 + mi + ss / 60.0,
    hhmmss: `${{String(hh).padStart(2,'0')}}:${{String(mi).padStart(2,'0')}}:${{String(ss).padStart(2,'0')}}`,
    prettyDate: d.toLocaleDateString('en-US', {{ weekday:'short', month:'short', day:'numeric', year:'numeric', timeZone:'UTC' }})
  }};
}}

function resolveVedicNow(now) {{
  let idx = DAY_MAP[now.iso];
  if (idx !== undefined) {{
    const dayObj = DAYS[idx];
    if (now.minOfDay < dayObj.sr_min) {{
      if (idx > 0) return {{ dayIdx: idx - 1, day: DAYS[idx - 1], relMin: now.minOfDay + 1440, inRange: true }};
      if (PREV_DAY) return {{ dayIdx: -1, day: PREV_DAY, relMin: now.minOfDay + 1440, inRange: true }};
    }}
    return {{ dayIdx: idx, day: dayObj, relMin: now.minOfDay, inRange: true }};
  }}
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
  const d = Math.floor(sec / 86400), h = Math.floor((sec % 86400) / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  const hms = `${{String(h).padStart(2,'0')}}:${{String(m).padStart(2,'0')}}:${{String(s).padStart(2,'0')}}`;
  return d > 0 ? `${{d}}d ${{hms}}` : hms;
}}

function fmtMinHHMM(min) {{
  const off = Math.floor(min / 1440), m = Math.round(min % 1440);
  return `${{String(Math.floor(m / 60) % 24).padStart(2,'0')}}:${{String(m % 60).padStart(2,'0')}}${{off > 0 ? ' (+1)' : ''}}`;
}}

function slotEpochMs(dateIso, relMin) {{ return Date.parse(dateIso + 'T00:00:00Z') + relMin * 60000; }}

function slotRankSort(a, b) {{
  const ap = (b.is_apex ? 1 : 0) - (a.is_apex ? 1 : 0);
  if (ap !== 0) return ap;
  const td = (TIER_ORD[b.tier] || 0) - (TIER_ORD[a.tier] || 0);
  if (td !== 0) return td;
  if (b.pvr_score !== a.pvr_score) return b.pvr_score - a.pvr_score;
  if (b.d1_score !== a.d1_score) return b.d1_score - a.d1_score;
  return b.dur_m - a.dur_m;
}}

function matchesDomain(s) {{
  if (activeDomain === 'ALL') return true;
  return s.vargas && s.vargas[activeDomain] && s.vargas[activeDomain].best_score >= 3.8;
}}

function getDayRankedSlots(day) {{
  const wakes = day.slots.filter(s => !s.is_night).slice().sort(slotRankSort);
  const rankMap = new Map();
  wakes.forEach((s, i) => rankMap.set(s, i + 1));
  return {{ wakes, rankMap }};
}}

/* North Indian Diamond Kundli SVG Generator (220x220) */
const NI_POLYS = {{
  1: '110,110 55,55 110,0 165,55',
  2: '0,0 110,0 55,55',
  3: '0,0 55,55 0,110',
  4: '110,110 55,55 0,110 55,165',
  5: '0,110 55,165 0,220',
  6: '0,220 55,165 110,220',
  7: '110,110 55,165 110,220 165,165',
  8: '110,220 165,165 220,220',
  9: '220,110 165,165 220,220',
  10: '110,110 165,55 220,110 165,165',
  11: '220,0 165,55 220,110',
  12: '110,0 220,0 165,55'
}};
const NI_NUM_POS = {{
  1:[110,99], 2:[55,44], 3:[42,58], 4:[96,114], 5:[42,167], 6:[55,180],
  7:[110,128], 8:[165,180], 9:[178,167], 10:[124,114], 11:[178,58], 12:[165,44]
}};
const NI_PL_POS = {{
  1:[110,50], 2:[55,21], 3:[20,58], 4:[50,113], 5:[20,165], 6:[55,204],
  7:[110,170], 8:[165,204], 9:[200,165], 10:[170,113], 11:[200,58], 12:[165,21]
}};

function renderNorthIndianSvg(lagnaNum, housesObj, karyaHouses, centerTag) {{
  const kSet = new Set(karyaHouses || []);
  let highlights = '';
  for (let h = 1; h <= 12; h++) {{
    if (kSet.has(h)) {{
      highlights += `<polygon points="${{NI_POLYS[h]}}" fill="rgba(16,185,129,.18)" />`;
    }} else if (h === 1) {{
      highlights += `<polygon points="${{NI_POLYS[1]}}" fill="rgba(99,102,241,.12)" />`;
    }}
  }}
  let labels = '';
  for (let h = 1; h <= 12; h++) {{
    const signNum = ((lagnaNum - 1 + h - 1) % 12) + 1;
    const [nx, ny] = NI_NUM_POS[h];
    labels += `<text x="${{nx}}" y="${{ny}}" text-anchor="middle" font-size="9.5" font-weight="700" fill="${{h === 1 ? '#fde047' : '#7dd3fc'}}">${{signNum}}</text>`;
    const pls = (housesObj && housesObj[String(h)]) ? housesObj[String(h)] : [];
    if (pls.length) {{
      const [px, py] = NI_PL_POS[h];
      const rows = [];
      for (let i = 0; i < pls.length; i += 2) rows.push(pls.slice(i, i + 2).join(' '));
      const lineH = 11.5;
      const startY = py - ((rows.length - 1) * lineH) / 2;
      rows.forEach((line, idx) => {{
        labels += `<text x="${{px}}" y="${{(startY + idx * lineH).toFixed(1)}}" text-anchor="middle" font-size="9.8" font-weight="800" fill="#f8fafc">${{esc(line)}}</text>`;
      }});
    }}
  }}
  return `<svg viewBox="0 0 220 220" xmlns="http://www.w3.org/2000/svg">
    <rect x="1" y="1" width="218" height="218" rx="4" fill="#0b1326" stroke="#475e8a" stroke-width="1.6"/>
    ${{highlights}}
    <line x1="0" y1="0" x2="220" y2="220" stroke="#3b517a" stroke-width="1.2"/>
    <line x1="220" y1="0" x2="0" y2="220" stroke="#3b517a" stroke-width="1.2"/>
    <polygon points="110,1 219,110 110,219 1,110" fill="none" stroke="#4f6b9e" stroke-width="1.3"/>
    ${{labels}}
    <text x="110" y="113" text-anchor="middle" font-size="8.5" font-weight="800" fill="#94a3b8">${{esc(centerTag)}}</text>
  </svg>`;
}}

/* Chrome & Filters */
function initChrome() {{
  const box = document.getElementById('domainChips');
  const chips = [
    `<button class="dom-btn active" data-dom="ALL" onclick="setDomain('ALL')">⭐ All Areas (Unified PVR)</button>`,
    ...VORDER.map(vk => `<button class="dom-btn" data-dom="${{vk}}" onclick="setDomain('${{vk}}')">${{VMETA[vk].icon}} ${{esc(VMETA[vk].short)}} (${{vk}})</button>`)
  ];
  box.innerHTML = chips.join('');
  updateDomainDesc();

  const picker = document.getElementById('dayPicker');
  picker.innerHTML = DAYS.map(d => `<option value="${{d.date_iso}}">${{esc(d.full_date)}}</option>`).join('');
  const vn = resolveVedicNow(getNowParts());
  selectedDateIso = (DAY_MAP[vn.day.date_iso] !== undefined) ? vn.day.date_iso : DAYS[0].date_iso;
  picker.value = selectedDateIso;
  document.getElementById('simDate').min = DAYS[0].date_iso;
  document.getElementById('simDate').max = DAYS[DAYS.length - 1].date_iso;
  document.getElementById('simDate').value = selectedDateIso;
}}

function updateDomainDesc() {{
  const el = document.getElementById('domainDesc');
  if (activeDomain === 'ALL') {{
    el.innerHTML = '<strong>Single Unified PVR Score (0–20):</strong> Panchanga 5-Tattvas (/8) + Live D1 &amp; Equal Hora (/12). Each window automatically spotlights its strongest Sub-Hora Divisional Charts (≥ 4.0/5). Click any slot to inspect all 8 North Indian charts.';
  }} else {{
    const m = VMETA[activeDomain];
    el.innerHTML = `<strong>${{m.icon}} Filtering for ${{esc(m.label)}} [${{esc(m.formula_label)}} ≥ 3.8/5]:</strong> ${{esc(m.desc)}} (Unified PVR Score remains unchanged.)`;
  }}
}}

function setDomain(dom) {{
  activeDomain = dom;
  document.querySelectorAll('.dom-btn').forEach(b => b.classList.toggle('active', b.dataset.dom === dom));
  updateDomainDesc();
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
  const nxt = Math.max(0, Math.min(DAYS.length - 1, (DAY_MAP[selectedDateIso] || 0) + delta));
  selectDay(DAYS[nxt].date_iso);
}}
function jumpToday() {{ const vn = resolveVedicNow(getNowParts()); selectDay(DAY_MAP[vn.day.date_iso] !== undefined ? vn.day.date_iso : DAYS[0].date_iso); switchTab('today'); }}
function openDayInToday(iso) {{ selectDay(iso); switchTab('today'); window.scrollTo({{ top:0, behavior:'smooth' }}); }}
function toggleHoraMode() {{ horaMode = (horaMode === 'equal') ? 'mahakala' : 'equal'; tickLive(); }}
function toggleNight() {{ showNight = !showNight; document.getElementById('btnNight').classList.toggle('active', showNight); renderDaySlots(); }}
function toggleSim() {{ document.getElementById('simBar').classList.toggle('open'); document.getElementById('btnSim').classList.toggle('active'); }}
function applySim() {{
  const dv = document.getElementById('simDate').value, tv = document.getElementById('simTime').value || '12:00';
  if (!dv) return;
  simIstMs = Date.parse(`${{dv}}T${{tv}}:00Z`);
  const _svn = resolveVedicNow(getNowParts());
  selectedDateIso = (DAY_MAP[_svn.day.date_iso] !== undefined) ? _svn.day.date_iso : DAYS[0].date_iso;
  document.getElementById('dayPicker').value = selectedDateIso;
  renderAll();
}}
function clearSim() {{ simIstMs = null; jumpToday(); }}

/* Live 1-Second Tick */
function tickLive() {{
  const now = getNowParts();
  document.getElementById('clockTime').textContent = now.hhmmss;
  document.getElementById('clockDot').classList.toggle('sim-dot', simIstMs !== null);
  const vn = resolveVedicNow(now);
  document.getElementById('clockDate').textContent = `${{simIstMs !== null ? '[SIM] ' : ''}}${{now.prettyDate}} · ${{vn.inRange ? 'Vedic Day: ' + vn.day.full_date : 'Viewing ' + selectedDateIso}}`;
  renderLiveCards(now, vn);
  updateTimelineNeedle(now, vn);
}}

function renderLiveCards(now, vn) {{
  const vDay = vn.day, rel = vn.relMin;

  // 1. Active Hora Card (Equal + Companion Mahakala)
  const eqList = vDay.horas, mkList = vDay.horas_mahakala || vDay.horas;
  const pList = horaMode === 'mahakala' ? mkList : eqList;
  const aList = horaMode === 'mahakala' ? eqList : mkList;
  const findH = lst => lst.find(h => rel >= h.start_min && rel < h.end_min) || (rel < lst[0].start_min ? lst[0] : lst[lst.length - 1]);
  const curH = findH(pList), altH = findH(aList);
  const hIdx = pList.indexOf(curH);
  const nxtDayList = (vn.dayIdx + 1 >= 0 && vn.dayIdx + 1 < DAYS.length) ? (horaMode === 'mahakala' ? (DAYS[vn.dayIdx + 1].horas_mahakala || DAYS[vn.dayIdx + 1].horas) : DAYS[vn.dayIdx + 1].horas) : null;
  const nxtH = pList[hIdx + 1] || (nxtDayList ? nxtDayList[0] : null);
  const remH = Math.max(0, (curH.end_min - rel) * 60);
  const pctH = Math.max(0, Math.min(100, ((rel - curH.start_min) / Math.max(1, curH.end_min - curH.start_min)) * 100));
  const hBadges = (curH.is_dasa ? '<span class="chip chip-dasa">⚡ Active Dasa</span>' : '') + (curH.is_yk ? '<span class="chip chip-yk">★ Yogakaraka</span>' : '');
  document.getElementById('cardHora').innerHTML = `
    <div class="card-kicker">
      <span>${{horaMode === 'mahakala' ? 'Mahakala Hora (Day/Night)' : 'JHora Hora Lord (Equal 1h)'}}</span>
      <button class="btn" style="padding:2px 7px;font-size:.65rem;" onclick="toggleHoraMode()">⇄ ${{horaMode === 'mahakala' ? 'Equal' : 'Mahakala'}}</button>
    </div>
    <div class="hora-title">${{PLANET_ICON[curH.lord] || '🪐'}} ${{esc(curH.lord)}} Hora <span style="font-size:.74rem;color:#93c5fd;">${{esc(curH.label)}} · ${{fmtMinHHMM(curH.start_min)}}–${{fmtMinHHMM(curH.end_min)}}</span> ${{hBadges}}</div>
    <div class="countdown-big">${{vn.inRange ? fmtCountdown(remH) : '—'}} <span style="font-size:.74rem;color:#94a3b8;font-weight:500;">remaining</span></div>
    <div class="prog-track"><div class="prog-fill" style="width:${{pctH.toFixed(1)}}%"></div></div>
    <div class="card-meta">Natal Power: <strong>${{esc(curH.note)}}</strong></div>
    <div class="card-meta">Next: <strong>${{nxtH ? (PLANET_ICON[nxtH.lord] + ' ' + nxtH.lord + ' at ' + fmtMinHHMM(curH.end_min)) : 'Next Sunrise'}}</strong></div>
    <div class="card-meta" style="color:#93c5fd;margin-top:5px;padding-top:5px;border-top:1px dotted #33486e;">${{horaMode === 'mahakala' ? 'JHora Equal Hora' : 'Mahakala Hora'}}: <strong>${{PLANET_ICON[altH.lord] || ''}} ${{esc(altH.lord)}}</strong> (${{esc(altH.label)}} · ${{fmtMinHHMM(altH.start_min)}}–${{fmtMinHHMM(altH.end_min)}})</div>
  `;

  // 2. Right-Now Window Status
  const cardNow = document.getElementById('cardNow');
  cardNow.className = 'live-card';
  const curExcl = vDay.exclusions.find(e => rel >= e.start_min && rel < e.end_min);
  const curSlotIdx = vDay.slots.findIndex(s => rel >= s.start_min && rel < s.end_min);
  const curSlot = curSlotIdx >= 0 ? vDay.slots[curSlotIdx] : null;
  if (curExcl) {{
    cardNow.classList.add('state-excl');
    cardNow.innerHTML = `
      <div class="card-kicker" style="color:#fda4af;"><span>⛔ Right Now — Exclusion</span><span>${{esc(curExcl.label)}}</span></div>
      <div class="hora-title" style="color:#fecdd3;">${{esc(curExcl.name)}}</div>
      <div class="countdown-big" style="color:#fb7185;">${{fmtCountdown((curExcl.end_min - rel) * 60)}} <span style="font-size:.74rem;color:#fda4af;font-weight:500;">until clear</span></div>
      <div class="card-meta">Hold new starts and commitments until ${{fmtMinHHMM(curExcl.end_min)}} IST.</div>
    `;
  }} else if (curSlot) {{
    const stCls = curSlot.is_apex ? 'state-apex' : (curSlot.tier === 'Gold' ? 'state-gold' : (curSlot.tier === 'Good' ? 'state-good' : ''));
    if (stCls) cardNow.classList.add(stCls);
    const spHtml = curSlot.spotlights.slice(0, 3).map(sp =>
      `<span class="sp-card ${{sp.strength === 'prime' ? '' : 'sp-good'}}" onclick="openDrawer('${{vDay.date_iso}}',${{curSlotIdx}},'${{sp.varga}}')">${{sp.icon}} ${{sp.varga}} ${{esc(sp.short)}} <strong>${{sp.score.toFixed(1)}}</strong> <span class="sp-time">${{esc(sp.time_str)}}</span></span>`
    ).join('');
    cardNow.innerHTML = `
      <div class="card-kicker"><span>${{curSlot.is_apex ? '🏆 PRIME APEX LIVE' : curSlot.tier.toUpperCase() + ' WINDOW LIVE'}}</span><button class="btn" style="padding:2px 7px;font-size:.66rem;" onclick="openDrawer('${{vDay.date_iso}}',${{curSlotIdx}},null)">🗺 8 Charts</button></div>
      <div class="hora-title">${{esc(curSlot.lagna_name)}} <span class="sav sav-high">SAV ${{curSlot.sav}}</span> <span style="color:#fde047;">${{curSlot.pvr_score.toFixed(1)}}/20</span></div>
      <div class="countdown-big">${{fmtCountdown((curSlot.end_min - rel) * 60)}} <span style="font-size:.74rem;color:#94a3b8;font-weight:500;">left</span></div>
      <div style="margin-top:5px;">${{spHtml || '<span class="mini">Routine / Prep window</span>'}}</div>
    `;
  }} else {{
    cardNow.innerHTML = `
      <div class="card-kicker"><span>⏸ Between Muhurta Windows</span><span>${{esc(vDay.full_date)}}</span></div>
      <div class="hora-title" style="font-size:1.1rem;">Standard / Non-Panchaka Time</div>
      <div class="card-meta" style="margin-top:8px;">No Panchaka Rahita window active this minute. Prepare now and execute during the next ranked window →</div>
      <div class="card-meta">Yoga: <strong class="y-${{vDay.yoga_status.toLowerCase()}}">${{esc(vDay.yoga)}}</strong> · Moon: <strong>${{esc(vDay.moon_hdr)}}</strong></div>
    `;
  }}

  // 3. Next Windows Countdowns
  let nextGood = null, nextGold = null, nextApex = null, nextDom = null;
  for (const d of DAYS) {{
    for (let si = 0; si < d.slots.length; si++) {{
      const s = d.slots[si];
      if (s.is_night) continue;
      const sMs = slotEpochMs(d.date_iso, s.start_min);
      if (sMs <= now.wallMs) continue;
      if (!nextGood && (s.tier === 'Gold' || s.tier === 'Good')) nextGood = {{ d, s, si, sMs }};
      if (!nextGold && s.tier === 'Gold') nextGold = {{ d, s, si, sMs }};
      if (!nextApex && s.is_apex) nextApex = {{ d, s, si, sMs }};
      if (activeDomain !== 'ALL' && !nextDom && matchesDomain(s) && (s.tier === 'Gold' || s.tier === 'Good')) nextDom = {{ d, s, si, sMs }};
      if (nextGood && nextGold && nextApex && (activeDomain === 'ALL' || nextDom)) break;
    }}
  }}
  const nb = (lbl, it, isApex) => !it ? `<div class="next-item"><div class="mini">${{lbl}}: None remaining</div></div>` : `
    <div class="next-item" onclick="openDayInToday('${{it.d.date_iso}}')">
      <div class="next-row"><strong style="font-size:.76rem;">${{lbl}}</strong><span class="next-cd ${{isApex ? 'apex-cd' : ''}}">in ${{fmtCountdown((it.sMs - now.wallMs) / 1000)}}</span></div>
      <div class="mini" style="color:#e2e8f0;margin-top:2px;"><strong>${{esc(it.d.full_date)}}</strong> · ${{esc(it.s.time_str)}} · ${{esc(it.s.lagna_short)}} · ${{esc(it.s.hora_lord)}} Hora · <strong>${{it.s.pvr_score.toFixed(1)}}/20</strong></div>
    </div>`;
  document.getElementById('cardNext').innerHTML = `
    <div class="card-kicker"><span>⏳ Next Waking Windows</span><span>Click to jump</span></div>
    ${{activeDomain !== 'ALL' ? nb(VMETA[activeDomain].icon + ' Next ' + VMETA[activeDomain].short + ' (' + activeDomain + ')', nextDom, false) : ''}}
    ${{nb('✓ Next Good/Gold', nextGood, false)}}
    ${{nextGold && (!nextGood || nextGold.sMs !== nextGood.sMs) ? nb('★ Next Gold', nextGold, false) : ''}}
    ${{nb('🏆 Next Prime Apex', nextApex, true)}}
  `;
}}

function renderTimeline() {{
  const d = DAYS[DAY_MAP[selectedDateIso]];
  const span = d.next_sr_min - d.sr_min;
  const pct = m => Math.max(0, Math.min(100, ((m - d.sr_min) / span) * 100));
  document.getElementById('stripTitle').textContent = `24-Hour Vedic Day Timeline — ${{d.full_date}} (Sunrise ${{d.sr}} → Next Sunrise)`;
  let segs = d.exclusions.map(e => {{
    const l = pct(e.start_min), r = pct(e.end_min);
    return r > l ? `<div class="tl-seg tl-excl" style="left:${{l}}%;width:${{r - l}}%;" title="${{esc(e.name)}} (${{esc(e.label)}})"></div>` : '';
  }}).join('');
  segs += d.slots.map((s, idx) => {{
    const l = pct(s.start_min), r = pct(s.end_min);
    const cls = s.is_apex ? 'tl-apex' : ('tl-' + s.tier.toLowerCase());
    return `<div class="tl-seg ${{cls}}" style="left:${{l}}%;width:${{Math.max(.5, r - l)}}%;" onclick="openDrawer('${{d.date_iso}}',${{idx}},null)" title="${{esc(s.time_str)}} · ${{esc(s.lagna_name)}} · ${{esc(s.hora_lord)}} Hora · PVR ${{s.pvr_score.toFixed(1)}}/20"></div>`;
  }}).join('');
  segs += `<div class="tl-sunset" style="left:${{pct(d.ss_min)}}%;" title="Sunset ${{d.ss}}"></div><div class="tl-now" id="tlNowNeedle" style="display:none;"></div>`;
  document.getElementById('timelineBar').innerHTML = segs;
  document.getElementById('timelineAxis').innerHTML =
    `<span>☀ ${{d.sr}}</span><span>${{fmtMinHHMM(d.sr_min + span * .25)}}</span><span>🌇 ${{d.ss}}</span><span>${{fmtMinHHMM(d.sr_min + span * .75)}}</span><span>☀ ${{fmtMinHHMM(d.next_sr_min)}}</span>`;
}}

function updateTimelineNeedle(now, vn) {{
  const n = document.getElementById('tlNowNeedle');
  if (!n) return;
  if (vn.inRange && vn.day.date_iso === selectedDateIso) {{
    n.style.left = Math.max(0, Math.min(100, ((vn.relMin - vn.day.sr_min) / (vn.day.next_sr_min - vn.day.sr_min)) * 100)) + '%';
    n.style.display = 'block';
  }} else n.style.display = 'none';
}}

function renderDayInfo() {{
  const d = DAYS[DAY_MAP[selectedDateIso]];
  const {{ wakes }} = getDayRankedSlots(d);
  const top = wakes[0];
  const alertHtml = d.alerts.length ? `<div class="alert-bar"><strong>⚡ Sensitive Natal Transits (±3°):</strong> ${{d.alerts.map(a => `<span class="alert-chip">${{esc(a)}}</span>`).join('')}}</div>` : '';
  document.getElementById('dayInfoCard').innerHTML = `
    <div class="day-info-top">
      <div>
        <h2>${{esc(d.full_date)}} <span style="font-size:.73rem;background:#263759;padding:2px 8px;border-radius:6px;margin-left:6px;">Vara: ${{esc(d.vara_lord)}}</span></h2>
        <div class="mini" style="font-size:.79rem;color:#cbd5e1;">☀ ${{d.sr}} – ${{d.ss}} · Moon: <strong>${{esc(d.moon_hdr)}}</strong> · Sunrise: ${{esc(d.sunrise_tithi)}} · ${{esc(d.sunrise_nak)}} · Yoga: <span class="y-${{d.yoga_status.toLowerCase()}}">${{esc(d.yoga)}}</span></div>
      </div>
      ${{top ? `<div style="text-align:right;font-size:.79rem;"><div style="color:#6ee7b7;font-weight:800;">★ #1 Today (PVR): ${{top.pvr_score.toFixed(1)}}/20</div><div>${{esc(top.time_str)}} · ${{esc(top.lagna_short)}} · ${{esc(top.hora_lord)}} Hora</div></div>` : ''}}
    </div>
    <div class="dasa-strip">
      <span class="dasa-pill">Vimsottari: <strong>${{esc(d.dasas.vimsottari || '—')}}</strong></span>
      <span class="dasa-pill">Ashtottari: <strong>${{esc(d.dasas.ashtottari || '—')}}</strong></span>
      <span class="dasa-pill">Moola: <strong>${{esc(d.dasas.moola || '—')}}</strong></span>
      <span class="dasa-pill">Sudasa: <strong>${{esc(d.dasas.sudasa || '—')}}</strong></span>
    </div>
    ${{alertHtml}}
    <div class="excl-row"><span><strong>Exclusions:</strong></span>${{d.exclusions.map(e => `<span><strong>${{esc(e.name)}}:</strong> ${{esc(e.label)}}</span>`).join('')}}</div>
  `;
}}

function renderDaySlots() {{
  const d = DAYS[DAY_MAP[selectedDateIso]];
  const tierF = document.getElementById('fTier').value;
  const sortMode = document.getElementById('fSort').value;
  const {{ rankMap }} = getDayRankedSlots(d);
  const vn = resolveVedicNow(getNowParts());

  let list = d.slots.map((s, origIdx) => ({{ s, origIdx, rk: rankMap.get(s) || 999 }})).filter(({{ s }}) => {{
    if (s.is_night && !showNight) return false;
    if (!matchesDomain(s)) return false;
    if (tierF === 'APEX') return s.is_apex;
    if (tierF === 'GOLD_GOOD') return s.tier === 'Gold' || s.tier === 'Good';
    if (tierF === 'OVERRIDE') return s.is_override;
    if (tierF !== 'ALL') return s.tier === tierF;
    return true;
  }});
  if (sortMode === 'rank') {{
    list.sort((a, b) => (a.s.is_night !== b.s.is_night) ? (a.s.is_night ? 1 : -1) : slotRankSort(a.s, b.s));
  }}
  document.getElementById('slotVisCount').textContent = `Showing ${{list.length}} of ${{d.slots.length}} slots`;

  const body = document.getElementById('daySlotsBody');
  if (!list.length) {{
    body.innerHTML = '<tr><td colspan="5" style="text-align:center;color:#94a3b8;padding:18px;">No slots match this filter on this day.</td></tr>';
    return;
  }}

  body.innerHTML = list.map(({{ s, origIdx, rk }}) => {{
    const isNow = vn.inRange && vn.day.date_iso === d.date_iso && vn.relMin >= s.start_min && vn.relMin < s.end_min;
    const savCls = s.sav >= 33 ? 'sav-super' : (s.sav >= 29 ? 'sav-high' : (s.sav >= 26 ? 'sav-mid' : 'sav-low'));
    const hpCls = s.d1_bk.h >= 2.5 ? 'hp-top' : (s.d1_bk.h >= 1.5 ? 'hp-mid' : 'hp-low');
    let ribs = (isNow ? '<span class="rib rib-now">● LIVE</span>' : '') +
               (s.is_apex ? '<span class="rib rib-apex">🏆 PRIME APEX</span>' : '') +
               (s.is_override ? '<span class="rib rib-ovr">⚡ OVERRIDE</span>' : '') +
               (rk === 1 && !s.is_night && (s.tier === 'Gold' || s.tier === 'Good') ? '<span class="rib rib-best">★ #1 TODAY</span>' : '') +
               (s.is_night ? '<span class="rib rib-night">🌙 Night</span>' : '');
    const boosts = (s.jb ? '<span class="chip chip-jup">♃ Jup→Lag</span>' : '') +
                   (s.abh ? '<span class="chip chip-abh">☀ Abhijit</span>' : '') +
                   (s.is_dasa_hora ? '<span class="chip chip-dasa">⚡ Dasa Hora</span>' : (s.is_yk_hora ? `<span class="chip chip-yk">★ ${{s.hora_lord}} YK</span>` : '')) +
                   (s.cond_flags.length ? `<span class="chip chip-cond">⚠ ${{esc(s.cond_flags[0])}}</span>` : '');

    // Show top 3 spotlights (plus activeDomain first if filtered)
    let spList = s.spotlights.slice();
    if (activeDomain !== 'ALL' && s.vargas[activeDomain]) {{
      const vo = s.vargas[activeDomain];
      spList = [{{ varga: activeDomain, icon: VMETA[activeDomain].icon, short: VMETA[activeDomain].short, score: vo.best_score, lagna: vo.best_lagna, time_str: vo.best_time, strength: vo.best_score >= 4.0 ? 'prime' : 'good' }},
                ...spList.filter(x => x.varga !== activeDomain)];
    }}
    const spHtml = spList.slice(0, 3).map(sp =>
      `<span class="sp-card ${{sp.strength === 'prime' ? '' : 'sp-good'}}" onclick="event.stopPropagation();openDrawer('${{d.date_iso}}',${{origIdx}},'${{sp.varga}}')" title="Click to inspect ${{sp.varga}} North Indian Kundli">${{sp.icon}} <strong>${{sp.varga}} ${{esc(sp.short)}}</strong> ${{sp.score.toFixed(1)}}/5 · ${{sp.lagna}} <span class="sp-time">${{esc(sp.time_str)}}</span></span>`
    ).join('');

    return `
      <tr onclick="openDrawer('${{d.date_iso}}',${{origIdx}},null)" style="cursor:pointer;" class="tier-${{s.tier.toLowerCase()}}-row ${{isNow ? 'row-now' : ''}}">
        <td>
          <div style="font-weight:800;font-size:.89rem;">${{esc(s.time_str)}}</div>
          <div class="mini" style="color:#cbd5e1;">${{s.dur_m}}m · <strong>${{esc(s.lagna_name)}}</strong> <span class="sav ${{savCls}}">SAV ${{s.sav}}</span></div>
          <div>${{ribs}}</div>
          ${{s.alerts.length ? `<div style="font-size:.68rem;color:#fde047;margin-top:3px;font-weight:700;">⚡ ${{esc(s.alerts[0])}}</div>` : ''}}
        </td>
        <td>
          <div class="hora-tag ${{hpCls}}">${{PLANET_ICON[s.hora_lord] || ''}} ${{esc(s.hora_lord)}} Hora · H${{s.hora_h}}</div>
          <div class="mini">${{esc(s.hora_num_lbl)}} · ${{esc(s.hora_note)}}</div>
          <div class="mini" style="color:#e2e8f0;margin-top:3px;">Karana: <strong>${{esc(s.kar)}}</strong> (${{esc(s.klord)}})</div>
          <div>${{boosts}}</div>
        </td>
        <td>
          <div style="font-weight:800;font-size:.93rem;color:#f8fafc;">${{!s.is_night ? '#' + rk + ' · ' : ''}}${{s.pvr_score.toFixed(1)}}/20</div>
          <div style="margin-top:3px;"><span class="pill tier-${{s.tier.toLowerCase()}}">${{s.tier}}</span></div>
          <div class="mini">Panchanga: <strong>${{s.panch_score.toFixed(1)}}</strong>/8 · D1+Hora: <strong>${{s.d1_score.toFixed(1)}}</strong>/12</div>
          <div class="mini">${{esc(s.tithi_short)}} · ${{esc(s.nak_full)}} (${{esc(s.ta_lbl)}})</div>
          ${{s.vetoes.length ? `<div class="ca-txt" style="font-weight:700;margin-top:2px;">Veto: ${{esc(s.vetoes.join(', '))}}</div>` : ''}}
        </td>
        <td>
          <div>${{spHtml || '<span class="mini">No divisional peak ≥ 3.4/5 — routine work</span>'}}</div>
          ${{s.hi.length ? `<div class="hi-txt">+ ${{esc(s.hi.slice(0, 3).join(' · '))}}</div>` : ''}}
          ${{s.ca.length ? `<div class="ca-txt">⚠ ${{esc(s.ca.slice(0, 2).join(' · '))}}</div>` : ''}}
        </td>
        <td>
          <button class="btn" onclick="event.stopPropagation();openDrawer('${{d.date_iso}}',${{origIdx}},null)">🗺 8 Charts</button>
        </td>
      </tr>`;
  }}).join('');
}}

/* Click-to-Inspect North Indian 8-Chart Drawer */
function getDayByIso(iso) {{
  if (DAY_MAP[iso] !== undefined) return DAYS[DAY_MAP[iso]];
  if (PREV_DAY && PREV_DAY.date_iso === iso) return PREV_DAY;
  return DAYS[0];
}}
function openDrawer(dayIso, slotIdx, focusVarga) {{
  drawerState = {{ dayIso, slotIdx, focusVarga, subIdx: {{}} }};
  const d = getDayByIso(dayIso);
  const s = d.slots[slotIdx];
  VORDER.forEach(vk => {{
    const sws = s.vargas[vk].sub_windows || [];
    let bestI = 0;
    sws.forEach((w, i) => {{ if (w.score > sws[bestI].score) bestI = i; }});
    drawerState.subIdx[vk] = bestI;
  }});
  renderDrawer();
  document.getElementById('chartDrawer').classList.add('open');
  document.body.style.overflow = 'hidden';
}}

function closeDrawer() {{
  document.getElementById('chartDrawer').classList.remove('open');
  document.body.style.overflow = '';
}}

function selectSubWindow(vk, idx) {{
  drawerState.subIdx[vk] = idx;
  renderDrawer();
}}

function renderDrawer() {{
  const d = getDayByIso(drawerState.dayIso);
  const s = d.slots[drawerState.slotIdx];
  document.getElementById('drawerTitle').innerHTML =
    `${{esc(d.full_date)}} · ${{esc(s.time_str)}} (${{s.dur_m}}m) · ${{esc(s.lagna_name)}} · ${{esc(s.hora_lord)}} Hora — <span style="color:#fde047;">PVR ${{s.pvr_score.toFixed(1)}}/20 (${{s.tier}})</span>`;
  document.getElementById('drawerSub').innerHTML =
    `Panchanga ${{s.panch_score.toFixed(1)}}/8 (Chandra ${{s.c_pts}} · Tara ${{s.ta_pts}} · Tithi ${{s.ti_pts}} · Yoga ${{s.y_pts}} · Kar/Var ${{s.kv_pts}}) · D1+Hora ${{s.d1_score.toFixed(1)}}/12 · ${{esc(s.tithi_short)}} (${{esc(s.t_role)}}) · ${{esc(s.nak_full)}} · Karana: ${{esc(s.kar)}}${{s.cond_flags.length ? ' · ⚠ ' + esc(s.cond_flags.join(' | ')) : ''}}`;

  // Card 1: D1 Foundation Chart
  const d1Card = `
    <div class="kundli-card k-prime">
      <div class="k-hdr">
        <span class="k-title">🌐 D1 Rashi (Foundation · SAV ${{s.sav}})</span>
        <span class="k-score ks-hi">PVR ${{s.pvr_score.toFixed(1)}}/20</span>
      </div>
      <div class="mini" style="color:#cbd5e1;">Lagna: <strong>${{esc(s.lagna_name)}}</strong> · Hora: <strong>${{esc(s.hora_lord)}} (H${{s.hora_h}})</strong></div>
      <div class="k-svg-wrap">${{renderNorthIndianSvg(s.lr, s.d1_houses, [1, 10], 'D1 · ' + s.lagna_short)}}</div>
      ${{s.hi.length ? `<div class="hi-txt">+ ${{esc(s.hi.join(' · '))}}</div>` : ''}}
      ${{s.ca.length ? `<div class="ca-txt">⚠ ${{esc(s.ca.join(' · '))}}</div>` : ''}}
    </div>`;

  // Cards 2..8: All 7 Action-Area Divisional Charts with Interactive Sub-Hora Sniper Switcher
  const vCards = VORDER.map(vk => {{
    const m = VMETA[vk];
    const vo = s.vargas[vk];
    const sws = vo.sub_windows || [];
    const curI = Math.min(drawerState.subIdx[vk] || 0, Math.max(0, sws.length - 1));
    const sw = sws[curI];
    const scCls = sw.score >= 4.0 ? 'ks-hi' : (sw.score >= 3.0 ? 'ks-mid' : 'ks-lo');
    const cardCls = (drawerState.focusVarga === vk ? 'k-focus ' : '') + (sw.score >= 4.0 ? 'k-prime' : '');

    const pillsHtml = sws.map((w, idx) => {{
      const isBest = w.time_str === vo.best_time && w.score === vo.best_score;
      return `<button class="sub-pill ${{idx === curI ? 'active' : ''}} ${{isBest ? 'best-sub' : ''}}" onclick="selectSubWindow('${{vk}}',${{idx}})">${{isBest ? '★ ' : ''}}${{esc(w.time_str)}} · ${{w.lagna}} ${{w.score.toFixed(1)}}</button>`;
    }}).join('');

    return `
      <div class="kundli-card ${{cardCls}}">
        <div class="k-hdr">
          <span class="k-title">${{m.icon}} ${{vk}} ${{esc(m.short)}}</span>
          <span class="k-score ${{scCls}}">${{sw.score.toFixed(1)}}/5</span>
        </div>
        <div class="mini" style="color:#cbd5e1;">${{esc(m.formula_label)}} · Lagna: <strong>${{sw.lagna}}</strong> (Natal ${{vk}} H${{sw.natal_house}}) · Window: <strong>${{esc(sw.time_str)}}</strong></div>
        <div class="k-svg-wrap">${{renderNorthIndianSvg(sw.lagna_num, sw.houses, m.karya_houses, vk + ' · ' + sw.lagna)}}</div>
        <div class="sub-pills">${{pillsHtml}}</div>
        ${{sw.hi.length ? `<div class="hi-txt">+ ${{esc(sw.hi.join(' · '))}}</div>` : ''}}
        ${{sw.ca.length ? `<div class="ca-txt">⚠ ${{esc(sw.ca.join(' · '))}}</div>` : ''}}
      </div>`;
  }}).join('');

  document.getElementById('drawerCharts').innerHTML = d1Card + vCards;
}}

/* Week & Radar Views */
function renderWeekView() {{
  const startIdx = DAY_MAP[selectedDateIso] || 0;
  const slice = DAYS.slice(startIdx, startIdx + 7);
  const vn = resolveVedicNow(getNowParts());
  document.getElementById('weekHdr').innerHTML =
    `7-Day Rolling Forecast from <strong>${{esc(slice[0].full_date)}}</strong> · ${{activeDomain === 'ALL' ? 'Unified PVR Ranking' : VMETA[activeDomain].icon + ' Filtered for ' + VMETA[activeDomain].label}}`;
  document.getElementById('weekGrid').innerHTML = slice.map(d => {{
    const wakes = getDayRankedSlots(d).wakes.filter(matchesDomain);
    const best = wakes[0];
    const apexC = wakes.filter(s => s.is_apex).length, goldC = wakes.filter(s => s.tier === 'Gold').length, goodC = wakes.filter(s => s.tier === 'Good').length;
    const isT = vn.inRange && vn.day.date_iso === d.date_iso;
    const badge = apexC ? `<span class="rib rib-apex">🏆 ${{apexC}} Apex</span>` : (goldC ? `<span class="pill tier-gold">★ ${{goldC}} Gold</span>` : (goodC ? `<span class="pill tier-good">✓ ${{goodC}} Good</span>` : '<span class="mini">Quiet</span>'));
    const topSp = best && best.spotlights[0] ? `${{best.spotlights[0].icon}} ${{best.spotlights[0].varga}} ${{best.spotlights[0].short}} (${{best.spotlights[0].time_str}})` : '';
    return `
      <div class="week-card ${{isT ? 'is-today' : ''}}" onclick="openDayInToday('${{d.date_iso}}')">
        <div class="week-top"><strong>${{esc(d.full_date)}} ${{isT ? '<span class="rib rib-now">TODAY</span>' : ''}}</strong><div>${{badge}}</div></div>
        <div class="mini" style="color:#cbd5e1;">Moon: <strong>${{esc(d.moon_hdr)}}</strong> · Yoga: <span class="y-${{d.yoga_status.toLowerCase()}}">${{esc(d.yoga)}}</span></div>
        <div class="mini">${{esc(d.sunrise_tithi)}} · ${{esc(d.sunrise_nak)}}</div>
        ${{d.alerts.length ? `<div style="font-size:.7rem;color:#fde047;margin-top:4px;font-weight:700;">⚡ ${{esc(d.alerts[0])}}</div>` : ''}}
        <div class="week-best">
          ${{best ? `<div style="display:flex;justify-content:space-between;font-size:.79rem;"><strong>#1: ${{esc(best.time_str)}}</strong><strong style="color:#6ee7b7;">${{best.pvr_score.toFixed(1)}}/20</strong></div>
          <div class="mini" style="color:#e2e8f0;">${{esc(best.lagna_name)}} (SAV ${{best.sav}}) · ${{esc(best.hora_lord)}} Hora</div>
          ${{topSp ? `<div class="mini" style="color:#fde68a;">Best for: ${{esc(topSp)}}</div>` : ''}}` : '<div class="mini">No matching waking windows</div>'}}
        </div>
      </div>`;
  }}).join('');
}}

function renderRadarView() {{
  const allWake = [], allApex = [];
  for (const d of DAYS) {{
    d.slots.forEach((s, si) => {{
      if (s.is_night || !matchesDomain(s)) return;
      allWake.push({{ d, s, si }});
      if (s.is_apex) allApex.push({{ d, s, si }});
    }});
  }}
  allWake.sort((a, b) => slotRankSort(a.s, b.s));
  allApex.sort((a, b) => slotRankSort(a.s, b.s));

  document.getElementById('apexGrid').innerHTML = allApex.length ? allApex.map(({{ d, s, si }}, i) => `
    <div class="apex-card" onclick="openDrawer('${{d.date_iso}}',${{si}},null)">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
        <strong style="color:#fef08a;font-size:.85rem;">#${{i + 1}} · ${{esc(d.full_date)}}</strong>
        <span style="font-size:.73rem;font-weight:800;background:rgba(250,204,21,.2);color:#fde047;padding:2px 8px;border-radius:999px;">PVR ${{s.pvr_score.toFixed(1)}}/20</span>
      </div>
      <div style="font-size:.88rem;margin:4px 0;"><strong>${{esc(s.time_str)}}</strong> <span class="mini">(${{s.dur_m}}m)</span> · ${{esc(s.lagna_name)}} <span class="sav sav-high">SAV ${{s.sav}}</span></div>
      <div class="mini" style="color:#e2e8f0;">${{PLANET_ICON[s.hora_lord] || ''}} <strong>${{esc(s.hora_lord)}} Hora</strong> (H${{s.hora_h}}) · Karana: ${{esc(s.kar)}}</div>
      <div style="margin-top:5px;">${{s.spotlights.slice(0, 2).map(sp => `<span class="sp-card">${{sp.icon}} ${{sp.varga}} ${{esc(sp.short)}} ${{sp.score.toFixed(1)}} <span class="sp-time">${{esc(sp.time_str)}}</span></span>`).join('')}}</div>
    </div>`).join('') : '<div class="mini">No Prime Apex slots match the current domain filter.</div>';

  document.getElementById('lbTitle').textContent = `🏅 Top 25 Waking Windows — ${{activeDomain === 'ALL' ? 'Unified PVR Ranking' : VMETA[activeDomain].label}}`;
  document.getElementById('lbBody').innerHTML = allWake.slice(0, 25).map(({{ d, s, si }}, i) => `
    <tr onclick="openDrawer('${{d.date_iso}}',${{si}},null)" style="cursor:pointer;" class="tier-${{s.tier.toLowerCase()}}-row">
      <td><strong>#${{i + 1}}</strong></td>
      <td><strong>${{esc(d.full_date)}}</strong></td>
      <td><strong>${{esc(s.time_str)}}</strong> <span class="mini">(${{s.dur_m}}m)</span></td>
      <td>${{esc(s.lagna_name)}} <span class="sav sav-mid">SAV ${{s.sav}}</span></td>
      <td><strong>${{esc(s.hora_lord)}}</strong> (H${{s.hora_h}}) · ${{esc(s.kar)}}</td>
      <td>${{s.spotlights.slice(0, 2).map(sp => `${{sp.icon}} ${{sp.varga}}:${{sp.score.toFixed(1)}} (${{sp.time_str}})`).join(' · ') || '—'}}</td>
      <td>${{s.is_apex ? '<span class="rib rib-apex">🏆 APEX</span>' : `<span class="pill tier-${{s.tier.toLowerCase()}}">${{s.tier}}</span>`}}</td>
      <td><strong>${{s.pvr_score.toFixed(1)}}/20</strong></td>
    </tr>`).join('');
}}

function downloadActiveIcs() {{
  const stamp = new Date().toISOString().replace(/[-:]/g, '').slice(0, 15) + 'Z';
  const escIcs = s => String(s).replace(/\\\\/g,'\\\\\\\\').replace(/\\n/g,'\\\\n').replace(/,/g,'\\\\,').replace(/;/g,'\\\\;');
  const fmtUtc = ms => new Date(ms - TZ_OFF_MIN * 60000).toISOString().replace(/[-:]/g, '').slice(0, 15) + 'Z';
  const lines = ['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Personal Muhurta V6 PVR//EN','CALSCALE:GREGORIAN','METHOD:PUBLISH',
                 `X-WR-CALNAME:Muhurta PVR V6 (${{activeDomain}})`,`X-WR-TIMEZONE:${{DATA.meta.tz_name || 'Asia/Kolkata'}}`];
  for (const d of DAYS) {{
    const wakes = getDayRankedSlots(d).wakes.filter(matchesDomain);
    const hasGold = wakes.some(s => s.tier === 'Gold');
    wakes.forEach((s, idx) => {{
      if (!(s.is_apex || s.tier === 'Gold' || (!hasGold && s.tier === 'Good' && idx === 0))) return;
      const pre = s.is_apex ? '🏆 APEX' : (s.tier === 'Gold' ? '★ GOLD' : '✓ #1 GOOD');
      const spTxt = s.spotlights.slice(0, 2).map(sp => `${{sp.varga}} ${{sp.short}}`).join('/') || 'General';
      const sum = `${{pre}} · ${{s.lagna_short}}(SAV ${{s.sav}}) · ${{s.hora_lord}} Hora [${{s.pvr_score.toFixed(1)}}/20] — ${{spTxt}}`;
      const desc = `PVR Score: ${{s.pvr_score.toFixed(1)}}/20 (Panchanga ${{s.panch_score.toFixed(1)}}/8 | D1+Hora ${{s.d1_score.toFixed(1)}}/12)\\n` +
        s.spotlights.map(sp => `${{sp.icon}} ${{sp.varga}} ${{sp.short}}: ${{sp.score.toFixed(1)}}/5 (${{sp.lagna}} · ${{sp.time_str}})`).join('\\n') +
        `\\nKarana: ${{s.kar}} | ${{s.tithi_short}} | ${{s.nak_full}} | Yoga: ${{s.yoga}}`;
      lines.push('BEGIN:VEVENT', `UID:muhurta-v6-${{d.date_iso}}-${{Math.round(s.start_min)}}-${{activeDomain}}@panchanga`,
        `DTSTAMP:${{stamp}}`, `DTSTART:${{fmtUtc(slotEpochMs(d.date_iso, s.start_min))}}`,
        `DTEND:${{fmtUtc(slotEpochMs(d.date_iso, s.end_min))}}`,
        `SUMMARY:${{escIcs(sum)}}`, `DESCRIPTION:${{escIcs(desc)}}`, 'END:VEVENT');
    }});
  }}
  lines.push('END:VCALENDAR');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([lines.join('\\r\\n') + '\\r\\n'], {{ type:'text/calendar;charset=utf-8' }}));
  a.download = `muhurta-pvr-v6-${{activeDomain.toLowerCase()}}.ics`;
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

document.addEventListener('keydown', e => {{ if (e.key === 'Escape') closeDrawer(); }});
initChrome();
renderAll();
setInterval(tickLive, 1000);
</script>
</body>
</html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description="Live 'Today Dashboard' Web App Builder (V6 PVR Unified + 8-Chart North Indian)")
    ap.add_argument('--profile', default='natal_profile.json')
    ap.add_argument('--rolling-days', type=int)
    ap.add_argument('--start'); ap.add_argument('--end'); ap.add_argument('--jhora-tsv')
    ap.add_argument('--intent', default='general')
    ap.add_argument('--hora-mode', default='equal', choices=['equal', 'mahakala'])
    ap.add_argument('--city'); ap.add_argument('--lat', type=float); ap.add_argument('--lon', type=float)
    ap.add_argument('--tz', type=float); ap.add_argument('--tz-name'); ap.add_argument('--ayanamsa', default='TRUE_PUSHYA')
    ap.add_argument('--out-html', default='today-muhurta-dashboard.html')
    ap.add_argument('--out-ics'); ap.add_argument('--out-json')
    ap.add_argument('--ics-filter', default='top1_and_gold', choices=['apex', 'gold', 'top1_and_gold', 'gold_good'])
    args = ap.parse_args()

    profile = eng.load_profile(args.profile)
    loc = profile['default_location']
    city = args.city or loc['city']
    lat = args.lat if args.lat is not None else loc['lat']
    lon = args.lon if args.lon is not None else loc['lon']
    tz_off = args.tz if args.tz is not None else loc['tz_offset_hours']
    tz_name = args.tz_name or loc['tz_name']

    tz_now = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=tz_off)
    today_iso = None
    if args.jhora_tsv:
        astro_data = eng.JHoraTSVBackend(args.jhora_tsv).build_range()
    elif args.rolling_days:
        today_d = tz_now.date()
        today_iso = today_d.isoformat()
        # Compute from yesterday internally ONLY for pre-sunrise (00:00-06:25) Vedic rollover,
        # then remove yesterday from the visible calendar, dropdown, radar, and .ics feed!
        sd = today_d - dt.timedelta(days=1)
        ed = today_d + dt.timedelta(days=args.rolling_days - 1)
        astro_data = eng.SwissEphBackend(lat, lon, tz_off, args.ayanamsa).build_range(sd, ed)
    elif args.start and args.end:
        astro_data = eng.SwissEphBackend(lat, lon, tz_off, args.ayanamsa).build_range(
            dt.date.fromisoformat(args.start), dt.date.fromisoformat(args.end)
        )
    else:
        ap.error("Specify --rolling-days N, --start/--end, or --jhora-tsv <file>.")

    result = eng.MuhurtaScorerV5(profile).evaluate_range(astro_data, intent=args.intent, hora_mode=args.hora_mode)
    all_days_payload = serialize_engine_result(result, astro_data, profile)

    prev_day_payload = None
    if today_iso:
        prev_matches = [d for d in all_days_payload if d['date_iso'] < today_iso]
        if prev_matches:
            prev_day_payload = prev_matches[-1]
        days_payload = [d for d in all_days_payload if d['date_iso'] >= today_iso]
    else:
        days_payload = all_days_payload

    varga_meta_json = {
        vk: {
            'varga': vk, 'icon': m['icon'], 'short': m['short'], 'label': m['label'],
            'formula_label': m['formula_label'], 'karya_houses': m['karya_houses'], 'desc': m['desc'],
        }
        for vk, m in eng.VARGA_DOMAIN_META.items()
    }
    payload = {
        'meta': {
            'city': city, 'lat': lat, 'lon': lon, 'tz_offset_hours': tz_off, 'tz_name': tz_name,
            'ayanamsa': args.ayanamsa, 'hora_mode': args.hora_mode,
            'start_date': days_payload[0]['date_iso'], 'end_date': days_payload[-1]['date_iso'],
            'generated_utc': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'generated_ist': tz_now.strftime('%b %d, %H:%M IST'),
            'backend': result['backend_label'],
        },
        'varga_order': list(eng.ACTION_VARGAS),
        'varga_meta': varga_meta_json,
        'prev_day': prev_day_payload,
        'days': days_payload,
    }

    html_out = render_dashboard_html(payload)
    with open(args.out_html, 'w', encoding='utf-8') as f:
        f.write(html_out)
    print(f"Wrote V6 Today Dashboard -> {args.out_html} ({len(html_out):,} bytes, {len(days_payload)} days: {payload['meta']['start_date']} to {payload['meta']['end_date']})")

    if args.out_json:
        with open(args.out_json, 'w', encoding='utf-8') as f:
            json.dump(payload, f, indent=2)
        print(f"Wrote Schedule JSON      -> {args.out_json} ({os.path.getsize(args.out_json):,} bytes)")

    if args.out_ics:
        ics_result = dict(result)
        if today_iso:
            ics_result['days'] = [d for d in result['days'] if d['date_iso'] >= today_iso]
        ics_out, n_ev = eng.render_ics(ics_result, tz_name, tz_off, args.ics_filter)
        with open(args.out_ics, 'w', encoding='utf-8', newline='') as f:
            f.write(ics_out)
        print(f"Wrote V6 ICS Feed        -> {args.out_ics} ({n_ev} events, starting {payload['meta']['start_date']})")


if __name__ == '__main__':
    main()
