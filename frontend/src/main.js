import './style.css'
import { h } from './dom.js'
import { route, start } from './router.js'
import { homeView } from './views/home.js'
import { loginView } from './views/login.js'

route('/', homeView)
route('/login', loginView, { auth: false })
route('*', (root) =>
  root.append(
    h('main', { class: 'login' },
      h('h1', {}, '找不到頁面'),
      h('a', { class: 'btn', href: '/', 'data-link': true }, '回首頁'),
    ),
  ),
{ auth: false })

start(document.getElementById('app'))
