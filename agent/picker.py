"""
picker.py
A tiny, dependency-free element picker injected into the page.
- Shows a hover outline.
- On the next click, captures a robust CSS-like selector.
- Returns that selector to Python (Playwright).

We prefer an id when present; otherwise we build a CSS path of tag + nth-of-type.
This is intentionally simple; for hairy DOMs, you can later plug a stronger selector builder.
"""

JS_PICKER = r"""
(() => {
  // prevent duplicate injection
  if (window.__doiPickerActive) return;
  window.__doiPickerActive = true;

  const overlay = document.createElement('div');
  overlay.style.position = 'fixed';
  overlay.style.top = '0';
  overlay.style.left = '0';
  overlay.style.right = '0';
  overlay.style.bottom = '0';
  overlay.style.zIndex = '2147483647';
  overlay.style.pointerEvents = 'none';
  document.body.appendChild(overlay);

  const box = document.createElement('div');
  box.style.position = 'absolute';
  box.style.border = '2px solid #00e';
  box.style.background = 'rgba(0,0,255,0.08)';
  overlay.appendChild(box);

  const label = document.createElement('div');
  label.style.position = 'fixed';
  label.style.right = '10px';
  label.style.bottom = '10px';
  label.style.padding = '6px 10px';
  label.style.background = 'rgba(0,0,0,0.75)';
  label.style.color = '#fff';
  label.style.font = '12px monospace';
  label.style.borderRadius = '6px';
  label.textContent = 'Pick mode: hover & click the DOI input… (Esc to cancel)';
  overlay.appendChild(label);

  function getSelector(el) {
    if (!el) return '';
    if (el.id) return '#' + CSS.escape(el.id);
    // climb up with nth-of-type
    const parts = [];
    let e = el;
    while (e && e.nodeType === 1 && e !== document.body) {
      let part = e.tagName.toLowerCase();
      // narrow by name/type if input
      if (e.tagName.toLowerCase() === 'input') {
        if (e.getAttribute('name')) {
          part += `[name="${CSS.escape(e.getAttribute('name'))}"]`;
        } else if (e.getAttribute('type')) {
          part += `[type="${CSS.escape(e.getAttribute('type'))}"]`;
        }
      }
      // nth-of-type
      let idx = 1, sib = e;
      while ((sib = sib.previousElementSibling) != null) {
        if (sib.tagName === e.tagName) idx++;
      }
      part += `:nth-of-type(${idx})`;
      parts.unshift(part);
      e = e.parentElement;
    }
    return parts.length ? parts.join(' > ') : '';
  }

  function updateBox(el) {
    if (!el) { box.style.display = 'none'; return; }
    const r = el.getBoundingClientRect();
    box.style.display = 'block';
    box.style.left = r.left + 'px';
    box.style.top = r.top + 'px';
    box.style.width = r.width + 'px';
    box.style.height = r.height + 'px';
  }

  function onMove(ev) {
    const el = document.elementFromPoint(ev.clientX, ev.clientY);
    updateBox(el);
  }
  function onClick(ev) {
    ev.preventDefault();
    ev.stopPropagation();
    const el = document.elementFromPoint(ev.clientX, ev.clientY);
    cleanup();
    const sel = getSelector(el);
    window.__doiPickerResolve && window.__doiPickerResolve(sel);
  }
  function onKey(ev) {
    if (ev.key === 'Escape') {
      cleanup();
      window.__doiPickerResolve && window.__doiPickerResolve('');
    }
  }
  function cleanup() {
    window.removeEventListener('mousemove', onMove, true);
    window.removeEventListener('click', onClick, true);
    window.removeEventListener('keydown', onKey, true);
    overlay.remove();
    window.__doiPickerActive = false;
  }

  window.__doiPickerPromise = new Promise(res => { window.__doiPickerResolve = res; });
  window.addEventListener('mousemove', onMove, true);
  window.addEventListener('click', onClick, true);
  window.addEventListener('keydown', onKey, true);

  return window.__doiPickerPromise;
})();
"""
