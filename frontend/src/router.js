import { fetchMe } from './api.js'

const routes = new Map()
let root
let currentUser // undefined = 尚未查詢；null = 未登入

export function route(path, view, { auth = true } = {}) {
  routes.set(path, { view, auth })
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
  const r = routes.get(path) ?? routes.get('*')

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

  root.replaceChildren()
  await r.view(root, { user: currentUser })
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
