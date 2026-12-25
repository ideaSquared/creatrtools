// The bar at the top of every page, and the buttons that ask the window for a file.
{
  const bar = document.createElement('nav'); bar.className = 'top'; bar.ariaLabel = 'Tools'
  bar.innerHTML = '<a class="brand" href="/"><img src="/web/mark.svg" alt="">CreatrTools</a>'
  document.currentScript.replaceWith(bar)

  // <button data-pick="video"> gets a "picked" event with one or more files.
  addEventListener('click', async e => {
    const b = e.target.closest?.('[data-pick]'); if (!b) return
    b.disabled = true
    const r = await fetch('/choose', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({kind:b.dataset.pick})}).finally(() => { b.disabled = false })
    const files = r.ok ? await r.json() : []; if (files.length) b.dispatchEvent(new CustomEvent('picked', {detail:files, bubbles:true}))
  })
}
