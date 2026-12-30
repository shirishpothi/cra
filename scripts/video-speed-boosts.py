"""Adapt the locally installed Safari Video Speed Controller for Cra. Pass extra hostnames as arguments."""
import json
from pathlib import Path
import re
import sys
import uuid

resources = next(Path('/Applications/Video Speed Controller.app/Contents/PlugIns').glob('*.appex/Contents/Resources'))
if json.loads((resources / 'manifest.json').read_text())['version'] != '0.7.3':
    raise SystemExit('Review the adapter against the installed extension version first.')
css = (resources / 'inject.css').read_text()
source = (resources / 'inject.js').read_text()


def replace(start, end, replacement):
    global source
    i = source.index(start)
    j = source.index(end, i)
    source = source[:i] + replacement + source[j:]


replace('  window.onload =', '  log("End initializeWhenReady', '''
  if (!document) return;
  if (document.body) initializeNow(document);
  else document.addEventListener("DOMContentLoaded", () => initializeNow(document), {once:true});
''')
replace('  blacklisted = false;', '  tc.settings.blacklist.split', '  let blacklisted = false;\n')
# Construct controls without an HTML sink on sites enforcing Trusted Types.
replace('    var shadowTemplate', '    shadow.querySelector(".draggable")', '''
    const add = (parent, tag, action="", label="", cls="") => {
      const el = document.createElement(tag);
      if (action) el.dataset.action = action;
      el.textContent = label;
      el.className = cls;
      parent.appendChild(el);
      return el;
    };
    add(shadow, "style", "", %s);
    const panel = add(shadow, "div");
    panel.id = "controller";
    Object.assign(panel.style, {top, left, opacity: tc.settings.controllerOpacity});
    add(panel, "span", "drag", speed, "draggable");
    const buttons = add(panel, "span");
    buttons.id = "controls";
    for (const args of [["rewind","«","rw"],["slower","−"],["faster","+"],
                        ["advance","»","rw"],["display","×","hideButton"],
                        ["fast",getKeyBindings("fast"),"toggle"]]) add(buttons,"button",...args);
''' % json.dumps((resources / 'shadow.css').read_text()))

replace('    var link = document.createElement("link")', '  }\n  var docs', '''
    const style = document.createElement("style");
    style.textContent = %s;
    document.head.appendChild(style);
''' % json.dumps(css))
replace('        var item = tc.settings.keyBindings', '        if (item)', '''
        if (event.isComposing || event.composedPath().some(el =>
            el.isContentEditable || el.matches?.('input,textarea,select,[role="textbox"]'))) return;
        const key = event.key.toLowerCase();
        const preset = !event.shiftKey && (key === "s" ? 1.5 : key === "d" ? 2.25 : 0);
        const step = event.shiftKey && (key === "+" || event.code === "Equal" || event.code === "NumpadAdd" ? 1 :
          key === "_" || key === "-" || event.code === "Minus" || event.code === "NumpadSubtract" ? -1 : 0);
        if (preset || step) {
          const videos = tc.mediaElements.filter(v => v.isConnected && v.vsc && !v.ended);
          const v = videos.sort((a,b) => Number(a.paused)-Number(b.paused) ||
            b.clientWidth*b.clientHeight-a.clientWidth*a.clientHeight)[0];
          if (!v) return;
          const rate = preset || Math.max(0.1, Math.min(16, v.playbackRate + step * 0.1));
          try { setSpeed(v, rate); } catch { return; }
          showController(v.vsc.div);
          event.preventDefault();
          event.stopImmediatePropagation();
          return;
        }
        if (event.shiftKey || keyCode === 83 || keyCode === 68) return;
        var item = tc.settings.keyBindings.find((item) => item.key === keyCode);
''')
js = ''';(() => {
if (window.__craSpeedController) return;
window.__craSpeedController = true;
let storedSpeed, verbosity, matchOperatorsRe;
const chrome = {storage:{sync:{get:(defaults,cb)=>queueMicrotask(()=>cb(defaults)),set:(_,cb)=>cb?.()}}};
''' + source + '\n})();'
media = Path('Packages/CraCore/Sources/CraCore/ProtectedMedia.swift').read_text()
hosts = set(re.findall(r'"([a-z.]+)"', media.split('let defaultHosts:')[1].split('] + amazonStores')[0]))
hosts -= {'open.spotify.com', 'music.apple.com', 'listen.tidal.com', 'www.deezer.com'}
hosts.update(re.findall(r'"(amazon\.[a-z.]+)"', media.split('let amazonStores = [')[1].split(']')[0]))
hosts.update(['youtube.com', 'youtu.be', 'vimeo.com', *sys.argv[1:]])
path = Path.home() / 'Library/Application Support/Cra/boosts.json'
original = path.read_bytes()
boosts = json.loads(original)
for host in sorted(hosts):
    ident = str(uuid.uuid5(uuid.NAMESPACE_URL, 'cra-speed://' + host)).upper()
    script = js
    if host.startswith('amazon.'):
        script = 'if (/^\\/(gp\\/video|video|Prime-Video|dp)\\//i.test(location.pathname)) {\n' + js + '\n}'
    entry = dict(id=ident, host=host, name='Video Speed Controller', enabled=True, hue=0,
                 strength=0, invert=False, contrast=50, brightness=50, saturation=50,
                 textScale=1, textCase='none', zapped=[], css=css, js=script)
    existing = next((b for b in boosts if b['id'] == ident), None)
    if existing:
        existing.update(js=script, css=css)
    else:
        boosts.append(entry)
if path.read_bytes() != original:
    raise SystemExit('Boosts changed during generation')
temp = path.with_suffix('.speed.tmp')
temp.write_text(json.dumps(boosts, ensure_ascii=False))
temp.replace(path)
print(len(hosts), 'sites')
