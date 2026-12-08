import { fetchMe } from './api.js'

const routes = []
let fallback
let root
let cleanup // 目前頁面回傳的清理函式，換頁前呼叫
let currentUser // undefined = 尚未查詢；null = 未登入

/** 註冊路由。路徑可含參數，如 '/notes/:id'；'*' 為找不到頁面。 */
export function route(path, view, { auth = true } = {}) {
  if (path === '*') fallback = { view, auth, params: {} }
  else routes.push({ parts: path.split('/'), view, auth })
}

function match(path) {
  const parts = path.split('/')
  for (const r of routes) {
    if (r.parts.length !== parts.length) continue
    const params = {}
    const ok = r.parts.every((p, i) => {
      if (p.startsWith(':')) {
        params[p.slice(1)] = decodeURIComponent(parts[i])
        return parts[i] !== ''
      }
      return p === parts[i]
    })
    if (ok) return { ...r, params }
  }
  return fallback
}

export function navigate(path, { replace = false } = {}) {
  if (replace) history.replaceState(null, '', path)
  else history.pushState(null, '', path)
  return render()
}

export function setUser(user) {
  currentUser = user
}

async function render() {
  const path = location.pathname
  const r = match(path)

  if (currentUser === undefined) {
    try {
      currentUser = await fetchMe()
    } catch {
      currentUser = null
    }
  }

  // 路由守衛：沒登入導向登入頁；已登入就不停留在登入頁
  if (r.auth && !currentUser) return navigate('/login', { replace: true })
  if (path === '/login' && currentUser) return navigate('/', { replace: true })

  cleanup?.()
  cleanup = null
  root.replaceChildren()
  const ret = await r.view(root, { user: currentUser, params: r.params })
  if (typeof ret === 'function') cleanup = ret
}

export function start(el) {
  root = el
  window.addEventListener('popstate', render)
  // 攔截站內連結
  document.addEventListener('click', (e) => {
    const a = e.target.closest('a[data-link]')
    if (!a || e.metaKey || e.ctrlKey || e.shiftKey) return
    e.preventDefault()
    navigate(a.getAttribute('href'))
  })
  return render()
}
