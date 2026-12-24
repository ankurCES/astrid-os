package astrid.screen;

import android.app.SearchManager;
import android.content.*;
import android.content.pm.*;
import android.database.Cursor;
import android.graphics.*;
import android.graphics.drawable.*;
import android.media.AudioManager;
import android.media.tv.*;
import android.net.*;
import android.net.wifi.WifiManager;
import android.opengl.*;
import android.os.*;
import android.provider.Settings;
import android.text.*;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.net.*;
import java.text.SimpleDateFormat;
import java.util.*;
import java.util.concurrent.*;
import org.json.*;

/** The home screen: one space, looked at from one place. Ahead stands what to watch, above it what the deck sees and what the apps suggest, below it the console with everything that can be opened. */
class Home extends FrameLayout {
    static final int PAPER = 0xfff2f2f3, MIST = 0xffc4c4c8, FOG = 0xff9a9aa2, EDGE = 0xff4c4f59, GOLD = 0xffd8b56a, MID = 5, TITLE = 0, APP = 1, INPUT = 2, DECK = 3, TOOL = 4, INTEL = 5; static final long MIN = 60000, SPAN = 240 * MIN;
    final Main m; final Typeface face; final SharedPreferences kept; final PackageManager pm; final Handler ui = new Handler(Looper.getMainLooper()); final ExecutorService work = Executors.newFixedThreadPool(3), one = Executors.newSingleThreadExecutor();
    final GLSurfaceView gl; final Space space; final Glass glass; float u = 1; boolean placed, held; long touched, until;
    volatile int level = 2, gx = MID, gy; volatile List<Lane> rings = new ArrayList<>(); volatile Item[] board = {}; volatile boolean diving; volatile float reach; volatile String ends = "";

    /** Something to watch, as its app published it. */
    static class Title { String app, name, more = "", art, link, lane; int kind, rank; long length, place, seen; double score; double[] x; long left() { return length > 0 ? Math.max(length - place, 0) : 0; } }
    /** Something that stands in the space. The last line belongs to the drawing. */
    static class Item { String key, name, app, line = "", why = ""; volatile String art; Title t; Intent go; Bitmap icon; int kind, col, row; volatile int tone; volatile boolean on; float slot = Float.NaN, in; Item(int kind, String key, String name) { this.kind = kind; this.key = key; this.name = name; } }
    static class Lane { final String name; final List<Item> items = new ArrayList<>(); volatile int col; volatile float pos; Lane(String n) { name = n; } boolean ring() { return items.size() > 4; } int at() { return items.isEmpty() ? 0 : ring() ? Math.floorMod(col, items.size()) : Math.max(0, Math.min(col, items.size() - 1)); }
        /** The likeliest in the middle, the next ones to both sides of it. */
        void around() { if (!ring()) return; List<Item> a = new ArrayList<>(), b = new ArrayList<>(); for (int i = 0; i < items.size(); i++) if (i == 0 || i % 2 == 1) a.add(items.get(i)); else b.add(0, items.get(i)); items.clear(); items.addAll(a); items.addAll(b); } }

    Home(Main m) {
        super(m); this.m = m; pm = m.getPackageManager(); kept = m.getSharedPreferences("home", 0); face = Typeface.createFromAsset(m.getAssets(), "SchibstedGrotesk.ttf"); u = m.getResources().getDisplayMetrics().widthPixels / 1920f; setBackgroundColor(0);
        gl = new GLSurfaceView(m); gl.setEGLContextClientVersion(3); gl.setPreserveEGLContextOnPause(true); gl.setEGLConfigChooser((e, d) -> { for (int n : new int[]{4, 0}) { int[] a = {0x3024, 8, 0x3023, 8, 0x3022, 8, 0x3025, 16, 0x3040, 0x40, 0x3032, n > 0 ? 1 : 0, 0x3031, n, 0x3038}, k = {0}; javax.microedition.khronos.egl.EGLConfig[] c = {null}; if (e.eglChooseConfig(d, a, c, 1, k) && k[0] > 0) return c[0]; } throw new RuntimeException("no picture format"); });
        gl.getHolder().setFixedSize(1600, 900); /* 44 pictures a second instead of 35; the words lie on the glass, at full size */ gl.setRenderer(space = new Space(this)); gl.setRenderMode(GLSurfaceView.RENDERMODE_WHEN_DIRTY); addView(gl); addView(glass = new Glass()); setFocusable(true); setFocusableInTouchMode(true); if (Build.VERSION.SDK_INT >= 26) setDefaultFocusHighlightEnabled(false); touched = SystemClock.uptimeMillis();
    }
    void go(Intent i) { try { m.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); } catch (Exception e) { diving = false; glass.say("That did not open", "The app is missing or switched off.", ""); } }
    /** After each picture: at once again while something moves, half as often while only the sky drifts, and not at all once nobody has touched anything for a while. */
    void drawn(boolean moving) { if (moving) gl.requestRender(); else if (SystemClock.uptimeMillis() - touched < 90000) ui.postDelayed(gl::requestRender, 30); }
    void wake() { touched = SystemClock.uptimeMillis(); gl.requestRender(); }

    // --- what there is
    List<Title> titles = new ArrayList<>(); List<Object[]> lanes = new ArrayList<>(); List<Item> tools = new ArrayList<>(); final Set<String> away = new HashSet<>();
    static String s(Cursor c, String k) { int i = c.getColumnIndex(k); String v = i < 0 ? null : c.getString(i); return v == null || v.equals("null") ? "" : v.trim(); }
    static long n(Cursor c, String k) { int i = c.getColumnIndex(k); return i < 0 ? 0 : c.getLong(i); }
    String label(String app) { try { return pm.getApplicationLabel(pm.getApplicationInfo(app, 0)).toString(); } catch (Exception e) { return ""; } }
    void load() { one.execute(() -> {
        List<Title> t = new ArrayList<>(); List<Object[]> l = new ArrayList<>(); away.addAll(kept.getStringSet("away", new HashSet<>()));
        read("watch_next_program", null, t); try (Cursor c = getContext().getContentResolver().query(Uri.parse("content://android.media.tv/channel"), null, null, null, null)) {
            while (c != null && c.moveToNext()) if (s(c, "type").equals("TYPE_PREVIEW")) { String app = s(c, "package_name"), a = label(app), d = s(c, "display_name"); if (!a.isEmpty()) l.add(new Object[]{n(c, "_id"), d.contains(a) || a.contains(d) ? d : d + ", " + a, app}); }
        } catch (Exception e) { }
        read("preview_program", l, t); seed(t); rank(t); l.sort((a, b) -> Double.compare(habit((String) b[2]), habit((String) a[2])));
        List<Item> a = tools(); ui.post(() -> { titles = t; lanes = l; tools = a; build(); });
    }); }
    void read(String table, List<Object[]> l, List<Title> out) {
        try (Cursor c = getContext().getContentResolver().query(Uri.parse("content://android.media.tv/" + table), null, null, null, null)) {
            Map<String, Integer> nth = new HashMap<>(); while (c != null && c.moveToNext()) {
                Title t = new Title(); t.app = s(c, "package_name"); t.name = s(c, "title"); t.link = s(c, "intent_uri"); t.art = s(c, "poster_art_uri"); if (t.art.isEmpty()) t.art = s(c, "thumbnail_uri"); t.length = n(c, "duration_millis"); t.place = n(c, "last_playback_position_millis"); t.seen = n(c, "last_engagement_time_utc_millis");
                t.kind = l == null ? (int) n(c, "watch_next_type") : 9; String se = s(c, "season_display_number"), ep = s(c, "episode_display_number"); t.more = !se.isEmpty() && !ep.isEmpty() ? "Season " + se + ", episode " + ep : l == null ? "" : s(c, "short_description");
                if (l != null) for (Object[] o : l) if ((Long) o[0] == n(c, "channel_id")) t.lane = (String) o[1]; if (l != null && t.lane == null) continue; t.rank = nth.merge(t.lane, 1, Integer::sum);
                boolean done = t.length > 0 && t.place > t.length * .93; if (!t.name.isEmpty() && !t.link.isEmpty() && !done && !away.contains(t.app + t.name) && !label(t.app).isEmpty()) out.add(t);
            }
        } catch (Exception e) { android.util.Log.w("astrid", "the list could not be read: " + e); }
    }

    // --- what comes first: a small choice model that learns from what is opened here, on this projector only
    double[] w = {1.2, 1.6, .3, .8, 2, .6, 1.4, .2}; final List<long[]> opens = new ArrayList<>(); final List<String> whose = new ArrayList<>();
    void seed(List<Title> t) {
        synchronized (opens) { if (!opens.isEmpty()) return; String k = kept.getString("weights", ""); if (!k.isEmpty()) { String[] q = k.split(","); if (q.length == w.length) for (int i = 0; i < w.length; i++) w[i] = Double.parseDouble(q[i]); }
            for (String o : kept.getString("opens", "").split(";")) if (o.contains("@")) { whose.add(o.substring(0, o.indexOf('@'))); opens.add(new long[]{Long.parseLong(o.substring(o.indexOf('@') + 1))}); }
            if (opens.isEmpty()) for (Title q : t) if (q.kind != 9 && q.seen > 0) { whose.add(q.app); opens.add(new long[]{q.seen}); } }
    }
    /** How much of what is opened around this time of day, lately, is this app? */
    double habit(String app) {
        double mine = 0, sum = 1.5; long now = System.currentTimeMillis(); synchronized (opens) { for (int i = 0; i < opens.size(); i++) { long t = opens.get(i)[0]; double h = Math.abs(hour(t) - hour(now)); h = Math.min(h, 24 - h); double g = Math.exp(-h * h / 8 - (now - t) / 86400e3 / 60); sum += g; if (whose.get(i).equals(app)) mine += g; } } return mine / sum;
    }
    static double hour(long t) { Calendar c = Calendar.getInstance(); c.setTimeInMillis(t); return c.get(Calendar.HOUR_OF_DAY) + c.get(Calendar.MINUTE) / 60.0; }
    static double[] look(int kind, int rank, double days, double part, double habit, long left) { return new double[]{kind == 0 ? 1 : 0, kind == 1 || kind == 2 ? 1 : 0, kind == 3 ? 1 : 0, kind == 9 ? 4.0 / (3 + rank) : 0, kind == 9 ? 0 : Math.exp(-days / 21), part > .03 && part < .93 ? 1 : 0, habit, left > 0 ? Math.exp(-left / 36e5) : 0}; }
    static double dot(double[] a, double[] b) { double s = 0; for (int i = 0; i < a.length; i++) s += a[i] * b[i]; return s; }
    void rank(List<Title> t) { long now = System.currentTimeMillis(); Map<String, Double> h = new HashMap<>(); for (Title q : t) { q.x = look(q.kind, q.rank, Math.max(now - q.seen, 0) / 86400e3, q.length > 0 ? q.place / (double) q.length : 0, h.computeIfAbsent(q.app, this::habit), q.left()); q.score = dot(w, q.x); } t.sort((a, b) -> Double.compare(b.score, a.score)); }
    /** One step towards what was chosen, away from the rest that was shown (or the other way, for "not this one"). */
    static double[] learn(double[] w, double[][] shown, int pick, double step) {
        double[] p = new double[shown.length], n = w.clone(); double max = -1e9, sum = 0; for (double[] x : shown) max = Math.max(max, dot(w, x)); for (int i = 0; i < p.length; i++) sum += p[i] = Math.exp(dot(w, shown[i]) - max);
        for (int k = 0; k < w.length; k++) { double mean = 0; for (int i = 0; i < p.length; i++) mean += p[i] / sum * shown[i][k]; n[k] = Math.max(-4, Math.min(4, w[k] + step * (shown[pick][k] - mean))); } return n;
    }
    void chosen(Title t, Lane r, double step) {
        double[][] x = r.items.stream().filter(q -> q.t != null).map(q -> q.t.x).toArray(double[][]::new); int i = 0; while (i < x.length && x[i] != t.x) i++; if (i < x.length) w = learn(w, x, i, step);
        StringBuilder b = new StringBuilder(); for (double q : w) b.append(b.length() > 0 ? "," : "").append(q); kept.edit().putString("weights", b.toString()).apply();
    }
    void opened(String app) { StringBuilder b = new StringBuilder(); synchronized (opens) { opens.add(new long[]{System.currentTimeMillis()}); whose.add(app); for (int i = Math.max(0, opens.size() - 400); i < opens.size(); i++) b.append(whose.get(i)).append('@').append(opens.get(i)[0]).append(';'); } kept.edit().putString("opens", b.toString()).apply(); }

    // --- the space
    void build() {
        long now = System.currentTimeMillis(); if (until < now + 3 * MIN) until = 0; // an evening that is over sets no end any more
        Map<String, Item> had = new HashMap<>(); for (Lane l : rings) for (Item i : l.items) had.put(l.name + i.key, i); List<Lane> out = new ArrayList<>(); Lane was = level >= 2 && level - 2 < rings.size() ? rings.get(level - 2) : null;
        Lane first = new Lane(until > 0 ? "Over by " + clock(until) : "Carry on"); for (Title t : titles) if (until > 0 ? t.left() > 3 * MIN && now + t.left() <= until && first.items.size() < 40 : t.kind != 9) put(first, t, had, "Carry on"); out.add(first);
        if (!asked.isEmpty()) out.add(found(had));
        if (!cards.isEmpty()) { Lane l = new Lane("Live from the deck"); for (Item i : cards) { Item o = had.get(l.name + i.key); if (o != null) { o.name = i.name; o.line = i.line; o.why = i.why; o.app = i.app; if (i.art != null) o.art = i.art; i = o; } l.items.add(i); } out.add(l); }
        for (Object[] q : lanes) { Lane l = new Lane((String) q[1]); for (Title t : titles) if (q[1].equals(t.lane)) put(l, t, had, l.name); if (!l.items.isEmpty()) out.add(l); }
        for (Lane l : out) { l.around(); for (Lane o : rings) if ((o.name.equals(l.name) || o == rings.get(0) && l == first) && !o.items.isEmpty() && !l.items.isEmpty()) { String k = o.items.get(o.at()).key; int n = l.at(); for (int i = 0; i < l.items.size(); i++) if (l.items.get(i).key.equals(k)) n = i; l.col = n; l.pos = n + (o.pos - o.col); } }
        if (was != null && level > 2) { int k = 2; for (int i = 0; i < out.size(); i++) if (out.get(i).name.equals(was.name)) k = i + 2; level = k; } rings = out; lay();
        if (!placed && titles.size() + tools.size() > 0) { placed = true; String usual = usual(); level = first.items.isEmpty() ? 0 : 2; for (Item i : board) if (i.key.equals(usual)) { level = 0; gx = i.col; gy = i.row; } } if (level == 2 && first.items.isEmpty() && until == 0) level = 0; tell();
    }
    // --- looking for something: titles and apps here, then the shops that take a question
    // (Google's own search opens for Google's home only; the microphone key still reaches it)
    String asked = ""; EditText box;
    void ask() {
        if (box != null) return; EditText b = box = new EditText(m); b.setTypeface(face); b.setTextSize(android.util.TypedValue.COMPLEX_UNIT_PX, 40 * u); b.setTextColor(PAPER); b.setHint("What are you looking for?"); b.setHintTextColor(FOG); b.setSingleLine(); b.setGravity(Gravity.CENTER); b.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH | android.view.inputmethod.EditorInfo.IME_FLAG_NO_EXTRACT_UI);
        b.setBackground(null); LayoutParams p = new LayoutParams(Math.round(1000 * u), LayoutParams.WRAP_CONTENT, Gravity.CENTER_HORIZONTAL); p.topMargin = Math.round(300 * u); addView(b, p); glass.setVisibility(INVISIBLE); b.setOnEditorActionListener((v, a, e) -> { String q = b.getText().toString().trim(); hush(); if (!q.isEmpty()) { asked = q; build(); level = 3; rings.get(1).col = 0; tell(); } return true; });
        b.requestFocus(); b.postDelayed(() -> m.getSystemService(android.view.inputmethod.InputMethodManager.class).showSoftInput(b, 0), 100);
    }
    void hush() { if (box == null) return; m.getSystemService(android.view.inputmethod.InputMethodManager.class).hideSoftInputFromWindow(getWindowToken(), 0); removeView(box); box = null; glass.setVisibility(VISIBLE); requestFocus(); wake(); }
    static boolean fits(String text, String asked) { text = " " + text.toLowerCase().replaceAll("[^\\p{L}\\p{N}]+", " "); for (String w : asked.toLowerCase().split("[^\\p{L}\\p{N}]+")) if (!w.isEmpty() && !text.contains(" " + w)) return false; return true; }
    Lane found(Map<String, Item> had) {
        Lane l = new Lane("Found for \u201c" + asked + "\u201d"); for (int k = 0; k < 2; k++) for (Title t : titles) if (fits(t.name, asked) ? k == 0 : k == 1 && fits(t.name + " " + t.more, asked)) put(l, t, had, l.name); for (Item i : tools) if (i.kind == APP && fits(i.name, asked)) { Item o = new Item(APP, i.key, i.name); o.app = i.app; o.go = i.go; o.line = i.line; o.art = i.art; l.items.add(o); }
        for (String[] s : new String[][]{{"YouTube", "com.google.android.youtube.tv", "https://www.youtube.com/results?search_query="}, {"Play Store", "com.android.vending", "market://search?q="}}) { Intent go = new Intent(Intent.ACTION_VIEW, Uri.parse(s[2] + Uri.encode(asked))).setPackage(s[1]); if (go.resolveActivity(pm) == null) continue; Item o = new Item(TOOL, s[1], "Look on " + s[0]); o.line = "Opens " + s[0] + " with \u201c" + asked + "\u201d"; o.go = go; o.art = "card:" + o.name; if (!ready.containsKey(o.art)) ready.put(o.art, card(o.name, GOLD)); l.items.add(o); } return l;
    }
    void put(Lane l, Title t, Map<String, Item> had, String name) { Item i = had.get(name + t.app + t.name); if (i == null) i = new Item(TITLE, t.app + t.name, t.name); i.t = t; i.app = t.app; i.art = t.art.isEmpty() ? null : t.art; l.items.add(i); }
    /** The console: eleven columns, what is used most in the middle of the first row, search and settings at its ends. */
    void lay() {
        List<int[]> free = new ArrayList<>(); for (int r = 0; r < 6; r++) for (int c = 0; c < 11; c++) if (r > 0 || c > 0 && c < 10) free.add(new int[]{c, r}); free.sort((a, b) -> Double.compare(Math.abs(a[0] - MID + .1) + 2.6 * a[1], Math.abs(b[0] - MID + .1) + 2.6 * b[1])); int n = 0; for (Item i : tools) { if (i.kind == TOOL) { i.row = 0; i.col = i.key.equals("search") ? 0 : 10; } else { i.col = free.get(n)[0]; i.row = free.get(n++)[1]; } } board = tools.toArray(new Item[0]);
    }
    Item item() { List<Lane> r = rings; if (level >= 2) { Lane l = level - 2 < r.size() ? r.get(level - 2) : null; return l == null || l.items.isEmpty() ? null : l.items.get(l.at()); } if (level == 0) for (Item i : board) if (i.col == gx && i.row == gy) return i; return null; }
    /** The place that is opened most around now, if one clearly is. */
    String usual() { String best = null; double b = .4; for (String a : new HashSet<>(whose)) { double h = habit(a); if (h > b && opens.size() > 12 && !opens.isEmpty() && kept.contains("opens")) { b = h; best = a; } } return best; }
    List<Item> tools() {
        List<Item> out = new ArrayList<>(); TvInputManager tv = (TvInputManager) getContext().getSystemService(Context.TV_INPUT_SERVICE); Set<String> parents = new HashSet<>(); List<TvInputInfo> in = tv == null ? new ArrayList<>() : tv.getTvInputList(); for (TvInputInfo i : in) if (i.getParentId() != null) parents.add(i.getParentId());
        for (TvInputInfo i : in) if (i.getType() == TvInputInfo.TYPE_HDMI && i.isPassthroughInput() && !parents.contains(i.getId())) { CharSequence l = i.loadCustomLabel(getContext()); if (l == null || l.length() == 0) l = i.loadLabel(getContext()); Item o = new Item(INPUT, "input", l == null || l.length() == 0 ? "HDMI" : l.toString()); o.go = new Intent(Intent.ACTION_VIEW, TvContract.buildChannelUriForPassthroughInput(i.getId())); int s = -1; try { s = tv.getInputState(i.getId()); } catch (Exception e) { } o.on = s == 0; o.line = s == 0 ? "On, at the HDMI port" : s == 1 ? "At the HDMI port, asleep. Opening it wakes it." : "Nothing is connected to the HDMI port"; o.icon = glyph(o); out.add(o); }
        Item d = new Item(DECK, "deck", "Deck"); d.icon = square(getResources().getDrawable(R.drawable.icon, null)); out.add(d); List<Item> a = new ArrayList<>();
        for (ResolveInfo r : pm.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LEANBACK_LAUNCHER), 0)) { String q = r.activityInfo.packageName; if (q.equals(getContext().getPackageName()) || q.equals("com.android.tv.settings")) continue; Item o = new Item(APP, q, r.loadLabel(pm).toString()); o.app = q; o.go = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LEANBACK_LAUNCHER).setComponent(new ComponentName(q, r.activityInfo.name)); o.icon = square(r.loadIcon(pm)); Title best = null; int n = 0; for (Title t : titles) if (t.app.equals(q)) { if (best == null) best = t; if (t.kind != 9) n++; }
            if (best != null) o.art = best.art; else { Drawable b = r.activityInfo.loadBanner(pm); if (b != null) { o.art = "banner:" + q; Bitmap k = Bitmap.createBitmap(640, 360, Bitmap.Config.ARGB_8888); b.setBounds(0, 0, 640, 360); b.draw(new Canvas(k)); ready.put(o.art, k); } } o.line = n > 1 ? n + " titles to carry on with" : n == 1 ? "Carry on with " + best.name : best != null ? "Suggests " + best.name : "Hold OK for details, or to remove it"; a.add(o); }
        a.sort((x, y) -> { int o = Long.compare(used(y.key), used(x.key)); return o != 0 ? o : x.name.compareToIgnoreCase(y.name); }); out.addAll(a); for (String[] t : new String[][]{{"search", "Search", "Type here, or hold the microphone key on the remote and speak."}, {"settings", "Settings", "Picture, sound, network, accounts and apps."}}) { Item o = new Item(TOOL, t[0], t[1]); o.line = t[2]; if (o.key.equals("settings")) o.go = new Intent(Settings.ACTION_SETTINGS); o.icon = glyph(o); out.add(o); } return out;
    }
    long used(String app) { synchronized (opens) { return 64 - Long.numberOfLeadingZeros(whose.stream().filter(app::equals).count()); } } // in doublings, so that apps rarely change places
    static final Map<String, Bitmap> ready = new ConcurrentHashMap<>();
    static Bitmap square(Drawable d) { int n = 192; Bitmap b = Bitmap.createBitmap(n, n, Bitmap.Config.ARGB_8888); Canvas c = new Canvas(b); c.drawColor(0xff14161a); if (d instanceof AdaptiveIconDrawable) { int o = n / 4; for (Drawable q : new Drawable[]{((AdaptiveIconDrawable) d).getBackground(), ((AdaptiveIconDrawable) d).getForeground()}) if (q != null) { q.setBounds(-o, -o, n + o, n + o); q.draw(c); } } else { d.setBounds(0, 0, n, n); d.draw(c); } return b; }
    static Bitmap glyph(Item i) {
        Bitmap b = Bitmap.createBitmap(192, 192, Bitmap.Config.ARGB_8888); Canvas c = new Canvas(b); c.drawColor(0xff171a20); Paint p = new Paint(Paint.ANTI_ALIAS_FLAG); p.setColor(PAPER); p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(6); p.setStrokeCap(Paint.Cap.ROUND);
        if (i.kind == INPUT) { c.drawRect(56, 62, 136, 112, p); c.drawLine(76, 128, 116, 128, p); } else if (i.key.equals("search")) { c.drawCircle(90, 90, 26, p); c.drawLine(110, 110, 130, 130, p); } else for (int k = 0; k < 3; k++) { int y = 72 + k * 24, x = k == 1 ? 82 : 114; c.drawLine(58, y, 134, y, p); p.setStyle(Paint.Style.FILL); p.setColor(0xff171a20); c.drawCircle(x, y, 11, p); p.setColor(PAPER); p.setStyle(Paint.Style.STROKE); c.drawCircle(x, y, 9, p); } return b;
    }

    // --- the remote
    public boolean dispatchKeyEvent(KeyEvent e) {
        if (box != null) { if (e.getKeyCode() == KeyEvent.KEYCODE_BACK) { if (e.getAction() == KeyEvent.ACTION_UP) hush(); return true; } return super.dispatchKeyEvent(e); }
        int k = e.getKeyCode(); boolean down = e.getAction() == KeyEvent.ACTION_DOWN, ok = k == KeyEvent.KEYCODE_DPAD_CENTER || k == KeyEvent.KEYCODE_ENTER; if (k != KeyEvent.KEYCODE_BACK && !ok && (k < KeyEvent.KEYCODE_DPAD_UP || k > KeyEvent.KEYCODE_DPAD_RIGHT)) return super.dispatchKeyEvent(e); if (diving) return true; wake(); Item i = item();
        if (ok) { if (down && e.getRepeatCount() == 0) held = false; else if (down && !held && e.getEventTime() - e.getDownTime() > 600) { held = true; more(i); } else if (!down && !held) { if (level == 1) { level = 2; if (until > 0) { rings.get(0).col = 0; build(); } else tell(); } else if (i != null) open(i); } return true; }
        if (k == KeyEvent.KEYCODE_BACK) { if (!down && !home() && !isHome()) return super.dispatchKeyEvent(e); return true; }
        if (!down) return true; int x = k == KeyEvent.KEYCODE_DPAD_RIGHT ? 1 : k == KeyEvent.KEYCODE_DPAD_LEFT ? -1 : 0, y = k == KeyEvent.KEYCODE_DPAD_UP ? 1 : k == KeyEvent.KEYCODE_DPAD_DOWN ? -1 : 0; playSoundEffect(x > 0 ? SoundEffectConstants.NAVIGATION_RIGHT : x < 0 ? SoundEffectConstants.NAVIGATION_LEFT : y > 0 ? SoundEffectConstants.NAVIGATION_UP : SoundEffectConstants.NAVIGATION_DOWN); move(x, y); return true;
    }
    boolean isHome() { ResolveInfo r = pm.resolveActivity(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME), PackageManager.MATCH_DEFAULT_ONLY); return r != null && r.activityInfo.packageName.equals(m.getPackageName()); }
    /** Back to what to watch; false when already there. */
    boolean home() { hush(); boolean there = level == 2 && until == 0 && asked.isEmpty() && (rings.isEmpty() || rings.get(0).at() == 0) || rings.isEmpty(); if (there) return false; until = 0; asked = ""; level = 2; rings.get(0).col = 0; build(); if (!rings.isEmpty()) rings.get(0).col = 0; tell(); return true; }
    void move(int x, int y) {
        if (level == 0) {
            Item best = null; float b = 99; for (Item i : board) { int dx = i.col - gx, dy = i.row - gy; float d = x != 0 ? (dy == 0 && dx * x > 0 ? Math.abs(dx) : 99) : y < 0 ? (dy == 1 ? Math.abs(dx) : 99) : dy == -1 ? Math.abs(dx) : 99; if (d < b) { b = d; best = i; } } if (best != null) { gx = best.col; gy = best.row; } else if (y > 0) level = rings.isEmpty() || rings.get(0).items.isEmpty() ? rings.size() > 1 ? 3 : 0 : 1;
        } else if (level == 1) { if (x != 0) { dial(x); return; } level += y; if (until > 0) { rings.get(0).col = 0; build(); return; } if (level == 0) enter(); }
        else { Lane l = rings.get(level - 2); if (x != 0) l.col = l.ring() ? l.col + x : Math.max(0, Math.min(l.items.size() - 1, l.col + x)); else { int to = level + y; if (to == 2 && rings.get(0).items.isEmpty()) to = 0; if (to < rings.size() + 2) level = to; if (level == 0) enter(); } } tell();
    }
    void enter() { gx = MID; gy = 0; }
    void dial(int side) { long q = 15 * MIN, now = System.currentTimeMillis(), base = until > 0 ? until : (now + 90 * MIN) / q * q; until = Math.max((now / q + 2) * q, Math.min(base + side * q, now + SPAN)); build(); }
    void open(Item i) {
        if (i.kind == INTEL || i.kind == DECK) { if (m.out == null) return; if (i.kind == DECK) opened("deck"); m.ask(i.app == null ? "" : i.app); return; } // the picture from the computer comes by itself
        if (i.key.equals("search")) { ask(); return; }
        Intent go = i.go; if (i.kind == TITLE) { Title t = i.t; chosen(t, rings.get(level - 2), .15); go = null; try { go = Intent.parseUri(t.link, Intent.URI_INTENT_SCHEME); go.setSelector(null); if (go.getComponent() == null) go.setPackage(t.app); ComponentName n = go.resolveActivity(pm); if (n == null || !n.getPackageName().equals(t.app)) go = null; } catch (URISyntaxException e) { } if (go == null) go = pm.getLeanbackLaunchIntentForPackage(t.app); } // only ever into the app that published it
        if (go == null) return; if (i.kind != TOOL) opened(i.kind == TITLE ? i.t.app : i.key); diving = true; glass.animate().alpha(0).setDuration(200); Intent it = go; ui.postDelayed(() -> go(it), 330); ui.postDelayed(() -> { if (diving && hasWindowFocus()) back(); }, 4000); // it never came
    }
    void more(Item i) { if (i == null) return; if (i.kind == APP) go(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + i.app))); else if (i.kind == TITLE) { chosen(i.t, rings.get(level - 2), -.15); away.add(i.key); kept.edit().putStringSet("away", new HashSet<>(away)).apply(); titles.remove(i.t); build(); } }
    void back() { ui.postDelayed(() -> { diving = false; glass.animate().alpha(1).setDuration(350); wake(); }, 120); load(); } // seen again after an app
    String clock(long t) { return android.text.format.DateFormat.getTimeFormat(m).format(new Date(t)); }
    String hourName(long t) { return new SimpleDateFormat(android.text.format.DateFormat.is24HourFormat(m) ? "HH:mm" : "h a", Locale.getDefault()).format(new Date(t)); }

    /** Says what is chosen. */
    void tell() {
        long now = System.currentTimeMillis(); Item i = item(); float r = 0; String e = ""; boolean live = m.out != null;
        if (level == 1) { int n = 0; for (Title t : titles) if (t.left() > 3 * MIN && now + t.left() <= until) n++; if (until == 0) glass.say("How long do you have?", "Left and right set an end. Only what is over by then stays.", ""); else { r = (until - now) / (float) SPAN; glass.say("Until " + clock(until), (n == 1 ? "One title fits" : n + " titles fit") + ". Up to see them.", ""); } }
        else if (i == null) glass.say(until > 0 ? "Nothing fits" : "Nothing started yet", until > 0 ? "Go down and move the end further right." : "Start something in one of your apps and it shows up here.", "");
        else if (i.kind == TITLE) { Title t = i.t; long left = t.left(); String a = label(t.app); r = left > 0 ? Math.min(1, left / (float) SPAN) : 0; e = left > 0 && left <= SPAN ? "Ends " + clock(now + left) : ""; glass.say(t.name, a + (left > 0 ? ", " + span(left) + (t.place > 0 ? " left" : "") : ""), why(t, a, now)); }
        else if (i.kind == DECK) glass.say("Deck", live ? "Live. Press to fill the wall with it." : "Open Astrid Deck on your computer, on the same network.", live ? "Your world of signals, patterns and cameras." : "Its cameras, signals and patterns then show here by themselves.");
        else glass.say(i.name, i.line, i.kind == INTEL ? i.why : habit(i.key) > .35 && kept.contains("opens") ? "You often open it around this time." : i.why);
        reach = r; ends = e; glass.around(level >= 2 && level - 1 < rings.size() ? rings.get(level - 1).name : level == 1 ? rings.isEmpty() ? "" : rings.get(0).name : level == 0 ? "Until when?" : "", level > 2 ? rings.get(level - 3).name : level == 2 ? "Until when?" : level == 1 ? "Apple TV, deck and apps" : ""); wake();
    }

    // --- what the deck on the computer sends: things seen, found and counted, with small pictures
    List<Item> cards = new ArrayList<>(); List<String[]> facts = new ArrayList<>(); Item news; Bitmap shot; final Map<String, Integer> prints = new HashMap<>();
    void intel(byte[] d) { ui.post(() -> { try {
        JSONObject o = new JSONObject(new String(d, "UTF-8")); List<Item> c = new ArrayList<>(); JSONArray a = o.getJSONArray("cards"); for (int k = 0; k < a.length(); k++) { JSONObject q = a.getJSONObject(k); Item i = new Item(INTEL, q.getString("id"), q.getString("name")); i.line = q.optString("line"); i.why = q.optString("why"); i.app = q.optString("page"); i.tone = 0; String art = shown.get(i.key); if (!q.optBoolean("picture")) { art = "card:" + i.key + i.name.hashCode(); if (!ready.containsKey(art)) ready.put(art, card(i.name, Color.parseColor(q.optString("tint", "#c4c4c8")))); } i.art = art; c.add(i); }
        List<String[]> f = new ArrayList<>(); a = o.getJSONArray("facts"); for (int k = 0; k < a.length(); k++) f.add(new String[]{a.getJSONArray(k).getString(0), a.getJSONArray(k).getString(1), a.getJSONArray(k).getString(2)}); Set<String> ids = new HashSet<>(); for (Item i : c) ids.add(i.key); shown.keySet().retainAll(ids); ready.keySet().removeIf(k -> k.startsWith("deck:") && !ids.contains(k.substring(5))); cards = c; facts = f; Item before = news; news = null; for (Item i : c) if (i.key.equals(o.optString("news"))) news = i; if (before == null || news == null || !before.key.equals(news.key)) shot = news == null ? null : ready.get("deck:" + news.key); build(); glass.invalidate();
    } catch (Exception e) { android.util.Log.w("astrid", "from the deck: " + e); } }); }
    final Map<String, String> shown = new ConcurrentHashMap<>();
    /** A picture for one of the cards; the newest one takes the place of the last. */
    void intel(String id, byte[] jpeg) { Bitmap b = BitmapFactory.decodeByteArray(jpeg, 0, jpeg.length); if (b == null) return; String at = "deck:" + id; boolean fresh = shown.put(id, at) == null; ready.put(at, b); Space.Pic p; synchronized (space.pics) { p = space.pics.get(at); } if (p != null) p.in = b; ui.post(() -> { for (Item i : cards) if (i.key.equals(id)) i.art = at; if (news != null && news.key.equals(id)) { shot = b; glass.invalidate(); } if (fresh) build(); gl.requestRender(); }); }
    void line() { ui.post(() -> { if (m.out == null) { cards = new ArrayList<>(); facts = new ArrayList<>(); news = null; shot = null; if (level > 2) level = 2; build(); } else tell(); glass.invalidate(); }); }
    Bitmap card(String s, int tone) { Bitmap b = Bitmap.createBitmap(640, 360, Bitmap.Config.ARGB_8888); Canvas c = new Canvas(b); Paint p = new Paint(Paint.ANTI_ALIAS_FLAG); p.setShader(new LinearGradient(0, 0, 640, 360, new int[]{0xff10131a, Color.rgb(Color.red(tone) / 4 + 10, Color.green(tone) / 4 + 10, Color.blue(tone) / 4 + 12)}, null, Shader.TileMode.CLAMP)); c.drawPaint(p); p.setShader(null); p.setColor(tone); Path g = new Path(); g.moveTo(52, 58); g.lineTo(64, 74); g.lineTo(52, 90); g.lineTo(40, 74); g.close(); c.drawPath(g, p); TextPaint t = new TextPaint(Paint.ANTI_ALIAS_FLAG); t.setTypeface(face); t.setTextSize(46); t.setColor(PAPER); c.translate(40, 120); StaticLayout.Builder.obtain(s, 0, s.length(), t, 560).setMaxLines(4).setEllipsize(TextUtils.TruncateAt.END).build().draw(c); return b; }

    static String span(long ms) { long n = Math.max(1, Math.round(ms / 6e4)); return n < 60 ? n + (n == 1 ? " minute" : " minutes") : n / 60 + " h" + (n % 60 > 0 ? " " + n % 60 + " min" : ""); }
    static String ago(long d) { return d < 1 ? "today" : d < 2 ? "yesterday" : d < 14 ? d + " days ago" : d < 60 ? d / 7 + " weeks ago" : d / 30 + " months ago"; }
    String why(Title t, String app, long now) {
        String a = (t.kind == 9 || t.more.isEmpty() ? "" : t.more + ". ") + (t.kind == 1 ? "The next episode is ready." : t.kind == 2 ? "A new episode is out." : t.kind == 3 ? "On your watchlist." : t.kind == 9 ? "" : t.place > MIN ? "You stopped " + span(t.place) + " in, " + ago((now - t.seen) / 86400000) + "." : "You opened it " + ago((now - t.seen) / 86400000) + ".");
        return a + (t.kind != 9 && habit(t.app) > .35 ? " You often watch " + app + " around this time." : "") + (t.kind == 9 ? t.more : "");
    }

    // --- pictures: fetched from the address the app gave, kept on the projector
    void picture(Space.Pic p, int wide) { Bitmap r = ready.get(p.at); if (r != null) { p.in = r; gl.requestRender(); return; } if (p.at.indexOf("://") < 0) return; work.execute(() -> { try { Bitmap b = picture(p.at, wide); if (b != null) { p.in = b; gl.requestRender(); } } catch (Exception | OutOfMemoryError e) { android.util.Log.w("astrid", "no picture: " + e); } }); }
    /** The main colour of the chosen picture, for the light in the room. */
    void tone(Item i) { String a = i.art; i.tone = 0xff202228; if (a == null) return; work.execute(() -> { try { Bitmap b = ready.get(a); if (b == null && a.contains("://")) b = picture(a, 16); if (b == null) return; Bitmap s = Bitmap.createScaledBitmap(b, 12, 7, true); float r = 0, g = 0, l = 0, w = 0; for (int y = 0; y < 7; y++) for (int x = 0; x < 12; x++) { int c = s.getPixel(x, y); float[] v = new float[3]; Color.colorToHSV(c, v); float k = v[1] * v[2] + .02f; r += Color.red(c) * k; g += Color.green(c) * k; l += Color.blue(c) * k; w += k; } i.tone = Color.rgb((int) (r / w), (int) (g / w), (int) (l / w)); gl.requestRender(); } catch (Exception e) { } }); }
    Bitmap picture(String at, int wide) throws IOException {
        File f = new File(m.getCacheDir(), Integer.toHexString(at.hashCode()) + "-" + at.length()); if (!f.exists()) {
            InputStream in; if (at.startsWith("https://")) { HttpURLConnection c = (HttpURLConnection) new URL(at).openConnection(); c.setConnectTimeout(8000); c.setReadTimeout(12000); in = c.getInputStream(); } else if (at.startsWith("content://") || at.startsWith("android.resource://")) in = m.getContentResolver().openInputStream(Uri.parse(at)); else return null;
            File p = File.createTempFile("part", null, m.getCacheDir()); try (InputStream i = in; OutputStream o = new FileOutputStream(p)) { byte[] b = new byte[1 << 15]; int n, sum = 0; while ((n = i.read(b)) > 0) { o.write(b, 0, n); if ((sum += n) > 12 << 20) throw new IOException("too large"); } p.renameTo(f); } finally { p.delete(); } }
        f.setLastModified(System.currentTimeMillis()); BitmapFactory.Options o = new BitmapFactory.Options(); o.inJustDecodeBounds = true; BitmapFactory.decodeFile(f.getPath(), o); if (o.outWidth <= 0) { f.delete(); return null; } o.inSampleSize = 1; while (o.outWidth / (o.inSampleSize * 2) >= wide) o.inSampleSize *= 2; o.inJustDecodeBounds = false; o.inPreferredConfig = Bitmap.Config.RGB_565; return BitmapFactory.decodeFile(f.getPath(), o);
    }
    void tidy() { work.execute(() -> { File[] f = m.getCacheDir().listFiles(); if (f != null) for (File q : f) if (System.currentTimeMillis() - q.lastModified() > 21 * 86400000L) q.delete(); }); }

    // --- the glass between you and the space: time, state of things, what is chosen, what the deck sees
    class Glass extends View {
        final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG); final TextPaint tp = new TextPaint(Paint.ANTI_ALIAS_FLAG); { tp.setTypeface(face); } String name = "", what = "", why = "", over = "", under = ""; float mix = 1; android.animation.ValueAnimator a;
        Glass() { super(m); }
        void say(String n, String w, String y) { if (n.equals(name) && w.equals(what) && y.equals(why)) return; boolean other = !n.equals(name); name = n; what = w; why = y; setContentDescription(n + ". " + w); if (m.getSystemService(android.view.accessibility.AccessibilityManager.class).isEnabled()) announceForAccessibility(n + ". " + w + " " + y); if (other) { if (a != null) a.cancel(); a = android.animation.ValueAnimator.ofFloat(0, 1); a.setDuration(240); a.addUpdateListener(q -> { mix = (Float) q.getAnimatedValue(); invalidate(); }); a.start(); } invalidate(); }
        void around(String o, String n) { over = o; under = n; invalidate(); }
        float text(Canvas c, String s, float x, float y, int size, int color, int side, float wide) { tp.setTextSize(size * u); tp.setColor(color); s = TextUtils.ellipsize(s, tp, wide * u, TextUtils.TruncateAt.END).toString(); float w = tp.measureText(s) / u; c.drawText(s, (side == 0 ? x : side == 1 ? x - w / 2 : x - w) * u, y * u, tp); return w; }
        int fade(int c, float a) { return Color.argb(Math.round(255 * a), Color.red(c), Color.green(c), Color.blue(c)); }
        void gem(Canvas c, float x, float y, float r, int color) { p.setColor(color); p.setStyle(Paint.Style.FILL); Path g = new Path(); g.moveTo(x * u, (y - r * 1.3f) * u); g.lineTo((x + r) * u, y * u); g.lineTo(x * u, (y + r * 1.3f) * u); g.lineTo((x - r) * u, y * u); g.close(); c.drawPath(g, p); }
        void arrow(Canvas c, float x, float y, int up) { p.setColor(FOG); p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(2.5f * u); c.drawLine((x - 9) * u, y * u, x * u, (y - 7 * up) * u, p); c.drawLine(x * u, (y - 7 * up) * u, (x + 9) * u, y * u, p); p.setStyle(Paint.Style.FILL); }
        protected void onDraw(Canvas c) {
            long t = System.currentTimeMillis(); boolean live = m.out != null; p.setShader(new LinearGradient(0, 0, 0, 170 * u, 0xd0000000, 0, Shader.TileMode.CLAMP)); c.drawRect(0, 0, 1920 * u, 170 * u, p); p.setShader(null); text(c, clock(t), 84, 96, 52, PAPER, 0, 400); text(c, new SimpleDateFormat("EEEE, MMMM d", Locale.getDefault()).format(new Date(t)), 84, 130, 22, MIST, 0, 500);
            // the state of the projector, from the right
            float x = 1836, y = 90; for (String[] s : state()) { x -= text(c, s[1], x, y, 23, s[0].equals("!") ? GOLD : MIST, 2, 400) + 12; if (s[0].equals("wifi")) { int n = Integer.parseInt(s[2]); for (int i = 3; i >= 0; i--) { p.setColor(i < n ? PAPER : EDGE); p.setStyle(Paint.Style.FILL); c.drawRect((x - 5) * u, (y - 5 - i * 4) * u, x * u, y * u, p); x -= 8; } } else if (s[0].equals("part")) { float k = Float.parseFloat(s[2]); p.setStyle(Paint.Style.FILL); p.setColor(EDGE); c.drawRect((x - 46) * u, (y - 9) * u, x * u, (y - 5) * u, p); p.setColor(PAPER); c.drawRect((x - 46) * u, (y - 9) * u, (x - 46 + 46 * k) * u, (y - 5) * u, p); x -= 46; } x -= 34; }
            text(c, live ? "Deck live" : "Deck not connected", 1836, 124, 21, live ? MIST : FOG, 2, 400); gem(c, 1836 - tp.measureText(live ? "Deck live" : "Deck not connected") / u - 18, 117, 6, live ? GOLD : EDGE);
            // what is chosen
            float s = 1 - (1 - mix) * (1 - mix), top = level == 0 ? 520 : 652; int up = Math.round(14 * (1 - s)); text(c, name, 960, top + up, level == 0 ? 44 : 54, fade(PAPER, s), 1, level == 0 ? 1200 : 820); text(c, what, 960, top + (level == 0 ? 36 : 46) + up, level == 0 ? 25 : 28, fade(MIST, s), 1, level == 0 ? 1100 : 800); if (level != 0) text(c, why, 960, top + 82 + up, 22, fade(FOG, s), 1, 780);
            if (level >= 2 && level - 2 < rings.size()) text(c, rings.get(level - 2).name, 960, 122, 26, PAPER, 1, 700);
            if (!over.isEmpty()) { { float w = text(c, over, 960, 42, 21, MIST, 1, 700) / 2 + 20; arrow(c, 960 - w, 38, 1); arrow(c, 960 + w, 38, 1); } } if (!under.isEmpty()) { { float w = text(c, under, 960, level == 0 ? 1046 : 912, 21, MIST, 1, 700) / 2 + 20; arrow(c, 960 - w, level == 0 ? 1036 : 902, -1); arrow(c, 960 + w, level == 0 ? 1036 : 902, -1); } }
            // what the deck sees, to both sides
            if (level != 0 && live) { if (news != null) { float l = 84; if (shot != null) { RectF r = new RectF(84 * u, 640 * u, 268 * u, 744 * u); c.drawBitmap(shot, null, r, p); p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(1.5f * u); p.setColor(EDGE); c.drawRect(r, p); p.setStyle(Paint.Style.FILL); l = 286; } text(c, news.name, l, 668, 23, PAPER, 0, 560 - l); text(c, news.line, l, 698, 20, MIST, 0, 560 - l); text(c, news.why, l, 726, 20, FOG, 0, 560 - l); }
                float q = 666; for (String[] f : facts) { float w = text(c, f[1], 1836, q, 20, FOG, 2, 300); w += 10 + text(c, f[0], 1836 - w - 10, q, 24, PAPER, 2, 200); gem(c, 1836 - w - 18, q - 8, 5, Color.parseColor(f[2])); q += 32; } }
        }
        List<String[]> state() {
            List<String[]> o = new ArrayList<>(); try {
                ConnectivityManager cm = m.getSystemService(ConnectivityManager.class); NetworkCapabilities n = cm.getNetworkCapabilities(cm.getActiveNetwork()); boolean net = n != null && n.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED); if (n == null) o.add(new String[]{"!", "No network"}); else if (!net) o.add(new String[]{"!", "No internet"}); else if (n.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) { android.net.wifi.WifiInfo w = ((WifiManager) m.getApplicationContext().getSystemService(Context.WIFI_SERVICE)).getConnectionInfo(); o.add(new String[]{"wifi", w.getLinkSpeed() + " Mbps", "" + Math.max(1, Math.min(4, (w.getRssi() + 95) / 10))}); } else o.add(new String[]{"", "Online by cable"});
                if (n != null && n.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) o.add(new String[]{"", "VPN on"}); AudioManager am = m.getSystemService(AudioManager.class); float v = am.getStreamVolume(AudioManager.STREAM_MUSIC) / (float) Math.max(1, am.getStreamMaxVolume(AudioManager.STREAM_MUSIC)); o.add(new String[]{"part", am.isStreamMute(AudioManager.STREAM_MUSIC) ? "Muted" : "Sound " + Math.round(v * 100) + "%", "" + v});
                StatFs f = new StatFs(Environment.getDataDirectory().getPath()); float k = 1 - f.getAvailableBytes() / (float) f.getTotalBytes(); o.add(new String[]{k > .9 ? "!" : "part", f.getAvailableBytes() / 1000000000 + " GB free", "" + k});
            } catch (Exception e) { } return o;
        }
    }

    /** Checks the choice model; run on a computer: java -cp … astrid.screen.Check */
    static void demo() { assert fits("Call Me Bae", "bae call") && fits("The Office (US)", "office") && !fits("The Office", "ice"); if (!fits("Caf\u00e9 Nights", "caf\u00e9")) throw new AssertionError("search");
        double[] w = {1.2, 1.6, .3, .8, 2, .6, 1.4, .2}; double[] fresh = look(0, 1, 1, .5, .2, 30 * MIN), old = look(0, 2, 150, .5, .2, 30 * MIN), idea = look(9, 1, 0, 0, .2, 0); if (!(dot(w, fresh) > dot(w, old) && dot(w, old) > dot(w, idea))) throw new AssertionError("order");
        double[][] shown = {look(0, 1, 1, .5, 0, 50 * MIN), look(0, 2, 1, .5, .9, 50 * MIN), look(0, 3, 1, .5, 0, 20 * MIN)}; double before = dot(w, shown[2]) - dot(w, shown[0]); for (int i = 0; i < 60; i++) w = learn(w, shown, 2, .15); if (!(dot(w, shown[2]) > dot(w, shown[1]) && dot(w, shown[2]) - dot(w, shown[0]) > before)) throw new AssertionError("learning");
        if (!span(61 * MIN).equals("1 h 1 min") || !span(20000).equals("1 minute") || !ago(15).equals("2 weeks ago")) throw new AssertionError("words"); System.out.println("home ok");
    }
}
class Check { public static void main(String[] a) { Home.demo(); } }
