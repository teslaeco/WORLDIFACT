import {prepareImage} from './file-input.js';

const base = '/api/images';
const choices = {revision: 'image-5-v2', points: 5};
const headers = {credentials: 'same-origin', cache: 'no-store', redirect: 'error'};

export async function currentImageOffer() {
  try {
    const response = await fetch(base + '/status', {...headers, signal: AbortSignal.timeout(10000)});
    if (!response.ok) return null;
    const {ready, terms, models} = await response.json();
    if (ready && terms?.revision === choices.revision && terms.points === choices.points && models?.includes('gpt-image-2.5-flare')) {
      return {...choices, model: 'gpt-image-2.5-flare'};
    }
  } catch { /* The form still supports uploaded references and local solids. */ }
  return null;
}

function receiptKey(owner, prompt) {
  return 'worldifact:prompt-reference:v1:' + owner + ':' + prompt.trim();
}

export async function imageForPrompt(owner, prompt, offer, notify, isCurrent) {
  const key = receiptKey(owner, prompt);
  const work = async () => {
    if (!isCurrent()) throw Error('Zmieniono konto. Wróć na konto, na którym rozpoczęto zadanie.');
    let receipt = JSON.parse(localStorage.getItem(key) || 'null');
    if (!receipt) {
      const isolated = prompt + '\nPokaż opisany obiekt w całości w widoku trzy czwarte, na gładkim tle, bez innych przedmiotów i napisów. Zachowaj wszystkie wskazane elementy obiektu.';
      receipt = {id: crypto.randomUUID(), imagePrompt: isolated.length <= 4000 ? isolated : prompt, ...offer};
      localStorage.setItem(key, JSON.stringify(receipt));
    }
    if (receipt.points !== offer.points || receipt.revision !== offer.revision || receipt.model !== offer.model) {
      throw Error('Zmieniono warunki generowania. Sprawdź poprzedni obraz na swoim koncie.');
    }
    const ensureCurrent = () => {
      if (!isCurrent()) throw Error('Konto uległo zmianie. Obraz pozostaje na koncie, które go zamówiło.');
    };
    const api = async (suffix, options) => {
      ensureCurrent();
      const response = await fetch(base + suffix, {...headers, signal: AbortSignal.timeout(180000), ...options});
      if (!response.ok) {
        let message = 'Usługa obrazów zwróciła ' + response.status;
        try { const issue = await response.json(); message = issue.error?.message || issue.error || message; } catch {}
        throw Error(message);
      }
      ensureCurrent();
      return response;
    };
    const getFile = async () => {
      const response = await api('/' + receipt.id + '/file');
      const blob = await response.blob();
      if (!blob.type.startsWith('image/')) throw Error('Zapisany wynik nie jest plikiem obrazu.');
      return prepareImage(new File([blob], 'Referencja z opisu.png', {type: blob.type}), 1024);
    };
    if (receipt.completed) return getFile();
    notify('Przygotowuję obraz z opisu…');
    const request = {id: receipt.id, prompt: receipt.imagePrompt || prompt, model: receipt.model, revision: receipt.revision, acceptedPoints: receipt.points};
    const created = await (await api('', {method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(request)})).json();
    let job = created.job;
    for (let poll = 0; poll <= 30; poll++) {
      if (job?.state === 'completed') {
        receipt.completed = true;
        localStorage.setItem(key, JSON.stringify(receipt));
        return getFile();
      }
      if (job?.state === 'failed' && job.settlement === 'released') {
        localStorage.removeItem(key);
        throw Error('Przygotowanie obrazu nie powiodło się. Punkty zostały zwolnione.');
      }
      if (job?.state === 'uncertain') throw Error('Trwa weryfikacja obrazu. Ponowne kliknięcie sprawdzi to samo zamówienie.');
      if (poll === 30) break;
      await new Promise(resolve => setTimeout(resolve, 3000));
      job = (await (await api('/' + receipt.id)).json()).job;
    }
    throw Error('Obraz jeszcze powstaje. Ponowne kliknięcie sprawdzi to samo zamówienie.');
  };
  return navigator.locks ? navigator.locks.request(key, work) : work();
}

export function imageAlreadyPaid(owner, prompt) {
  try { return Boolean(owner && JSON.parse(localStorage.getItem(receiptKey(owner,prompt)) || 'null')?.completed); }
  catch { return false; }
}
