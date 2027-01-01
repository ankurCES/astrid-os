// The player's own settings: bin/music puts them into its profile at each start. Those of /etc/firefox count here too
user_pref("extensions.enabledScopes", 9);        // 8 is /usr/lib/mozilla/extensions with our helper, which the person's own Firefox passes over. Without the 4 the part stays out that tells Astrid about the tabs
user_pref("extensions.startupScanScopes", 8);
user_pref("extensions.autoDisableScopes", 0);
user_pref("media.autoplay.default", 0);          // it was asked to play
user_pref("media.autoplay.blocking_policy", 0);
user_pref("dom.disable_beforeunload", true);     // the next wish needs no "Leave page?"
user_pref("browser.link.open_newwindow.override.external", 1);        // and goes where the last one was
user_pref("browser.startup.page", 0);
user_pref("browser.sessionstore.resume_from_crash", false);
user_pref("browser.toolbars.bookmarks.visibility", "never");
