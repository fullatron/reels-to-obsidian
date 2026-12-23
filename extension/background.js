// Hands a finished list from the Instagram tab to the reels tool, even if the pop-up is closed.
chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (msg.type !== 'list' || sender.id !== chrome.runtime.id) return;
  chrome.runtime.sendNativeMessage('com.reels_to_obsidian.host', { cmd: 'add', list: msg.list }, (res) => {
    reply(chrome.runtime.lastError ? { ok: false, error: chrome.runtime.lastError.message } : res);
  });
  return true;
});
