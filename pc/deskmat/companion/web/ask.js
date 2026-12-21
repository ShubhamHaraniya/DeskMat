// "Ask DeskMat": type what the PC should do. Built-in commands run at once; the rest goes to the AI on this PC.
import { api, h } from './ui.js';

let state = { text: '', busy: false, reply: null, ai: null };
let box = null;

function draw() {
  const r = state.reply;
  const input = h('input.ask-in', {
    type: 'text', placeholder: 'Ask DeskMat…', value: state.text, maxLength: 500, 'aria-label': 'Ask DeskMat',
    oninput: (e) => { state.text = e.target.value; },
    onkeydown: (e) => { if (e.key === 'Enter' && state.text.trim()) send({ text: state.text.trim() }); },
  });
  const answer = state.busy ? h('div.ask-out', {}, 'Working on it…')
    : r && h('div.ask-out', {}, h('p', {}, r.say || (r.ok ? 'Done.' : 'That didn’t work.')),
      r.confirm && h('div.ask-btns', {},
        h('button.btn', { type: 'button', onclick: () => send({ confirm: r.confirm.token, yes: false }) }, 'Cancel'),
        h('button.btn.danger', { type: 'button', onclick: () => send({ confirm: r.confirm.token, yes: true }) }, 'Confirm')),
      !r.confirm && r.by === 'ai' && h('small', {}, 'Answered by the AI on this PC'));
  const ai = state.ai && !r && !state.busy && h('small.ask-ai', { title: state.ai.ok ? '' : state.ai.error },
    state.ai.ok ? `AI ready (${state.ai.model})` : 'Built-in commands only. Install Ollama for the AI.');
  box.replaceChildren(input, answer || ai || '');
  return input;
}

async function send(body) {
  state.busy = true;
  draw();
  try {
    state.reply = await api('POST', '/api/ask', body);
  } catch (e) {
    state.reply = { ok: false, say: e.message };
  }
  state.busy = false;
  if (body.text) state.text = '';
  draw().focus();
}

// The sidebar is redrawn now and then; the same box is reused so typing isn't lost.
export function askBox() {
  if (!box) {
    box = h('div.ask');
    draw();
    api('GET', '/api/ai').then((ai) => { state.ai = ai; draw(); }).catch(() => {});
  }
  return box;
}
