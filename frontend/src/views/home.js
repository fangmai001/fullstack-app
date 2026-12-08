import { api, uploadToStorage } from '../api.js'
import { formatSize, formatTime, h } from '../dom.js'
import { navigate } from '../router.js'
import { topbar } from './layout.js'

export async function homeView(root, { user }) {
  const status = h('p', { class: 'status' })
  const list = h('ul', { class: 'files' })
  const fileInput = h('input', { type: 'file', id: 'file' })
  const progress = h('progress', { max: 1, value: 0, hidden: true })
  const uploadBtn = h('button', { class: 'btn primary', type: 'submit' }, '上傳')

  const setStatus = (msg, isError = false) => {
    status.textContent = msg
    status.classList.toggle('error', isError)
  }

  let limits = { max_bytes: Infinity, allowed_types: [] }

  async function refresh() {
    const files = await api('/files')
    list.replaceChildren(
      ...(files.length
        ? files.map(fileItem)
        : [h('li', { class: 'empty' }, '還沒有檔案')]),
    )
  }

  function fileItem(f) {
    return h('li', {},
      h('span', { class: 'name', title: f.filename }, f.filename),
      h('span', { class: 'meta' }, formatSize(f.size)),
      h('button', { class: 'btn', onclick: () => download(f) }, '下載'),
      h('button', { class: 'btn danger', onclick: () => remove(f) }, '刪除'),
    )
  }

  async function download(f) {
    try {
      const { url } = await api(`/files/${f.id}`)
      window.location.href = url // 回應帶 Content-Disposition: attachment，不會離開頁面
    } catch (e) {
      setStatus(e.message, true)
    }
  }

  async function remove(f) {
    if (!confirm(`確定刪除「${f.filename}」？`)) return
    try {
      await api(`/files/${f.id}`, { method: 'DELETE' })
      await refresh()
    } catch (e) {
      setStatus(e.message, true)
    }
  }

  async function upload(e) {
    e.preventDefault()
    const file = fileInput.files[0]
    if (!file) return setStatus('請先選擇檔案', true)
    if (!limits.allowed_types.includes(file.type)) return setStatus('不支援的檔案類型', true)
    if (file.size > limits.max_bytes) return setStatus(`檔案超過 ${formatSize(limits.max_bytes)} 上限`, true)

    uploadBtn.disabled = true
    progress.hidden = false
    progress.value = 0
    try {
      setStatus('準備上傳…')
      const meta = await api('/files', {
        method: 'POST',
        body: { filename: file.name, content_type: file.type, size: file.size },
      })
      setStatus('上傳中…')
      await uploadToStorage(meta.upload_url, file, meta.headers, (p) => (progress.value = p))
      setStatus('驗證中…')
      await api(`/files/${meta.id}/complete`, { method: 'POST' })
      setStatus(`已上傳「${file.name}」`)
      fileInput.value = ''
      await refresh()
    } catch (err) {
      setStatus(err.message, true)
    } finally {
      uploadBtn.disabled = false
      progress.hidden = true
    }
  }

  // ── 筆記 ──
  const notesList = h('ul', { class: 'files notes' })
  const newNoteBtn = h('button', { class: 'btn primary', onclick: createNote }, '新增筆記')

  async function refreshNotes() {
    const notes = await api('/notes')
    notesList.replaceChildren(
      ...(notes.length
        ? notes.map((n) =>
            h('li', {},
              h('a', { class: 'name', href: `/notes/${n.id}`, 'data-link': true }, noteTitle(n)),
              h('span', { class: 'meta' }, formatTime(n.updated_at)),
            ))
        : [h('li', { class: 'empty' }, '還沒有筆記')]),
    )
  }

  async function createNote() {
    newNoteBtn.disabled = true
    try {
      const n = await api('/notes', { method: 'POST', body: {} })
      navigate(`/notes/${n.id}`)
    } catch (e) {
      newNoteBtn.disabled = false
      setStatus(e.message, true)
    }
  }

  root.append(
    topbar(user),
    h('main', { class: 'container' },
      h('section', { class: 'card' },
        h('h2', {}, '上傳檔案'),
        h('form', { class: 'upload', onsubmit: upload }, fileInput, uploadBtn),
        progress,
        status,
      ),
      h('section', { class: 'card' }, h('h2', {}, '我的檔案'), list),
      h('section', { class: 'card' },
        h('div', { class: 'card-head' }, h('h2', {}, '我的筆記'), newNoteBtn),
        notesList,
      ),
    ),
  )

  try {
    limits = await api('/files/limits')
    fileInput.setAttribute('accept', limits.allowed_types.join(','))
    await Promise.all([refresh(), refreshNotes()])
  } catch (e) {
    setStatus(e.message, true)
  }
}

/** 列表顯示用標題：有標題用標題，否則用內文第一行。 */
function noteTitle(n) {
  return n.title || n.preview.split('\n').find((l) => l.trim())?.trim() || '未命名筆記'
}
