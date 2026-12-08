import { logout } from '../api.js'
import { h } from '../dom.js'
import { navigate, setUser } from '../router.js'

export function topbar(user) {
  async function onLogout() {
    try {
      await logout()
    } finally {
      setUser(null)
      navigate('/login', { replace: true })
    }
  }

  return h('header', { class: 'topbar' },
    h('a', { class: 'brand', href: '/', 'data-link': true }, 'fullstack-app'),
    h('div', { class: 'user' },
      user.picture && h('img', { src: user.picture, alt: '', referrerpolicy: 'no-referrer' }),
      h('span', {}, user.name || user.email),
      h('button', { class: 'btn', onclick: onLogout }, '登出'),
    ),
  )
}
