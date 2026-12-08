"""Stress test of the proposed core-pause rule for the 80/20 plan (owner request 2026-12-08).

Policies for the $8,000 core (6 tranches of $1,333.33, one every 4 weeks):
  A  buy-through     : ignore thesis breaks.
  B  current rule    : any fired break pauses everything; the 6 tranches start only when the break clears.
  C2 = C, but a severe TB5 limb (restatement/non-reliance on the statements, missed extended deadline, auditor
       resignation, Wells/enforcement) is a full pause until the company is current on its filings again.
  C  proposed rule   : TB1/TB2/TB4 (business breaks) = full pause like B; TB3/TB5 (paperwork/controls breaks) =
                       each tranche waits for the next company document date on or after its scheduled date.
Undeployed money is cash at 0%. Weekly closes; a buy executes at the close of the first week on or after its date.

Part 1: event studies on real past cases (dated from SEC filings / Reuters).
Part 2: all-history robustness on NVDA weekly closes since 1999 (delay structure only; no break history exists).
"""
import json, datetime as D, statistics as S, pathlib

R = pathlib.Path(__file__).resolve().parent
def load(p):
    d = json.load(open(p)); return [D.date.fromtimestamp(t) for t in d['t']], d['c']
NV_T, NV_C = load(R.parent / 'data/nvda_weekly_full.json')
SM_T, SM_C = load(R / 'smci_weekly.json')
CORE, N = 8000.0, 6
TR = CORE / N

def idx(T, day):
    for i, t in enumerate(T):
        if t >= day: return i
    return None

def run(T, C, buy_days, horizon_days):
    """buy_days: list of dates; returns stats at horizons (dict of label->date)."""
    buys = []
    for d in buy_days:
        i = idx(T, d)
        if i is not None: buys.append(i)
    out = {}
    for lab, hd in horizon_days.items():
        h = idx(T, hd)
        if h is None: h = len(T) - 1; lab = lab + '*'
        bought = [b for b in buys if b <= h]
        sh = sum(TR / C[b] for b in bought)
        inv = TR * len(bought)
        val = sh * C[h] + (CORE - inv)
        out[lab] = dict(value=round(val), invested=round(inv), n=len(bought),
                        avg_cost=round(inv / sh, 2) if sh else None)
    # worst mark-to-market loss on money actually deployed, from first buy to last horizon
    h_end = idx(T, max(horizon_days.values())) or len(T) - 1
    worst = 0.0
    for k in range(min(buys) if buys else h_end, h_end + 1):
        b = [x for x in buys if x <= k]
        if not b: continue
        inv = TR * len(b); v = sum(TR / C[x] for x in b) * C[k]
        worst = min(worst, (v - inv) / CORE * 100)
    out['worst_loss_pct_of_core'] = round(worst, 1)
    out['buy_dates'] = [str(T[b]) for b in buys]
    return out

def monthly(start):
    return [start + D.timedelta(weeks=4 * k) for k in range(N)]

def next_doc(sched, docs):
    return [next((d for d in docs if d >= s), None) for s in sched]

EVENTS = [
    dict(id='NVDA-2002 (TB5-type: SEC/US Attorney accounting probe, restatement, non-reliance)',
         T=NV_T, C=NV_C, start=D.date(2002, 2, 14),
         facts='2002-02-14 internal investigation announced; 2002-04-29 restatement + non-reliance (NT 10-K); 2003-09-11 SEC cease-and-desist ends the investigation',
         clears={'loose: restated 10-K/10-Q back on schedule (2002-05-22 Q1 results)': D.date(2002, 5, 22),
                 'strict: SEC matter concluded 2003-09-11': D.date(2003, 9, 11)},
         docs=[D.date(2002, 4, 29), D.date(2002, 5, 22), D.date(2002, 8, 15), D.date(2002, 11, 14), D.date(2003, 2, 13),
               D.date(2003, 5, 15), D.date(2003, 8, 14), D.date(2003, 11, 13)],
         severe=(D.date(2002, 4, 29), D.date(2002, 5, 22)),
         docs_note='2002-04-29 and 2002-05-22 from filings; later quarterly report dates approximate (mid-Feb/May/Aug/Nov)'),
    dict(id='SMCI-2024 (TB5-type: missed 10-K deadline, auditor resigned, material weaknesses)',
         T=SM_T, C=SM_C, start=D.date(2024, 8, 28),
         facts='2024-08-28 10-K deadline missed; 2024-10-30 EY resigns; 2025-02-25 10-K filed with BDO adverse ICFR opinion; material weaknesses still unremediated as of 2026-03-31',
         clears={'loose: delinquent 10-K filed 2025-02-25': D.date(2025, 2, 25),
                 'strict (your TB5 clear test): weaknesses remediated - never in the data (to 2026-12)': D.date(2099, 1, 1)},
         docs=[D.date(2024, 11, 5), D.date(2025, 2, 11), D.date(2025, 2, 25), D.date(2025, 5, 6), D.date(2025, 8, 5),
               D.date(2025, 11, 4), D.date(2026, 2, 3), D.date(2026, 5, 5), D.date(2026, 8, 4), D.date(2026, 11, 3)],
         severe=(D.date(2024, 8, 28), D.date(2025, 2, 25)),
         docs_note='quarterly report dates approximate except 2025-02-25'),
    dict(id='NVDA-2025 (TB3-type: H20 licence requirement, $5.5B charge)',
         T=NV_T, C=NV_C, start=D.date(2025, 4, 15),
         facts='2025-04-15 8-K: H20 needs a licence, ~$5.5B charge (quantified the same day); 2025-08-08 BIS starts issuing H20 licences',
         clears={'quantification clear (same day)': D.date(2025, 4, 15),
                 'licence clear 2025-08-08': D.date(2025, 8, 8)},
         docs=[D.date(2025, 5, 28), D.date(2025, 8, 27), D.date(2025, 11, 19), D.date(2026, 2, 25)],
         docs_note='NVDA earnings dates (approximate to the day)'),
    dict(id='NVDA-2022 (TB3-type: A100/H100 China licence requirement)',
         T=NV_T, C=NV_C, start=D.date(2022, 8, 31),
         facts='2022-08-31 8-K: licence needed for A100/H100 to China, ~$400M at risk (quantified the same day); no broad licence grant followed (company redesigned products)',
         clears={'quantification clear (same day)': D.date(2022, 8, 31),
                 'no licence clear: assume 12 months': D.date(2023, 8, 31)},
         docs=[D.date(2022, 11, 16), D.date(2023, 2, 22), D.date(2023, 5, 24), D.date(2023, 8, 23)],
         docs_note='NVDA earnings dates (approximate to the day)'),
]

def part1():
    res = []
    for e in EVENTS:
        s = e['start']; H = {'+52w': s + D.timedelta(weeks=52), '+104w': s + D.timedelta(weeks=104)}
        sev = e.get('severe')
        def c2(sched):
            # tranches that fall in the severe window are re-spread monthly from the date filings are current again
            out, k = [], 0
            for d in next_doc(sched, e['docs']):
                if sev and d is not None and sev[0] <= d < sev[1]:
                    d = sev[1] + D.timedelta(days=1 + 28 * k); k += 1
                out.append(d)
            return out
        rows = {'A buy-through': run(e['T'], e['C'], monthly(s + D.timedelta(days=1)), H),
                'C proposed (next document date)': run(e['T'], e['C'], next_doc(monthly(s + D.timedelta(days=1)), e['docs']), H)}
        if sev: rows['C2 proposed + severe-limb full pause'] = run(e['T'], e['C'], c2(monthly(s + D.timedelta(days=1))), H)
        for lab, cd in e['clears'].items():
            rows['B current: ' + lab] = run(e['T'], e['C'], monthly(cd + D.timedelta(days=1)), H)
        res.append(dict(event=e['id'], facts=e['facts'], docs_note=e['docs_note'], start=str(s), results=rows))
    return res

def part2():
    """All NVDA start weeks with a full 104w outcome. Delay structures only."""
    T, C = NV_T, NV_C
    # running ATH drawdown
    ath, dd = 0, []
    for c in C: ath = max(ath, c); dd.append(c / ath - 1)
    out = {k: [] for k in ['A', 'C_q', 'B26', 'B52', 'B78']}
    dd_flag = []
    for i in range(len(T)):
        h = i + 104
        if h >= len(T): break
        def val(buys):
            buys = [b for b in buys if b <= h]
            sh = sum(TR / C[b] for b in buys); inv = TR * len(buys)
            return sh * C[h] + CORE - inv
        A = [i + 4 * k for k in range(N)]
        Cq = [((b - i + 12) // 13) * 13 + i for b in A]           # next quarterly document date (13-week grid)
        out['A'].append(val(A)); out['C_q'].append(val(Cq))
        for p in (26, 52, 78): out[f'B{p}'].append(val([b + p for b in A]))
        dd_flag.append(dd[i] <= -0.30)
    def summ(sel):
        a = [x for x, f in zip(out['A'], sel) if f]
        r = {'n_starts': len(a), 'A_median_value': round(S.median(a))}
        for k in ['C_q', 'B26', 'B52', 'B78']:
            v = [x for x, f in zip(out[k], sel) if f]
            diff = [y - x for x, y in zip(a, v)]
            r[k] = dict(median_value=round(S.median(v)), median_diff_vs_A=round(S.median(diff)),
                        pct_starts_beating_A=round(100 * sum(d > 0 for d in diff) / len(diff), 1),
                        worst_diff=round(min(diff)), best_diff=round(max(diff)))
        return r
    return {'all_starts': summ([True] * len(dd_flag)), 'starts_in_30pct_drawdown': summ(dd_flag),
            'sample': f'NVDA weekly closes {T[0]} to {T[-1]}, outcome measured 104 weeks after the start',
            'note': 'C_q = each tranche waits for the next date on a 13-week grid (a quarterly report); B26/B52/B78 = whole core paused 6/12/18 months'}

if __name__ == '__main__':
    o = {'part1_events': part1(), 'part2_all_history': part2()}
    json.dump(o, open(R / 'core_pause_stress.json', 'w'), indent=1)
    print(json.dumps(o, indent=1))
