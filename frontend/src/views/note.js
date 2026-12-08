import { api, ApiError } from '../api.js'
import { formatTime, h } from '../dom.js'
import { navigate } from '../router.js'
import { topbar } from './layout.js'

const AUTOSAVE_DELAY = 1000 // 停止輸入多久後自動保存（ms）
const MAX_CONTENT = 100_000

export async function noteView(root, { user, params }) {
  const status = h('p', { class: 'status' })
  const title = h('input', { class: 'note-title', type: 'text', maxlength: 200, placeholder: '標題（可留空）', disabled: true })
  const content = h('textarea', { class: 'note-content', maxlength: MAX_CONTENT, placeholder: '開始輸入…', disabled: true })
  const deleteBtn = h('button', { class: 'btn danger', onclick: remove }, '刪除')

  root.append(
    topbar(user),
    h('main', { class: 'container' },
      h('a', { href: '/', 'data-link': true }, '← 返回'),
      h('section', { class: 'card note' },
        title,
        content,
        h('div', { class: 'note-foot' }, status, deleteBtn),
      ),
    ),
  )

  const setStatus = (msg, isError = false) => {
    status.textContent = msg
    status.classList.toggle('error', isError)
  }

  // 載入完成前先鎖住輸入框，避免輸入的內容被載入結果覆蓋
  setStatus('載入中…')
  let note
  try {
    note = await api(`/notes/${params.id}`)
  } catch (e) {
    deleteBtn.disabled = true
    setStatus(e.message, true)
    return
  }
  title.value = note.title
  content.value = note.content
  title.disabled = content.disabled = false
  setStatus(`已保存 ${formatTime(note.updated_at)}`)

  let dirty = false // 有尚未保存的修改
  let saving = null // 進行中的保存（Promise）
  let locked = false // 發生衝突後停止保存，避免覆蓋別處的修改
  let timer

  async function save() {
    clearTimeout(timer)
    if (saving) return saving.then(() => dirty && save())
    if (!dirty || locked) return
    dirty = false
    setStatus('保存中…')
    saving = api(`/notes/${note.id}`, {
      method: 'PUT',
      body: { title: title.value, content: content.value, updated_at: note.updated_at },
    })
      .then((n) => {
        note = n
        if (!dirty) setStatus(`已保存 ${formatTime(n.updated_at)}`)
      })
      .catch((e) => {
        if (e instanceof ApiError && e.status === 409) {
          locked = true
          title.disabled = content.disabled = true
        } else {
          dirty = true // 下次再試
        }
        setStatus(e.message, true)
      })
      .finally(() => (saving = null))
    return saving
  }

  function onInput() {
    if (locked) return
    dirty = true
    setStatus('未保存')
    clearTimeout(timer)
    timer = setTimeout(save, AUTOSAVE_DELAY)
  }

  async function remove() {
    if (!confirm('確定刪除這則筆記？')) return
    locked = true
    clearTimeout(timer)
    try {
      await saving
      await api(`/notes/${note.id}`, { method: 'DELETE' })
      navigate('/', { replace: true })
    } catch (e) {
      locked = false
      setStatus(e.message, true)
    }
  }

  function onKeydown(e) {
    if ((e.ctrlKey || e.metaKey) && e.key === 's') {
      e.preventDefault()
      save()
    }
  }

  function onBeforeUnload(e) {
    if (dirty || saving) e.preventDefault()
  }

  title.addEventListener('input', onInput)
  content.addEventListener('input', onInput)
  document.addEventListener('keydown', onKeydown)
  window.addEventListener('beforeunload', onBeforeUnload)
  content.focus()

  // 站內換頁時：移除監聽，並把尚未保存的內容送出
  return () => {
    document.removeEventListener('keydown', onKeydown)
    window.removeEventListener('beforeunload', onBeforeUnload)
    save()
  }
}
