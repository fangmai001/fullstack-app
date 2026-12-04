import { h } from '../dom.js'

const ERRORS = {
  oauth: 'Google 登入失敗，請再試一次。',
  unverified: '此 Google 帳號的 Email 尚未驗證。',
  forbidden: '此帳號沒有使用權限，請聯絡管理員。',
}

export function loginView(root) {
  const error = ERRORS[new URLSearchParams(location.search).get('error')]
  root.append(
    h('main', { class: 'login' },
      h('h1', {}, 'fullstack-app'),
      error && h('p', { class: 'error' }, error),
      // 一般連結（非 SPA 導覽）：整頁跳到後端，再轉到 Google
      h('a', { class: 'btn primary', href: '/api/auth/login' }, '使用 Google 登入'),
    ),
  )
}
