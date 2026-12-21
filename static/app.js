const $ = selector => document.querySelector(selector)
const input = $('textarea')
const send = $('#send')
let controller

function add(parent, tag, text) {
  const node = document.createElement(tag)
  node.textContent = text
  parent.append(node)
  return node
}

async function init() {
  const health = await (await fetch('/health')).json()
  $('#health').textContent = health.ready ? `在线 · ${health.model}` : '模型未配置'
  $('#health').classList.toggle('ready', health.ready)
  const docs = await (await fetch('/corpus')).json()
  for (const title of new Set(docs.map(d => d.title))) {
    const button = add($('nav'), 'button', title)
    const icon = document.createElement('img')
    icon.src = '/static/file-text.svg'
    icon.alt = ''
    button.prepend(icon)
    button.onclick = () => {
      $('dialog h2').textContent = title
      $('dialog div').replaceChildren()
      for (const doc of docs.filter(d => d.title === title)) add($('dialog div'), 'p', doc.text)
      $('dialog').showModal()
    }
  }
}

function show(event) {
  switch (event.type) {
    case 'plan':
      $('#steps').textContent = event.sub_questions.join(' → ')
      break
    case 'hop':
      $('#state').textContent = `正在检索第 ${event.hop} 轮`
      add($('#steps'), 'div', `第 ${event.hop} 轮 · ${event.query} · 新增 ${event.added} 段`)
      break
    case 'sources':
      $('#state').textContent = '正在整理答案'
      event.sources.forEach((source, i) => {
        const details = add($('#sources'), 'details', '')
        add(details, 'summary', `[${i+1}] ${source.title} · 第 ${source.hop} 轮`)
        add(details, 'p', source.text)
      })
      break
    case 'delta':
      $('#state').textContent = '回答'
      $('#answer').textContent += event.text
      break
    case 'trace':
      $('#stats').textContent = `${event.hops} 轮 · ${event.ms} ms · ${event.tokens} tokens · 估算 ¥${event.cost} · ${event.run_id}`
      break
    case 'error':
      $('#state').textContent = event.message
      break
  }
}

$('form').onsubmit = async e => {
  e.preventDefault()
  if (controller) return controller.abort()
  if (!input.value.trim()) return
  controller = new AbortController()
  $('#examples').hidden = true
  $('article').hidden = false
  for (const id of ['#answer','#steps','#stats','#sources']) $(id).replaceChildren()
  $('#state').textContent = '正在查询'
  send.title = $('#send img').alt = '停止查询'
  $('#send img').src = '/static/square.svg'
  input.readOnly = true
  document.querySelectorAll('input').forEach(el => el.disabled = true)
  try {
    const response = await fetch('/research', {
      method:'POST', signal:controller.signal, headers:{'Content-Type':'application/json'},
      body:JSON.stringify({question:input.value, mode:$('input:checked').value})
    })
    if (!response.ok) throw new Error((await response.json()).detail)
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
    let buffer = ''
    while (true) {
      const {value, done} = await reader.read()
      if (done) throw new Error('连接已中断')
      buffer += value
      const frames = buffer.split('\n\n')
      buffer = frames.pop()
      for (const frame of frames) {
        const event = JSON.parse(frame.slice(6))
        if (event.type === 'done') return
        show(event)
      }
    }
  } catch (error) {
    $('#state').textContent = controller.signal.aborted ? '已停止' : error.message
  } finally {
    controller = null
    input.readOnly = false
    document.querySelectorAll('input').forEach(el => el.disabled = false)
    send.title = $('#send img').alt = '提交问题'
    $('#send img').src = '/static/arrow-up.svg'
  }
}

for (const button of document.querySelectorAll('#examples button')) {
  button.onclick = () => {
    input.value = button.textContent
    $('form').requestSubmit()
  }
}
$('dialog button').onclick = () => $('dialog').close()
init().catch(() => $('#health').textContent = '连接异常')
