"use strict"
// The name of our button, which nobody sees, hides the row with the address (userChrome.css). Firefox sets it back with each new page and tells an address only where we may be,
// so on every other page, such as the one where the person signs in, the row with the lock is there
browser.tabs.onUpdated.addListener((id, _, tab) => { if (tab.url) browser.browserAction.setTitle({ tabId: id, title: "music" }) })
