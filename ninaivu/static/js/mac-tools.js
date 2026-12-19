/**
 * The console's Mac-only tools on the Library page: bring in Apple Photos,
 * and make the Siri Shortcuts with a QR code for the phone.
 */
import { consoleJson as json } from './http.js';
import { consoleToast as toast } from './ui.js';
import * as i18n from './i18n.js';

function q(selector) { return document.querySelector(selector); }

async function showPhotos() {
  const note = q('#apple-photos-note');
  const button = q('#apple-photos-btn');
  if (!note || !button) return null;
  try {
    const state = await json('/api/admin/apple-photos');
    button.disabled = !!state.running || !state.available;
    note.textContent = state.available
      ? (state.message || i18n.t('Copies every photograph and video, with its albums and favourites. Run it again to bring in only what is new.'))
      : i18n.t('Open Ninaivu from its app to bring in Apple Photos.');
    return state;
  } catch { return null; }
}

async function startPhotos() {
  try {
    await json('/api/admin/apple-photos', { method: 'POST' });
    toast(i18n.t('Copying from Apple Photos…'));
  } catch (exc) { toast(exc.message, true); return; }
  for (let i = 0; i < 2880; i += 1) {
    const state = await showPhotos();
    if (!state || !state.running) break;
    await new Promise((done) => { setTimeout(done, 5000); });
  }
}

async function makeShortcuts() {
  const out = q('#shortcuts-made');
  if (!out) return;
  const button = q('#shortcuts-btn');
  button.disabled = true;
  try {
    const made = await json('/api/admin/shortcuts', { method: 'POST' });
    out.replaceChildren();
    if (made.qr) {
      const code = new Image();
      code.src = made.qr;
      code.alt = i18n.t('QR code for the Shortcuts');
      code.className = 'shortcuts-qr';
      out.appendChild(code);
    }
    const hint = document.createElement('p');
    hint.className = 'hint';
    hint.textContent = i18n.t('Point the iPhone camera at the code, or open these on this Mac. They can be fetched for fifteen minutes. The Shortcuts made before no longer work.');
    out.appendChild(hint);
    const list = document.createElement('ul');
    list.className = 'shortcuts-list';
    for (const item of made.items) {
      const row = document.createElement('li');
      const link = document.createElement('a');
      link.href = item.url;
      link.textContent = item.name;
      row.appendChild(link);
      list.appendChild(row);
    }
    out.appendChild(list);
    out.hidden = false;
  } catch (exc) {
    toast(exc.message, true);
  } finally {
    button.disabled = false;
  }
}

export function initMacTools() {
  const photos = q('#apple-photos-btn');
  if (photos) photos.onclick = startPhotos;
  const shortcuts = q('#shortcuts-btn');
  if (shortcuts) shortcuts.onclick = makeShortcuts;
  showPhotos();
}
