// The bar at the top of every page, and the buttons that ask the window for a file.
{
  const bar = document.createElement('nav'); bar.className = 'top'; bar.ariaLabel = 'Tools'
  bar.innerHTML = '<a class="brand" href="/"><img src="/web/mark.svg" alt="">CreatrTools</a><a href="/shorts">Videos</a><a href="/thumbnails">Thumbnails</a>'
  for (const a of bar.querySelectorAll('a')) if (a.pathname === location.pathname) a.setAttribute('aria-current', 'page')
  document.currentScript.replaceWith(bar)

  // <button data-pick="video" data-into="path"> fills in the box called path. Without data-into, the button gets a "picked" event with one or more files.
  addEventListener('click', async e => {
    const b = e.target.closest?.('[data-pick]'); if (!b) return
    const box = document.getElementById(b.dataset.into); b.disabled = true
    const r = await fetch('/choose', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({kind:b.dataset.pick, several:!box})}).finally(() => { b.disabled = false })
    const files = r.ok ? await r.json() : []; if (!files.length) return
    if (box) { box.value = files[0]; box.dispatchEvent(new Event('change')) } else b.dispatchEvent(new CustomEvent('picked', {detail:files, bubbles:true}))
  })
}
