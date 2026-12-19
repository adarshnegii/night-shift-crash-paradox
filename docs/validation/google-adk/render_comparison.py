#!/usr/bin/env python3
"""Render a portable chart from the verified measurement matrix."""
from pathlib import Path
from html import escape
import argparse
import json
import verify
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('records',type=Path);p.add_argument('destination',type=Path)
    a=p.parse_args(); panels=[]
    verify.main(a.records)
    for v, label in zip(verify.RELEASES,('Affected release','Upstream corrected release')):
        d=json.loads((a.records/f'adk-{v}.json').read_text())
        items=[]
        for mode, name in (('append','Append-only sink'),('guarded','Crash Paradox worker')):
            rows=[x for x in d['trials'] if x['retry'] and x['sink']==mode]
            calls=sum(r['sink_calls'] for r in rows); receipts=sum(r['persisted_receipts'] for r in rows)
            dots=lambda filled: ''.join('<i class="filled"></i>' if j<filled else '<i></i>' for j in range(10))
            items.append(f'<section class="{mode}"><h3>{name}</h3><div class="pair"><b>{calls}</b><span>calls</span><b>{receipts}</b><span>receipts</span></div><span aria-hidden="true" class="dots">{dots(receipts)}</span><small>{len(rows)} synthetic jobs</small></section>')
        panels.append(f'<article><p class="tag">{label}</p><h2>Google ADK {escape(v)}</h2><div class="sinks">{"".join(items)}</div></article>')
    out='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Crash Paradox · Google ADK crossover</title>
<style>
:root{color-scheme:dark;--paper:#111d23;--border:#314851;--accent:#aef4ce;--text:#f3f8f9;--muted:#b6cbd1}*{box-sizing:border-box}body{background:#0a1418;color:var(--text);font:16px/1.53 system-ui,sans-serif;margin:0}main{max-width:1080px;margin:auto;padding:clamp(1.2rem,5vw,4rem)}h1{font-size:clamp(2.3rem,6vw,4.8rem);line-height:1.02;letter-spacing:-.06em;margin:.5rem 0 .8rem}h2{font-size:1.35rem}h3{font-size:1rem}.tag{color:var(--accent);font:700 .78rem/1.2 ui-monospace,monospace;letter-spacing:.12em;text-transform:uppercase}.layout,.sinks{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.9rem}.layout{margin-top:2rem}article{border:1px solid var(--border);background:var(--paper);border-radius:1rem;padding:1.1rem}section{min-width:0;padding:.7rem;border:1px solid var(--border);border-radius:.7rem}.pair{display:grid;grid-template-columns:1fr 1fr;align-items:baseline;row-gap:.32rem}.pair b{font-size:1.48rem}.pair span,small,footer{color:var(--muted)}.dots{display:grid;grid-template-columns:repeat(5,1fr);gap:3px;margin:.6rem 0}.dots i{height:.65rem;border:1px solid var(--border);border-radius:3px}.filled{background:#ffbd86}.guarded .filled{background:var(--accent)}a{color:var(--accent)}a:focus-visible,summary:focus-visible{outline:2px solid #fff;outline-offset:3px}footer{margin-top:1.6rem}details{margin-top:.8rem}summary{cursor:pointer}@media(max-width:710px){.layout{grid-template-columns:1fr}}@media(max-width:340px){.sinks{grid-template-columns:1fr}}
</style><main><div class="tag">Crash Paradox · External validation</div><h1>Same retry.<br>Half the receipts.</h1>
<p>On the affected ADK release, five jobs reached both sinks ten times. Crash Paradox did not stop the duplicate calls. It stopped them from committing duplicate receipts.</p><div class="layout">BODY</div>
<footer><p><strong>Google fixed the retry behavior. Crash Paradox protected the SQLite effect.</strong> <a href="https://github.com/google/adk-python/issues/7524">Upstream issue #7524</a> · <a href="https://github.com/google/adk-python/releases/tag/v2.14.0">Google ADK 2.14.0 release</a></p>
<details><summary>How this was verified</summary><p>Five retry trials per release per sink, one no-fault control per release per sink, 24 observations total. Frozen worker d4d2b6c; no live AI calls needed. With the supplied reproduction kit use <code>python3.12 run_pair.py fresh-results</code>. This local historical comparison is separate from the six-hour execution; it is not a patch to Google ADK.</p></details></footer></main></html>'''.replace('BODY',''.join(panels))
    with a.destination.open('x',encoding='utf-8') as f:f.write(out)
if __name__=='__main__':main()
