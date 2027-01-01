// Where Firefox starts from. Nothing here is locked: its settings change each of these, and what somebody has changed already stays
// The first start shows the page somebody asked for, not four pages about Firefox
pref("browser.aboutwelcome.enabled", false);
pref("startup.homepage_welcome_url", "");
pref("startup.homepage_welcome_url.additional", "");
pref("startup.homepage_override_url", "");
pref("browser.shell.checkDefaultBrowser", false);
// Signing out ends Firefox before it is ready, and it takes that for a crash. After the second one it would ask whether the pages shall come back
pref("browser.sessionstore.max_resumed_crashes", -1);
pref("toolkit.startup.max_resumed_crashes", -1);  // and signing out within half a minute counts as a fall too: after a few of those it would ask about a "Troubleshoot Mode"
// So it writes down what is open every 5 seconds and not every 15: a page opened just before is there again too
pref("browser.sessionstore.interval", 5000);
pref("browser.startup.page", 3);
// Our looks: ../../web/userChrome.css, which bin/firefox links into the profile
pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);
// Light or dark is what the desktop says, for Firefox, for its private windows and for the pages
pref("extensions.activeThemeID", "default-theme@mozilla.org");
pref("browser.theme.dark-private-windows", false);
pref("browser.display.background_color.dark", "#12141a");
pref("browser.tabs.inTitlebar", 0);
pref("browser.toolbars.bookmarks.visibility", "never");
// Our extension comes and changes with an update of the desktop: the folder of the program is looked through at each start, it holds nothing else
pref("extensions.startupScanScopes", 4);
pref("extensions.enabledScopes", 5);  // and not /usr/lib/mozilla/extensions: what lies there is for the music player alone
// A finished download is a sentence in the Line
pref("browser.download.alwaysOpenPanel", false);
// Nobody asked for these: advertisements, weather and stories, chat programs, reports about the person
pref("browser.newtabpage.activity-stream.showSponsored", false);
pref("browser.newtabpage.activity-stream.showSponsoredTopSites", false);
pref("browser.newtabpage.activity-stream.feeds.section.topstories", false);
pref("browser.newtabpage.activity-stream.showWeather", false);
pref("browser.newtabpage.activity-stream.widgets.weather.enabled", false);
pref("browser.newtabpage.activity-stream.asrouter.userprefs.cfr.addons", false);
pref("browser.newtabpage.activity-stream.asrouter.userprefs.cfr.features", false);
pref("browser.preferences.moreFromMozilla", false);
pref("pdfjs.featuresNotificationImpressionLimit", 0);        // "PDFs just got easier", above the first two that one opens
pref("browser.urlbar.suggest.quicksuggest.all", false);
pref("browser.urlbar.suggest.quicksuggest.sponsored", false);
pref("browser.ml.chat.enabled", false);
pref("browser.ml.linkPreview.optin", false);
pref("browser.smartwindow.enabled", false);
pref("datareporting.policy.dataSubmissionEnabled", false);        // without this one Firefox says that it sends something, though the next two are off
pref("datareporting.healthreport.uploadEnabled", false);
pref("datareporting.usage.uploadEnabled", false);
pref("app.shield.optoutstudies.enabled", false);
