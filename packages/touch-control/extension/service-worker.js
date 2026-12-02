'use strict';
chrome.action.onClicked.addListener(async tab => {
  if (!Number.isInteger(tab.id)) return;
  try {
    const results = await chrome.scripting.executeScript({
      target: {tabId: tab.id, frameIds: [0]},
      world: 'ISOLATED',
      files: ['editing.js', 'key-state.js', 'control.js']
    });
    const enabled = results.at(-1)?.result?.enabled === true;
    await chrome.action.setBadgeText({tabId: tab.id, text: enabled ? 'ON' : ''});
    await chrome.action.setTitle({tabId: tab.id, title: 'WORLDIFACT · toggle on-page touch controls'});
  } catch {
    // Fixed metadata only: no URL, field value or arbitrary exception payload is logged.
    await chrome.action.setBadgeText({tabId: tab.id, text: '!'});
    await chrome.action.setTitle({tabId: tab.id, title: 'WORLDIFACT cannot run on this restricted page. Use a normal webpage in your own Chromium browser.'});
  }
});
