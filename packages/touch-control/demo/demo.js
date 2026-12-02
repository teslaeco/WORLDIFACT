'use strict';
const controlScript = new URL('../extension/control.js', document.currentScript.src).href;
document.getElementById('open-controls').addEventListener('click', event => {
  if (!event.isTrusted) return;
  if (globalThis.__WORLDIFACT_TOUCH_CONTROL__) {globalThis.__WORLDIFACT_TOUCH_CONTROL__.destroy(); return;}
  const practice = document.getElementById('practice-text'); practice.focus({preventScroll: true}); practice.scrollIntoView({block: 'start'});
  const script = document.createElement('script'); script.src = controlScript;
  script.onload = () => script.remove();
  script.onerror = () => {document.getElementById('demo-status').textContent = 'The local control script could not load.'; script.remove();};
  document.head.append(script);
});
document.getElementById('scene-button').addEventListener('click', () => {
  const scene = document.querySelector('.scene'); scene.classList.toggle('lit');
  document.getElementById('demo-status').textContent = scene.classList.contains('lit') ? 'The local scene is lit.' : 'The local scene is dim.';
});
