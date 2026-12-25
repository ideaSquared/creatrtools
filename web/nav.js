// The bar at the top of every page, and the buttons that ask the window for a file.
{
  const bar = document.createElement('nav'); bar.className = 'top'; bar.ariaLabel = 'Tools'
  bar.innerHTML = '<a class="brand" href="/"><img src="/web/mark.svg" alt="">CreatrTools</a><a href="/shorts">Shorts</a><a href="/thumbnails">Thumbnails</a>'
  for (const a of bar.querySelectorAll('a')) if (a.pathname === location.pathname) a.setAttribute('aria-current', 'page')
  document.currentScript.replaceWith(bar)

  // <button data-pick="video" data-into="path"> fills in the box called path. In a browser there is no window to ask, so it is hidden.
  const ready = () => document.body.classList.add('windowed')
  document.head.insertAdjacentHTML('beforeend', '<style>body:not(.windowed) [data-pick] { display:none }</style>')
  if (window.pywebview?.api) ready(); else addEventListener('pywebviewready', ready)
  addEventListener('click', async e => {
    const b = e.target.closest?.('[data-pick]'); if (!b) return
    const file = await pywebview.api.pick(b.dataset.pick), box = document.getElementById(b.dataset.into)
    if (file) { box.value = file; box.dispatchEvent(new Event('change')) }
  })
}
