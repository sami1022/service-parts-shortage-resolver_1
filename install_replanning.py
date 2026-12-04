from pathlib import Path
p=Path(__file__).resolve().parent/'frontend'/'agent_workspace.py'
s=p.read_text(encoding='utf-8')
line='        render_replanning_demo(client, order, execution)'
if line not in s:
    anchor='    with tab_sim:\n'
    if s.count(anchor)!=1: raise SystemExit('Simulation tab not found; no changes made.')
    updated=s.replace(anchor,anchor+'        from frontend.replanning_demo import render_replanning_demo\n'+line+'\n',1)
    compile(updated,str(p),'exec')
    p.with_suffix('.py.bak').write_text(s,encoding='utf-8')
    p.write_text(updated,encoding='utf-8')
print('Replanning demo installed.')
