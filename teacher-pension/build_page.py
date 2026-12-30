"""Builds index.html from states.py (one entry per state). Run: python3 teacher-pension/build_page.py"""
import html,os,re,sys
D=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,D)
from states import S
GUIDE="https://www.pretirement.jobs/blog/encore-careers/jobs-for-retired-teachers"
slug=lambda n:n.lower().replace(' ','-')
def rich(t,u):
    t=html.escape(t,quote=False)
    return re.sub(r'\[([^\]]+)\](?:\(([^)]+)\))?',lambda m:f'<a href="{html.escape(m[2] or u)}">{m[1]}</a>',t)
secs='\n'.join(f'<section id="s-{slug(n)}"><h2 tabindex="-1">{n}</h2><h3>How long you wait</h3><p>{rich(w,u)}</p><h3>What else to know</h3>'+''.join(f'<p>{rich(f,u)}</p>' for f in fs)+'</section>' for n,w,fs,u in S)
opts=''.join(f'<option value="{slug(n)}">{n}</option>' for n,*_ in S)
page=f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Teacher pension rules by state</title>
<meta name="description" content="Pick your state to see how going back to work can affect a teacher's pension.">
<meta name="robots" content="noindex">
<link rel="icon" href="../quiz/img/logo.png">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Bebas+Neue&family=Inter:wght@400;600&display=swap">
<style>
:root{{color-scheme:light;--navy:#0d3269;--ink:#1f2933;--soft:#52606d;--line:#b8c4cf;--pale:#e9eff6}}
*{{box-sizing:border-box}}html{{-webkit-text-size-adjust:100%}}
body{{margin:0;background:#fff;color:var(--ink);font:18px/1.55 Inter,system-ui,sans-serif}}
header{{padding:10px max(4vw,16px)}}header img{{height:60px;display:block}}
main,footer{{max-width:760px;margin:0 auto;padding:20px 16px}}
h1,h2{{font-family:"Bebas Neue",Impact,sans-serif;font-weight:400;line-height:1.05;margin:0;text-wrap:balance}}
h1{{font-size:clamp(36px,6vw,54px)}}h2{{font-size:clamp(32px,5vw,44px);color:var(--navy)}}h2:focus{{outline:0}}
h3{{font-size:18px;margin:20px 0 4px}}p{{margin:0 0 12px}}h1+p{{margin-top:12px}}
a{{color:var(--navy)}}:focus-visible{{outline:3px solid #d97706;outline-offset:3px}}
label{{display:block;font-weight:600;margin:24px 0 8px}}
select{{width:100%;min-height:56px;padding:10px 14px;font:inherit;color:inherit;background:#fff;border:2px solid var(--navy);border-radius:6px}}
section{{background:var(--pale);padding:clamp(20px,4vw,32px);margin-top:24px;border-radius:6px}}section p:last-child{{margin:0}}
.note{{margin-top:24px}}footer{{color:var(--soft);font-size:16px}}
[hidden]{{display:none!important}}
.embed header,.embed footer,.embed h1,.embed h1+p,.embed .note,.embed .back{{display:none}}.embed main{{max-width:none;padding:4px;min-height:100vh;display:flex;flex-direction:column}}.embed #states{{flex:1;display:flex}}.embed section{{flex:1}}#hint{{display:none}}.embed #hint{{display:block}}.embed label{{margin-top:4px}}.embed section{{margin-top:12px;padding:18px}}
@media(max-width:480px){{.embed body{{font-size:16px;line-height:1.45}}.embed section{{padding:14px}}.embed h2{{font-size:28px}}.embed h3{{font-size:16px;margin:12px 0 2px}}.embed p{{margin-bottom:8px}}}}
@media(max-width:760px){{header img{{height:48px}}}}
</style><script>if(new URLSearchParams(location.search).has("embed")){{document.documentElement.className="embed";document.write('<base target="_blank">')}}</script></head><body>
<header><a href="https://www.pretirement.jobs/"><img src="../quiz/img/logo.png" alt="Pretirement.jobs home" width="72" height="60"></a></header>
<main><h1>Going back to work with a teacher's pension</h1>
<p>Every state has its own rules on going back to a school or other public job. Pick the state that pays your pension.</p>
<div id="pick" hidden><label for="state">Which state pays your pension?</label>
<select id="state"><option value="">Choose a state</option>{opts}</select></div>
<div id="states">
<section id="hint"><p>Pick your state and its rules will show here.</p></section>
{secs}
</div>
<p class="note">These are the main points, not the whole of the rules, and we read them in December 2026. The date you retired and the plan you're in can change the answer. Some big cities run their own systems. Call your retirement system before you accept anything, and ask for the answer in writing.</p>
<p class="back"><a href="{GUIDE}">Back to jobs for retired teachers</a></p></main>
<footer>Pretirement.jobs doesn't save the state you pick.</footer>
<script>
const sel=document.getElementById("state"),all=[...document.querySelectorAll("#states section:not(#hint)")],hint=document.getElementById("hint");
document.getElementById("pick").hidden=false;
const show=(id,focus)=>{{const hit=all.find(s=>s.id==="s-"+id);all.forEach(s=>s.hidden=s!==hit);sel.value=hit?id:"";hint.hidden=!!hit;if(hit&&focus)hit.querySelector("h2").focus({{preventScroll:true}})}};
sel.addEventListener("change",()=>{{history.replaceState(null,"",sel.value?"#"+sel.value:location.pathname+location.search);show(sel.value,true)}});
addEventListener("hashchange",()=>{{show(location.hash.slice(1));scrollTo(0,0)}});
show(location.hash.slice(1));
</script></body></html>'''
open(os.path.join(D,'index.html'),'w').write(page)
