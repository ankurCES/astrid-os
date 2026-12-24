package astrid.screen;

import android.app.*;
import android.content.*;
import android.content.pm.*;
import android.graphics.*;
import android.hardware.usb.*;
import android.media.*;
import android.net.*;
import android.opengl.*;
import android.os.*;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.nio.*;
import java.util.*;

/** The projector's home screen, and in the same place what Astrid Deck sends: shown, bent to fit the wall, draws the test patterns for measuring it, and lends the projector's own camera while that runs. */
public class Main extends Activity implements GLSurfaceView.Renderer {
    static { System.loadLibrary("usbcam"); }
    native void stream(int fd, int endpoint, int packet); native int giveBack(int fd, int face);

    GLSurfaceView view; Home home; volatile boolean cast; volatile LocalSocket talk; volatile DataOutputStream out; LocalServerSocket door;
    public void onCreate(Bundle b) {
        super.onCreate(b);
        view = new GLSurfaceView(this); view.setEGLContextClientVersion(3); view.setRenderer(this); view.setRenderMode(GLSurfaceView.RENDERMODE_WHEN_DIRTY);
        home = new Home(this); FrameLayout f = new FrameLayout(this); f.addView(view); f.addView(home); setContentView(f); view.setVisibility(View.GONE); home.tidy();
        view.setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
        registerReceiver(new BroadcastReceiver() { public void onReceive(Context c, Intent i) { if (i.getBooleanExtra(UsbManager.EXTRA_PERMISSION_GRANTED, false)) camera(true); else say("The projector's camera was not allowed"); } }, new IntentFilter("astrid.USB"), Context.RECEIVER_NOT_EXPORTED);
        new Thread(this::serve).start();
    }
    BroadcastReceiver minute = new BroadcastReceiver() { public void onReceive(Context c, Intent i) { if (home.until > 0 && home.until < System.currentTimeMillis() + 3 * Home.MIN) home.build(); home.tell(); home.glass.invalidate(); } };
    protected void onStart() { super.onStart(); IntentFilter f = new IntentFilter(Intent.ACTION_TIME_TICK); f.addAction("android.media.VOLUME_CHANGED_ACTION"); f.addAction("android.net.conn.CONNECTIVITY_CHANGE"); registerReceiver(minute, f); facing = true; new Thread(() -> tell('Y', new byte[]{1})).start(); home.back(); }
    volatile boolean facing;
    protected void onStop() { super.onStop(); unregisterReceiver(minute); facing = false; if (cast) drop(); else new Thread(() -> tell('Y', new byte[]{0})).start(); }
    protected void onResume() { super.onResume(); view.onResume(); home.gl.onResume(); home.requestFocus(); if (home.diving) home.back(); } protected void onPause() { super.onPause(); view.onPause(); home.gl.onPause(); }
    protected void onNewIntent(Intent i) { super.onNewIntent(i); if (i.hasCategory(Intent.CATEGORY_HOME)) { if (cast) drop(); else home.home(); } } // the home button

    // --- the picture from the computer in place of the home screen, and back
    void show(boolean on) { runOnUiThread(() -> { cast = on; view.setVisibility(on ? View.VISIBLE : View.GONE); home.setVisibility(on ? View.GONE : View.VISIBLE); home.gl.setVisibility(on ? View.GONE : View.VISIBLE); int k = WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON; if (on) getWindow().addFlags(k); else { getWindow().clearFlags(k); home.requestFocus(); home.tell(); } }); }
    void ask(String page) { new Thread(() -> tell('W', page.getBytes())).start(); }
    void drop() { LocalSocket s = talk; new Thread(() -> { try { if (s != null) { s.shutdownInput(); s.shutdownOutput(); } } catch (IOException e) { } }).start(); }

    // --- the line to the computer: one letter, the length, the content
    void serve() {
        try { door = new LocalServerSocket("astrid"); } catch (IOException e) { return; }
        while (true) try (LocalSocket s = door.accept()) {
            int who = s.getPeerCredentials().getUid(); if (who != 2000 && who != 0) continue; // only through the debugging link, never another app here
            DataInputStream in = new DataInputStream(new BufferedInputStream(s.getInputStream(), 1 << 18)); out = new DataOutputStream(new BufferedOutputStream(s.getOutputStream(), 1 << 16)); talk = s; tell('R', new byte[0]); tell('Y', new byte[]{(byte) (facing ? 1 : 0)}); home.line();
            while (true) { int k = in.readByte(), n = in.readInt(); if (n < 0 || n > 8 << 20) break; byte[] d = new byte[n]; in.readFully(d); take((char) k, d); }
        } catch (Exception e) { } finally { out = null; talk = null; live = false; lift = 0; pattern = null; shut(); camera(false); if (cast) show(false); home.line(); }
    }
    synchronized void tell(char k, byte[] d) { DataOutputStream o = out; if (o != null) try { o.writeByte(k); o.writeInt(d.length); o.write(d); o.flush(); } catch (IOException e) { } }
    void say(String s) { tell('E', s.getBytes()); }
    void take(char k, byte[] d) throws Exception {
        if (k == 'V') feed(d);
        else if (k == 'O') show(true);
        else if (k == 'N') home.intel(d);
        else if (k == 'Q') { int n = d[0] & 255; home.intel(new String(d, 1, n, "UTF-8"), Arrays.copyOfRange(d, 1 + n, d.length)); }
        else if (k == 'P') { pattern = d.length == 0 ? null : d; drawn = 0; view.requestRender(); }
        else if (k == 'M') { ByteBuffer b = ByteBuffer.wrap(d).order(ByteOrder.LITTLE_ENDIAN); int c = b.getShort(), r = b.getShort(); float[] m = new float[c * r * 5]; b.asFloatBuffer().get(m); mesh(c, r, m); view.requestRender(); }
        else if (k == 'C') { boolean on = d[0] == 1; runOnUiThread(() -> camera(on)); }
        else if (k == 'G') new Thread(this::lend).start();
        else if (k == 'S') { live = d.length == 8; if (live) { ShortBuffer b = ByteBuffer.wrap(d).asShortBuffer(); area = new Rect(b.get(), b.get(), b.get(), b.get()); } if (live) { taken = gone = 0; for (int i = 0; i < 3; i++) new Thread(this::flow).start(); } }
        else if (k == 'L') { lift = (d[0] & 255) / 255f; view.requestRender(); }
    }
    public boolean dispatchKeyEvent(KeyEvent e) {
        int c = e.getKeyCode(); boolean ours = c >= KeyEvent.KEYCODE_DPAD_UP && c <= KeyEvent.KEYCODE_DPAD_CENTER || c == KeyEvent.KEYCODE_ENTER || c == KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE || c == KeyEvent.KEYCODE_MENU;
        if (cast && c == KeyEvent.KEYCODE_BACK) { if (e.getAction() == KeyEvent.ACTION_UP) drop(); return true; }
        if (!cast || out == null || !ours) return super.dispatchKeyEvent(e);
        if (e.getAction() == KeyEvent.ACTION_DOWN) new Thread(() -> tell('K', String.valueOf(c).getBytes())).start(); return true;
    }

    // --- the moving picture
    MediaCodec codec; Surface face; SurfaceTexture st; volatile boolean fresh; boolean seen;
    synchronized MediaCodec open() throws Exception {
        if (codec != null) return codec;
        MediaFormat f = MediaFormat.createVideoFormat("video/avc", 1920, 1080); f.setInteger(MediaFormat.KEY_MAX_INPUT_SIZE, 4 << 20); f.setInteger(MediaFormat.KEY_PRIORITY, 0); f.setInteger(MediaFormat.KEY_LOW_LATENCY, 1);
        MediaCodec c = MediaCodec.createDecoderByType("video/avc"); c.configure(f, face, null, 0); c.start(); codec = c;
        new Thread(() -> { MediaCodec.BufferInfo i = new MediaCodec.BufferInfo(); try { while (codec == c) { int n = c.dequeueOutputBuffer(i, 20000); if (n >= 0) c.releaseOutputBuffer(n, true); } } catch (IllegalStateException e) { } }).start(); return c;
    }
    void feed(byte[] d) throws Exception { MediaCodec c = open(); int n = c.dequeueInputBuffer(500000); if (n < 0) return; ByteBuffer b = c.getInputBuffer(n); b.put(d); c.queueInputBuffer(n, 0, d.length, System.nanoTime() / 1000, 0); }
    synchronized void shut() { MediaCodec c = codec; codec = null; seen = false; if (c != null) try { c.stop(); c.release(); } catch (Exception e) { } }

    // --- drawing
    int W, H, film, test, tex, cols, rows; FloatBuffer net; ShortBuffer order; volatile boolean bent; volatile byte[] pattern; volatile int drawn; final float[] turn = new float[16];
    static final String HEAD = "#version 300 es\n";
    synchronized void mesh(int c, int r, float[] m) {
        FloatBuffer v = ByteBuffer.allocateDirect(c * r * 28).order(ByteOrder.nativeOrder()).asFloatBuffer(); ShortBuffer o = ByteBuffer.allocateDirect((c - 1) * (r - 1) * 12).order(ByteOrder.nativeOrder()).asShortBuffer();
        for (int y = 0, i = 0; y < r; y++) for (int x = 0; x < c; x++, i += 5) { v.put(2f * x / (c - 1) - 1).put(1 - 2f * y / (r - 1)); v.put(m, i, 5); }
        for (int y = 0; y < r - 1; y++) for (int x = 0; x < c - 1; x++) { int a = y * c + x; o.put((short) a).put((short) (a + 1)).put((short) (a + c)).put((short) (a + 1)).put((short) (a + c + 1)).put((short) (a + c)); }
        v.position(0); o.position(0); net = v; order = o; cols = c; rows = r;
    }
    int program(String v, String f) { int p = GLES30.glCreateProgram(); int[] k = {GLES30.GL_VERTEX_SHADER, GLES30.GL_FRAGMENT_SHADER}; String[] t = {v, f}; for (int i = 0; i < 2; i++) { int s = GLES30.glCreateShader(k[i]); GLES30.glShaderSource(s, HEAD + t[i]); GLES30.glCompileShader(s); int[] ok = {0}; GLES30.glGetShaderiv(s, GLES30.GL_COMPILE_STATUS, ok, 0); if (ok[0] == 0) throw new RuntimeException(GLES30.glGetShaderInfoLog(s)); GLES30.glAttachShader(p, s); } GLES30.glLinkProgram(p); return p; }
    public void onSurfaceCreated(javax.microedition.khronos.opengles.GL10 g, javax.microedition.khronos.egl.EGLConfig c) {
        film = program("layout(location=0) in vec2 p; layout(location=1) in vec2 t; layout(location=2) in vec3 g; out vec2 uv; out vec3 k; void main(){ uv=t; k=g; gl_Position=vec4(p,0,1); }",
            "#extension GL_OES_EGL_image_external_essl3 : require\nprecision highp float; uniform samplerExternalOES s; uniform mat4 m; uniform float l; in vec2 uv; in vec3 k; out vec4 o; void main(){ vec2 e=smoothstep(vec2(0),fwidth(uv)*1.5+1e-6,min(uv,1.-uv)+1e-5); vec3 c=texture(s,(m*vec4(clamp(uv.x,0.,1.),1.-clamp(uv.y,0.,1.),0,1)).xy).rgb; o=vec4(mix(c,vec3(1),l)*k*e.x*e.y,1); }");
        // stripes in Gray code, eight pixels wide at the finest: p = which way, which digit, turned over or not, height of the screen
        test = program("layout(location=0) in vec2 p; void main(){ gl_Position=vec4(p,0,1); }", "precision highp float; precision highp int; uniform ivec4 p; out vec4 o; void main(){ int a=p.x==1?int(gl_FragCoord.x):p.w-1-int(gl_FragCoord.y); a/=8; a^=a>>1; int v=p.x==0?p.y:(a>>p.y)&1; if(p.z==1) v=1-v; o=vec4(vec3(v),1); }");
        int[] t = {0}; GLES30.glGenTextures(1, t, 0); tex = t[0]; GLES30.glBindTexture(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, tex); GLES30.glTexParameteri(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, GLES30.GL_TEXTURE_MIN_FILTER, GLES30.GL_LINEAR); GLES30.glTexParameteri(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, GLES30.GL_TEXTURE_MAG_FILTER, GLES30.GL_LINEAR);
        st = new SurfaceTexture(tex); st.setOnFrameAvailableListener(q -> { fresh = true; view.requestRender(); }); face = new Surface(st); if (net == null) mesh(2, 2, new float[]{0, 0, 1, 1, 1, 1, 0, 1, 1, 1, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1});
    }
    public void onSurfaceChanged(javax.microedition.khronos.opengles.GL10 g, int w, int h) { W = w; H = h; GLES30.glViewport(0, 0, w, h); tell('I', (w + "x" + h).getBytes()); }
    public synchronized void onDrawFrame(javax.microedition.khronos.opengles.GL10 g) {
        if (fresh) { fresh = false; st.updateTexImage(); st.getTransformMatrix(turn); seen = true; }
        GLES30.glClearColor(0, 0, 0, 1); GLES30.glClear(GLES30.GL_COLOR_BUFFER_BIT); byte[] p = pattern;
        if (p != null) {
            GLES30.glUseProgram(test); GLES30.glUniform4i(GLES30.glGetUniformLocation(test, "p"), p[0], p[1], p[2], H); FloatBuffer q = ByteBuffer.allocateDirect(32).order(ByteOrder.nativeOrder()).asFloatBuffer(); q.put(new float[]{-1, -1, 1, -1, -1, 1, 1, 1}).position(0); GLES30.glEnableVertexAttribArray(0); GLES30.glDisableVertexAttribArray(1); GLES30.glDisableVertexAttribArray(2); GLES30.glVertexAttribPointer(0, 2, GLES30.GL_FLOAT, false, 8, q); GLES30.glDrawArrays(GLES30.GL_TRIANGLE_STRIP, 0, 4);
            if (++drawn < 3) view.requestRender(); else if (drawn == 3) tell('A', p); return; // answered once it has really been on the wall
        }
        if (!seen || out == null) return;
        GLES30.glUseProgram(film); GLES30.glUniformMatrix4fv(GLES30.glGetUniformLocation(film, "m"), 1, false, turn, 0); GLES30.glUniform1f(GLES30.glGetUniformLocation(film, "l"), lift); int[] at = {0, 2, 4}, n = {2, 2, 3}; for (int i = 0; i < 3; i++) { net.position(at[i]); GLES30.glEnableVertexAttribArray(i); GLES30.glVertexAttribPointer(i, n[i], GLES30.GL_FLOAT, false, 28, net); } GLES30.glDrawElements(GLES30.GL_TRIANGLES, (cols - 1) * (rows - 1) * 6, GLES30.GL_UNSIGNED_SHORT, order);
    }

    // --- the projector's own camera: an ordinary USB camera, opened only after its owner said yes on the wall, and given back afterwards
    UsbDeviceConnection line; UsbInterface eye, brain; volatile boolean run; byte[] last; int count, wide, high, kind; Thread reader;
    void camera(boolean on) {
        if (!on) { shutEye(); return; }
        if (run) { say("camera ready"); return; }
        if (checkSelfPermission(android.Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) { say("Allow the camera on the wall, with the remote"); requestPermissions(new String[]{android.Manifest.permission.CAMERA}, 1); return; }
        UsbManager m = (UsbManager) getSystemService(USB_SERVICE); UsbDevice d = null; for (UsbDevice q : m.getDeviceList().values()) for (int i = 0; i < q.getInterfaceCount(); i++) if (q.getInterface(i).getInterfaceClass() == 14) d = q;
        if (d == null) { say("This projector does not show its camera to apps"); return; }
        if (!m.hasPermission(d)) { say("Allow the USB camera on the wall, with the remote"); m.requestPermission(d, PendingIntent.getBroadcast(this, 0, new Intent("astrid.USB").setPackage(getPackageName()), PendingIntent.FLAG_MUTABLE)); return; }
        try { start(m, d); } catch (Exception e) { shutEye(); say("The camera did not start: " + e.getMessage()); }
    }
    public void onRequestPermissionsResult(int r, String[] p, int[] g) { if (g.length > 0 && g[0] == PackageManager.PERMISSION_GRANTED) camera(true); else say("The projector's camera was not allowed"); }
    static int u16(byte[] b, int i) { return b[i] & 255 | (b[i + 1] & 255) << 8; } static int u32(byte[] b, int i) { return u16(b, i) | u16(b, i + 2) << 16; }
    void start(UsbManager m, UsbDevice d) throws Exception {
        line = m.openDevice(d); if (line == null) throw new Exception("it could not be opened"); byte[] r = line.getRawDescriptors(); int sub = 0, form = 0, f = 0, fi = 0, step = 333333, uvc = 0x100, best = -1; StringBuilder all = new StringBuilder("camera offers");
        for (int i = 0; i + 2 < r.length && r[i] > 0; i += r[i] & 255) { int type = r[i + 1] & 255, s = r[i + 2];
            if (type == 4) sub = r[i + 5] == 14 ? r[i + 6] : 0; if (type != 0x24) continue;
            if (sub == 1 && s == 1) uvc = u16(r, i + 3); if (sub != 2) continue; if (s == 4 || s == 6) form = r[i + 3];
            if (s == 5 || s == 7) { int w = u16(r, i + 5), h = u16(r, i + 7), score = (w <= 1920 ? w : 1) + (s == 7 ? 4000 : 0) - (w > 1280 ? 1000 : 0); all.append(s == 7 ? " jpeg " : " raw ").append(w).append('x').append(h); if (score > best) { best = score; f = form; fi = r[i + 3]; wide = w; high = h; kind = s; step = u32(r, i + 21); } } }
        say(all.toString()); if (best < 0) throw new Exception("no picture format is known");
        for (int i = 0; i < d.getInterfaceCount(); i++) { UsbInterface q = d.getInterface(i); if (q.getInterfaceClass() != 14) continue; if (q.getInterfaceSubclass() == 1) brain = q; else if (q.getAlternateSetting() == 0) eye = q; }
        if (!line.claimInterface(brain, true) || !line.claimInterface(eye, true)) throw new Exception("the projector is using it right now"); line.setInterface(eye);
        int n = uvc >= 0x110 ? 34 : 26, v = eye.getId(); byte[] p = new byte[n]; p[0] = 1; p[2] = (byte) f; p[3] = (byte) fi; for (int i = 0; i < 4; i++) p[4 + i] = (byte) (step >> 8 * i);
        if (line.controlTransfer(0x21, 1, 0x100, v, p, n, 1000) < 0 || line.controlTransfer(0xA1, 0x81, 0x100, v, p, n, 1000) < 0 || line.controlTransfer(0x21, 1, 0x200, v, p, n, 1000) < 0) throw new Exception("it did not agree on a format");
        int need = u32(p, 22), size = 1 << 30; UsbInterface pick = null; int most = 0; UsbInterface top = null; for (int i = 0; i < d.getInterfaceCount(); i++) { UsbInterface q = d.getInterface(i); if (q.getId() != v || q.getEndpointCount() == 0) continue; int e = q.getEndpoint(0).getMaxPacketSize(), z = (e & 0x7ff) * (1 + (e >> 11 & 3)); if (z >= need && z < size) { size = z; pick = q; } if (z > most) { most = z; top = q; } }
        if (pick == null) { pick = top; size = most; } if (pick == null || !line.setInterface(pick)) throw new Exception("no room on the USB line"); int fd = line.getFileDescriptor(), e = pick.getEndpoint(0).getAddress(), z = size; run = true; count = 0; size_ = z; need_ = need; reader = new Thread(() -> stream(fd, e, z)); reader.start(); say("camera ready");
    }
    void frame(byte[] d) { synchronized (turn) { last = d; count++; turn.notifyAll(); } }
    void tale(int out, int why, int turns, int full, int wrong, int last, int sent) { say("camera offers: under way " + out + ", refused " + why + ", turns " + turns + ", with data " + full + ", failed " + wrong + " (" + last + "), pictures " + sent + ", packet " + size_ + ", needs " + need_); }
    int size_, need_;
    volatile boolean live; Rect area; volatile float lift;
    int taken, gone;
    void flow() { // every picture while hands are watched for, three at a time; on a slow network some are left out, never queued
        ByteArrayOutputStream packed = new ByteArrayOutputStream(1 << 16); int n;
        while (live && out != null) { byte[] d; synchronized (turn) { try { while (live && run && count == taken) turn.wait(200); } catch (InterruptedException e) { } if (count == taken) { if (!run) SystemClock.sleep(100); continue; } n = taken = count; d = last; }
            if (kind == 7) try { // only the wall, and small: the network carries the picture for the wall at the same time
                BitmapRegionDecoder r = BitmapRegionDecoder.newInstance(d, 0, d.length); Bitmap b = r.decodeRegion(area, pale); r.recycle(); packed.reset(); b.compress(Bitmap.CompressFormat.JPEG, 60, packed); b.recycle(); d = packed.toByteArray();
            } catch (Exception e) { continue; } // a damaged one: the next comes at once
            synchronized (this) { if (n > gone) { gone = n; tell('H', d); } } }
    }
    final BitmapFactory.Options pale = new BitmapFactory.Options(); { pale.inPreferredConfig = Bitmap.Config.RGB_565; }
    void lend() { // a picture that began after now
        byte[] d = null; synchronized (turn) { int want = count + 2; long end = SystemClock.elapsedRealtime() + 2500; try { while (run && count < want && SystemClock.elapsedRealtime() < end) turn.wait(100); } catch (InterruptedException e) { } if (count >= want) d = last; }
        if (d == null) { say("The camera sends no pictures"); return; } byte[] o = ByteBuffer.allocate(d.length + 5).put((byte) kind).putShort((short) wide).putShort((short) high).put(d).array(); tell('J', o);
    }
    synchronized void shutEye() { run = false; if (reader != null) try { reader.join(1500); } catch (InterruptedException e) { } reader = null; if (line != null) { int fd = line.getFileDescriptor(); if (eye != null) { line.setInterface(eye); line.releaseInterface(eye); } if (brain != null) { line.releaseInterface(brain); say("camera back " + giveBack(fd, brain.getId())); } line.close(); } line = null; eye = brain = null; }
}
