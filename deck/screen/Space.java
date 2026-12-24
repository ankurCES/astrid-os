package astrid.screen;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.opengl.*;
import java.nio.*;
import java.util.*;

/** The room the home screen is: a planet's edge that is the evening, panes of light standing in depth, and a console of hexagons at your hands. */
class Space implements GLSurfaceView.Renderer {
    static final float RAD = (float) Math.PI / 180, TAN = (float) Math.tan(25 * RAD); // looks 50 degrees high
    static final float[] X = {0, 3.2f, 5.8f, 7.9f, 9.8f, 12}, Z = {4.3f, 6.3f, 7.9f, 9.8f, 12.5f, 16}, A = {0, 20, 32, 38, 42, 44}; // where the panes stand, by how far they are from the chosen one
    final Home h; Space(Home h) { this.h = h; }

    /** A picture on the graphics chip. */
    static class Pic { final String at; volatile Bitmap in; volatile boolean asked, big; int tex, w = 16, h = 9; float ready; long used; Pic(String at) { this.at = at; } }
    final Map<String, Pic> pics = Collections.synchronizedMap(new HashMap<>()), words = new HashMap<>(); final int[] half = {0, 0}; int W = 1920, H = 1080, copy, sky, pane, hex, flat, quad, prism, dots; float turn, high, board, dive, reach, dial, alive, time; long last; final float[] P = new float[16], V = new float[16], M = new float[16], T = new float[16], tint = {.1f, .11f, .14f};
    static float to(float a, float b, float dt, float k) { return Math.abs(b - a) < .0004f ? b : a + (b - a) * (1 - (float) Math.exp(-dt * k)); }
    static float at(float[] t, float d) { int i = Math.min((int) d, t.length - 2); return t[i] + (t[i + 1] - t[i]) * Math.min(d - i, 1); }
    static float clip(float v) { return Math.max(0, Math.min(1, v)); }

    static int program(String v, String f) { int p = GLES30.glCreateProgram(); int[] k = {GLES30.GL_VERTEX_SHADER, GLES30.GL_FRAGMENT_SHADER}; String[] t = {v, f}; for (int i = 0; i < 2; i++) { int s = GLES30.glCreateShader(k[i]); GLES30.glShaderSource(s, "#version 300 es\nprecision highp float; precision highp int;\n" + t[i]); GLES30.glCompileShader(s); int[] ok = {0}; GLES30.glGetShaderiv(s, GLES30.GL_COMPILE_STATUS, ok, 0); if (ok[0] == 0) android.util.Log.e("astrid", "shader: " + GLES30.glGetShaderInfoLog(s)); GLES30.glAttachShader(p, s); } GLES30.glLinkProgram(p); return p; }
    static int buffer(float[] d) { int[] b = {0}; GLES30.glGenBuffers(1, b, 0); GLES30.glBindBuffer(GLES30.GL_ARRAY_BUFFER, b[0]); FloatBuffer f = ByteBuffer.allocateDirect(d.length * 4).order(ByteOrder.nativeOrder()).asFloatBuffer(); f.put(d).position(0); GLES30.glBufferData(GLES30.GL_ARRAY_BUFFER, d.length * 4, f, GLES30.GL_STATIC_DRAW); return b[0]; }
    int u(int p, String n) { int k = p * 128 + n.charAt(0); Integer v = spots.get(k); if (v == null) spots.put(k, v = GLES30.glGetUniformLocation(p, n)); return v; } // one letter each
    final android.util.SparseArray<Integer> spots = new android.util.SparseArray<>();

    public void onSurfaceCreated(javax.microedition.khronos.opengles.GL10 g, javax.microedition.khronos.egl.EGLConfig c) {
        for (Pic p : pics.values()) { p.tex = 0; p.asked = false; p.ready = 0; } words.clear(); spots.clear(); half[0] = half[1] = 0;
        sky = program("layout(location=0) in vec2 p; out vec2 q; void main(){ q=p; gl_Position=vec4(p,1,1); }", "in vec2 q; out vec4 o; uniform vec4 a; uniform vec4 b; uniform vec3 t; // a: aspect, tan, pitch, height over the ground; b: turn, time, brightness, glow\n"
            + "float r1(vec2 p){ p=fract(p*vec2(123.34,456.21)); p+=dot(p,p+45.32); return fract(p.x*p.y); }\n"
            + "float hx(vec2 p, out vec2 id){ vec2 s=vec2(1,1.7320508), h=s*.5, a=mod(p,s)-h, b=mod(p-h,s)-h, g=dot(a,a)<dot(b,b)?a:b; id=floor((p-g)/h+.5); g=abs(g); return .5-max(dot(g,normalize(s)),g.x); }\n"
            + "void main(){ vec3 d=normalize(vec3(q.x*a.y*a.x,q.y*a.y,-1)); float s=sin(a.z),c=cos(a.z); d=vec3(d.x,d.y*c-d.z*s,d.z*c+d.y*s); float R=1.+a.w,b0=R*d.y,k=R*R-b0*b0; vec3 col=vec3(0); float alt=b0<0.?sqrt(k)-1.:R-1.+b0*b0*3.;\n"
            + " vec2 w=q*vec2(a.x,1); float hero=exp(-dot(w-vec2(0,.3),w-vec2(0,.3))*1.1); col+=t*hero*b.w;\n"
            + " if(alt>0.){ vec2 p=vec2(atan(d.x,-d.z)+b.x*.45,d.y)*26.; for(int i=0;i<1;i++){ vec2 id=floor(p),f=fract(p)-.5; float n=r1(id+float(i)*17.); if(n>.72){ vec2 e=f-(vec2(r1(id+3.1),r1(id+7.7))-.5)*.7; float m=(n-.72)*3.; col+=vec3(.75,.82,1)*m*(.7+.3*sin(b.y*.8+n*90.))*smoothstep(.055,.0,length(e)); } p=p*1.9+11.; }\n"
            + "  float g=exp(-alt*150.),g2=exp(-alt*34.); col+=(vec3(.50,.56,.70)+t*.8)*g*.75+(vec3(.16,.19,.27)+t*.45)*g2*.55; }\n"
            + " else { float z=-b0-sqrt(max(b0*b0-(R*R-1.),0.)); vec3 n=vec3(0,R,0)+z*d; float sn=sin(b.x*.12+b.y*.0022),cs=cos(b.x*.12+b.y*.0022); vec2 p=vec2(n.x*cs-n.z*sn,n.x*sn+n.z*cs)*95.; float face=-dot(d,n),fade=smoothstep(.015,.16,face); vec2 id; float e=hx(p,id),fw=fwidth(e)*1.2+.0001; float line=(1.-smoothstep(.0,.012+fw,e))*min(1.,.03/fw);\n"
            + "  float town=r1(floor(id*.18)+2.)*.6+r1(floor(id*.07)+5.)*.6,lit=step(1.18-town*.62,r1(id)); vec3 lamp=r1(id+9.)>.8?vec3(.85,.71,.42):vec3(.55,.66,.86); col=vec3(.006,.007,.010)+vec3(.20,.23,.30)*line*fade*.55+lamp*lit*smoothstep(.06,.34,e)*fade*(.20+.16*r1(id+4.))+(vec3(.20,.23,.31)+t*.7)*pow(1.-clamp(face*3.2,0.,1.),5.)*.55; }\n"
            + " o=vec4(col*b.z,1); }");
        pane = program("layout(location=0) in vec2 p; uniform mat4 m; out vec2 uv; void main(){ uv=vec2(p.x*.5+.5,.5-p.y*.5); gl_Position=m*vec4(p,0,1); }", "in vec2 uv; out vec4 o; uniform sampler2D s; uniform vec4 a; uniform vec4 b; uniform vec4 c; // a: what, brightness, how far built up, watched; b: part of the picture; c: colour\n"
            + "void main(){ int k=int(a.x); if(k==2){ float v=texture(s,uv).a; o=vec4(c.rgb*v*c.a,v*c.a); return; } vec2 t=b.xy+uv*b.zw;\n"
            + " if(k==1){ vec2 e=uv*2.-1.; float f=pow(max(0.,1.-dot(e,e)),1.6); o=vec4(textureLod(s,t,5.2).rgb*f*a.y,0); return; }\n"
            + " vec3 p; if(k==3){ float w=sin(uv.x*9.+c.w)*.10+sin(uv.x*23.-c.w*1.7)*.05; float l=abs(uv.y-.5-w*c.x); p=vec3(.035,.04,.052)+vec3(.55,.66,.86)*(.0035/(l+.004))*(.35+.65*c.x)+vec3(.05,.06,.08)*step(.5,fract(uv.y*60.)); } else p=mix(vec3(.05,.055,.07),texture(s,t).rgb,smoothstep(0.,.12,a.z-(1.-uv.y)*.9));\n"
            + " float edge=smoothstep(0.,.12,abs(a.z-(1.-uv.y)*.9-.02)); p+=vec3(.5,.6,.8)*(1.-edge)*step(.001,a.z)*step(a.z,.999)*.8; vec2 px=fwidth(uv); vec2 q=min(uv,1.-uv)/px; p+=vec3(.55,.6,.7)*(1.-smoothstep(1.,2.5,min(q.x,q.y)))*.5; if(a.w>0.&&uv.y>.972) p=uv.x<a.w?vec3(.85,.71,.42):vec3(.03); p+=.05*(1.-uv.y)*(1.-uv.y); float v=clamp(a.y*1.4,0.,1.); o=vec4(p*a.y,v); }");
        hex = program("layout(location=0) in vec3 p; layout(location=1) in vec3 n; layout(location=2) in vec3 e; uniform mat4 m; out vec3 k; out vec3 f; out float z; void main(){ k=e; f=n; z=p.z; gl_Position=m*vec4(p,1); }", "in vec3 k; in vec3 f; in float z; out vec4 o; uniform sampler2D s; uniform vec4 a; uniform vec4 c; // a: has an icon, brightness, chosen; c: colour\n"
            + "void main(){ vec3 p; if(f.z>.5){ p=a.x>.5?texture(s,k.xy).rgb:c.rgb*(.35+.4*c.a); float w=fwidth(k.z); float rim=1.-smoothstep(.0,.035+w,k.z-.012); p=mix(p,mix(vec3(.36,.39,.46),vec3(1),a.z),rim); } else { float l=.35+.65*max(0.,dot(normalize(f.xy),normalize(vec2(.4,-1)))); p=(a.x>.5?vec3(.10,.11,.14):c.rgb*.42)*l*(1.+z*.75)+mix(vec3(.10,.11,.14),vec3(.85,.71,.42),a.z)*smoothstep(-.35,0.,z)*(.25+.75*a.z); } o=vec4(p*a.y,1); }");
        copy = program("layout(location=0) in vec2 p; out vec2 t; void main(){ t=p*.5+.5; gl_Position=vec4(p,0,1); }", "in vec2 t; out vec4 o; uniform sampler2D s; void main(){ vec2 q=fract(gl_FragCoord.xy*vec2(.06711056,.00583715)); o=vec4(texture(s,t).rgb+(fract(52.9829189*(q.x+q.y))-.5)/255.,1); }");
        flat = program("layout(location=0) in vec2 p; layout(location=1) in vec4 c; out vec4 k; void main(){ k=c; gl_Position=vec4(p,0,1); }", "in vec4 k; out vec4 o; void main(){ o=vec4(k.rgb*k.a,k.a); }");
        quad = buffer(new float[]{-1, -1, 1, -1, -1, 1, 1, 1}); float[] v = new float[6 * 9 * 9]; int n = 0; for (int i = 0; i < 6; i++) { float a = i * 60 * RAD, b = a + 60 * RAD, m = a + 30 * RAD, x = (float) Math.cos(a), y = (float) Math.sin(a), s = (float) Math.cos(b), t = (float) Math.sin(b), q = (float) Math.cos(m), r = (float) Math.sin(m);
            for (float[] k : new float[][]{{0, 0, 0, 0, 0, 1, .5f, .5f, 1}, {x, y, 0, 0, 0, 1, .5f + x / 2, .5f - y / 2, 0}, {s, t, 0, 0, 0, 1, .5f + s / 2, .5f - t / 2, 0}, {x, y, 0, q, r, 0, 0, 0, 0}, {x, y, -1, q, r, 0, 0, 0, 0}, {s, t, 0, q, r, 0, 0, 0, 0}, {s, t, 0, q, r, 0, 0, 0, 0}, {x, y, -1, q, r, 0, 0, 0, 0}, {s, t, -1, q, r, 0, 0, 0, 0}}) for (float z : k) v[n++] = z; }
        prism = buffer(v); int[] b = {0}; GLES30.glGenBuffers(1, b, 0); dots = b[0]; last = 0;
    }
    public void onSurfaceChanged(javax.microedition.khronos.opengles.GL10 g, int w, int hh) { W = w; H = hh; GLES30.glViewport(0, 0, w, hh);
        if (half[1] == 0) { GLES30.glGenFramebuffers(1, half, 0); GLES30.glGenTextures(1, half, 1); } GLES30.glBindTexture(GLES30.GL_TEXTURE_2D, half[1]); GLES30.glTexImage2D(GLES30.GL_TEXTURE_2D, 0, GLES30.GL_RGB10_A2, w / 2, hh / 2, 0, GLES30.GL_RGBA, GLES30.GL_UNSIGNED_INT_2_10_10_10_REV, null); for (int[] k : new int[][]{{GLES30.GL_TEXTURE_MIN_FILTER, GLES30.GL_LINEAR}, {GLES30.GL_TEXTURE_MAG_FILTER, GLES30.GL_LINEAR}, {GLES30.GL_TEXTURE_WRAP_S, GLES30.GL_CLAMP_TO_EDGE}, {GLES30.GL_TEXTURE_WRAP_T, GLES30.GL_CLAMP_TO_EDGE}}) GLES30.glTexParameteri(GLES30.GL_TEXTURE_2D, k[0], k[1]);
        GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, half[0]); GLES30.glFramebufferTexture2D(GLES30.GL_FRAMEBUFFER, GLES30.GL_COLOR_ATTACHMENT0, GLES30.GL_TEXTURE_2D, half[1], 0); if (GLES30.glCheckFramebufferStatus(GLES30.GL_FRAMEBUFFER) != GLES30.GL_FRAMEBUFFER_COMPLETE) android.util.Log.e("astrid", "no half size picture"); GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, 0); Matrix.perspectiveM(P, 0, 50, w / (float) hh, .1f, 60); }

    // --- pictures
    Pic pic(String at) { Pic p = pics.get(at); if (p == null) pics.put(at, p = new Pic(at)); return p; }
    /** Ready to be drawn? Asks for it if not; at most one new one goes to the chip per picture on the wall. */
    boolean have(Pic p, boolean big) {
        p.used = last; if (!p.asked || big && !p.big) { p.asked = true; p.big |= big; h.picture(p, big ? 1000 : 420); } Bitmap b = p.in; if (b != null && room > 0) { room--; p.in = null; p.w = b.getWidth(); p.h = b.getHeight(); p.tex = load(b, p.tex); } return p.tex != 0;
    }
    int room; static int load(Bitmap b, int old) { int[] t = {old}; if (old == 0) GLES30.glGenTextures(1, t, 0); GLES30.glBindTexture(GLES30.GL_TEXTURE_2D, t[0]); GLES30.glPixelStorei(GLES30.GL_UNPACK_ALIGNMENT, b.getConfig() == Bitmap.Config.RGB_565 && b.getRowBytes() == b.getWidth() * 2 ? 2 : 4); GLUtils.texImage2D(GLES30.GL_TEXTURE_2D, 0, b, 0); GLES30.glGenerateMipmap(GLES30.GL_TEXTURE_2D); GLES30.glTexParameteri(GLES30.GL_TEXTURE_2D, GLES30.GL_TEXTURE_MIN_FILTER, GLES30.GL_LINEAR_MIPMAP_LINEAR); GLES30.glTexParameteri(GLES30.GL_TEXTURE_2D, GLES30.GL_TEXTURE_WRAP_S, GLES30.GL_CLAMP_TO_EDGE); GLES30.glTexParameteri(GLES30.GL_TEXTURE_2D, GLES30.GL_TEXTURE_WRAP_T, GLES30.GL_CLAMP_TO_EDGE); return t[0]; }
    void forget() { int n = 0; for (Pic p : pics.values()) if (p.tex != 0) n++; if (n < 60) return; for (Pic p : pics.values()) if (p.tex != 0 && last - p.used > 4e9) { GLES30.glDeleteTextures(1, new int[]{p.tex}, 0); p.tex = 0; p.asked = p.big = false; p.ready = 0; } }

    // --- drawing
    void bind(int buf, int... n) { GLES30.glBindBuffer(GLES30.GL_ARRAY_BUFFER, buf); int all = 0, at = 0; for (int k : n) all += k; for (int i = 0; i < 3; i++) if (i < n.length) { GLES30.glEnableVertexAttribArray(i); GLES30.glVertexAttribPointer(i, n[i], GLES30.GL_FLOAT, false, all * 4, at * 4); at += n[i]; } else GLES30.glDisableVertexAttribArray(i); }
    void pane(float[] m, int what, Pic p, float bright, float built, float seen, float r, float g, float b, float a) {
        GLES30.glUseProgram(pane); bind(quad, 2); GLES30.glUniformMatrix4fv(u(pane, "m"), 1, false, m, 0); GLES30.glUniform4f(u(pane, "a"), what, bright, built, seen); float k = p == null ? 1 : p.w / (float) p.h / (16 / 9f), w = k > 1 ? 1 / k : 1, t = k < 1 ? k : 1; GLES30.glUniform4f(u(pane, "b"), (1 - w) / 2, (1 - t) / 3, w, t); GLES30.glUniform4f(u(pane, "c"), r, g, b, a); if (p != null) GLES30.glBindTexture(GLES30.GL_TEXTURE_2D, p.tex); GLES30.glDrawArrays(GLES30.GL_TRIANGLE_STRIP, 0, 4);
    }
    float[] stand(float x, float y, float z, float yaw, float w, float t, boolean eye) { Matrix.setIdentityM(M, 0); Matrix.translateM(M, 0, x, y, z); if (yaw != 0) Matrix.rotateM(M, 0, yaw, 0, 1, 0); Matrix.scaleM(M, 0, w / 2, t / 2, 1); float[] r = new float[16]; if (eye) { Matrix.multiplyMM(T, 0, V, 0, M, 0); Matrix.multiplyMM(r, 0, P, 0, T, 0); } else Matrix.multiplyMM(r, 0, P, 0, M, 0); return r; }
    final float[] ink = new float[6 * 4000]; int wet; float cr, cg, cb, ca;
    void color(int c, float a) { cr = Color.red(c) / 255f; cg = Color.green(c) / 255f; cb = Color.blue(c) / 255f; ca = a; }
    void dot(float x, float y) { if (wet + 6 > ink.length) return; ink[wet++] = x; ink[wet++] = y; ink[wet++] = cr; ink[wet++] = cg; ink[wet++] = cb; ink[wet++] = ca; }
    /** A line between two places of the picture, as wide as said in pixels of a 1080 line picture. */
    void line(float ax, float ay, float bx, float by, float wide) { float dx = (bx - ax) * W, dy = (by - ay) * H, l = (float) Math.hypot(dx, dy); if (l < .001f) return; float k = wide * H / 1080f, nx = -dy / l * k / W, ny = dx / l * k / H; dot(ax + nx, ay + ny); dot(ax - nx, ay - ny); dot(bx + nx, by + ny); dot(bx + nx, by + ny); dot(ax - nx, ay - ny); dot(bx - nx, by - ny); }
    void spill() { if (wet == 0) return; GLES30.glUseProgram(flat); GLES30.glBindBuffer(GLES30.GL_ARRAY_BUFFER, dots); FloatBuffer f = ByteBuffer.allocateDirect(wet * 4).order(ByteOrder.nativeOrder()).asFloatBuffer(); f.put(ink, 0, wet).position(0); GLES30.glBufferData(GLES30.GL_ARRAY_BUFFER, wet * 4, f, GLES30.GL_STREAM_DRAW); bind(dots, 2, 4); GLES30.glDrawArrays(GLES30.GL_TRIANGLES, 0, wet / 6); wet = 0; }
    float pitch, low; /** Where on the picture the evening is at f, 0 now and 1 in four hours. */
    float[] edge(float f, float over) { float a = (f - .5f) * 69 * RAD, d = low - over, x = (float) (Math.sin(a) * Math.cos(d)), y = (float) -Math.sin(d), z = (float) (-Math.cos(a) * Math.cos(d)), c = (float) Math.cos(-pitch), s = (float) Math.sin(-pitch), yy = y * c - z * s, zz = y * s + z * c; return new float[]{x / -zz / TAN * H / W, yy / -zz / TAN}; }
    void word(String t, float x, float y, float size, int col, float a) { Pic p = words.get(t); if (p == null) { if (words.size() > 40) { for (Pic q : words.values()) GLES30.glDeleteTextures(1, new int[]{q.tex}, 0); words.clear(); } Paint k = new Paint(Paint.ANTI_ALIAS_FLAG); k.setTypeface(h.face); k.setTextSize(44); k.setColor(-1); int w = (int) k.measureText(t) + 8; Bitmap b = Bitmap.createBitmap(w, 60, Bitmap.Config.ARGB_8888); new Canvas(b).drawText(t, 4, 45, k); p = new Pic(t); p.w = w; p.h = 60; p.tex = load(b, 0); words.put(t, p); }
        float hh = size * 60 / 44 / 1080, ww = hh * p.w / p.h * H / W; Matrix.setIdentityM(M, 0); Matrix.translateM(M, 0, x, y, 0); Matrix.scaleM(M, 0, ww, hh, 1); pane(M, 2, p, 1, 1, 0, Color.red(col) / 255f, Color.green(col) / 255f, Color.blue(col) / 255f, a); }
    void prism(float x, float y, float z, float tilt, float spin, float r, float deep, Pic icon, float bright, float lit, float cr, float cg, float cb, float ca, boolean eye) {
        GLES30.glUseProgram(hex); bind(prism, 3, 3, 3); Matrix.setIdentityM(M, 0); Matrix.translateM(M, 0, x, y, z); Matrix.rotateM(M, 0, tilt, 1, 0, 0); if (spin != 0) Matrix.rotateM(M, 0, spin, 0, 0, 1); Matrix.scaleM(M, 0, r, r, deep); Matrix.multiplyMM(T, 0, P, 0, M, 0); GLES30.glUniformMatrix4fv(u(hex, "m"), 1, false, T, 0); GLES30.glUniform4f(u(hex, "a"), icon == null ? 0 : 1, bright, lit, 0); GLES30.glUniform4f(u(hex, "c"), cr, cg, cb, ca); if (icon != null) GLES30.glBindTexture(GLES30.GL_TEXTURE_2D, icon.tex); GLES30.glDrawArrays(GLES30.GL_TRIANGLES, 0, 54);
    }

    public void onDrawFrame(javax.microedition.khronos.opengles.GL10 g) {
        long now = System.nanoTime(); float dt = last == 0 ? .016f : Math.min((now - last) / 1e9f, .05f); last = now; time += dt; room = 1; int level = h.level; List<Home.Lane> rings = h.rings; Home.Item pick = h.item(); Home.Item[] tiles = h.board;
        Home.Lane mine = level >= 2 && level - 2 < rings.size() ? rings.get(level - 2) : rings.isEmpty() ? null : rings.get(0); float h0 = high, b0 = board, d0 = dive, r0 = reach, t0 = turn;
        high = to(high, Math.max(level - 2, 0), dt, 7); board = to(board, level == 0 ? 1 : 0, dt, 8); dive = to(dive, h.diving ? 1 : 0, dt, h.diving ? 9 : 6); reach = to(reach, h.reach, dt, 9); dial = to(dial, level == 1 ? 1 : 0, dt, 9); alive = Math.min(1, alive + dt / 1.5f); float up = 1 - (1 - alive) * (1 - alive) * (1 - alive), dv = dive * dive; float sum = 0; for (Home.Lane l : rings) { l.pos = to(l.pos, l.col, dt, 10); sum += Math.abs(l.pos - l.col); }
        if (mine != null) turn = to(turn, mine.col * .16f, dt, 7); pitch = -9 * RAD * board - (1 - up) * 14 * RAD; low = (12.2f + 1.3f * high) * RAD; boolean deck = level == 0 && pick != null && pick.kind == Home.DECK;

        // the soft things at half the size: sky, planet and light
        GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, half[0]); GLES30.glViewport(0, 0, W / 2, H / 2); GLES30.glDisable(GLES30.GL_DEPTH_TEST); GLES30.glDisable(GLES30.GL_BLEND); GLES30.glUseProgram(sky); bind(quad, 2); GLES30.glUniform4f(u(sky, "a"), W / (float) H, TAN, pitch, 1 / (float) Math.cos(low) - 1); GLES30.glUniform4f(u(sky, "b"), turn, time, up * (1 - .75f * dv), .55f); GLES30.glUniform3fv(u(sky, "t"), 1, tint, 0); GLES30.glDrawArrays(GLES30.GL_TRIANGLE_STRIP, 0, 4);
        GLES30.glEnable(GLES30.GL_BLEND); GLES30.glBlendFunc(GLES30.GL_ONE, GLES30.GL_ONE_MINUS_SRC_ALPHA); GLES30.glActiveTexture(GLES30.GL_TEXTURE0);

        // the light of the chosen picture, far behind everything
        Pic hero = pick != null && pick.art != null ? pic(pick.art) : null; int c = pick == null ? 0 : pick.tone; float[] want = {Color.red(c) / 255f * .30f, Color.green(c) / 255f * .30f, Color.blue(c) / 255f * .30f}; for (int i = 0; i < 3; i++) tint[i] = to(tint[i], want[i] + .015f, dt, 4);
        if (hero != null && have(hero, true)) { hero.ready = to(hero.ready, 1, dt, 5); pane(stand(0, 1.9f, -15, 0, 27, 15, false), 1, hero, .62f * hero.ready * up * (1 - dv), 1, 0, 0, 0, 0, 0); float gy = level == 0 ? .95f : .5f, gs = level == 0 ? 1 : 1.3f; pane(stand(0, gy, -4.6f, 0, 3.8f * gs, 2.5f * gs, false), 1, hero, .6f * hero.ready * up * (1 - dv), 1, 0, 0, 0, 0, 0); if (pick.tone == 0) h.tone(pick); }
        GLES30.glBindFramebuffer(GLES30.GL_FRAMEBUFFER, 0); GLES30.glViewport(0, 0, W, H); GLES30.glClearColor(0, 0, 0, 1); GLES30.glClear(GLES30.GL_COLOR_BUFFER_BIT | GLES30.GL_DEPTH_BUFFER_BIT); GLES30.glDisable(GLES30.GL_BLEND); GLES30.glUseProgram(copy); bind(quad, 2); GLES30.glBindTexture(GLES30.GL_TEXTURE_2D, half[1]); GLES30.glDrawArrays(GLES30.GL_TRIANGLE_STRIP, 0, 4); GLES30.glEnable(GLES30.GL_BLEND);

        // the panes: one level above the other, each a little further away
        float ex = 0, ey = 2.7f * high, ez = -3.3f * high; if (level >= 2) { ey += .6f * dv; ez -= 2.62f * dv; } Matrix.setIdentityM(V, 0); Matrix.rotateM(V, 0, -pitch / RAD, 1, 0, 0); Matrix.translateM(V, 0, -ex, -ey, -ez); float[] front = null; float fw = 0;
        for (int k = Math.min(rings.size() - 1, (int) high + 3); k >= 0; k--) {
            Home.Lane l = rings.get(k); float r = k - high, lb = r >= 0 ? Math.max(0, 1 - .66f * Math.min(r, 1) - .15f * Math.max(r - 1, 0)) : Math.max(0, 1 + 2.4f * r); lb *= 1 - .9f * board; if (lb <= .01f) continue; List<Home.Item> q = l.items; int size = q.size(), chose = l.at();
            for (int far = 6; far >= 0; far--) for (int side = -1; side <= 1; side += 2) { int j = Math.round(l.pos) + side * far; if (far == 0 && side > 0 || size == 0 || (l.ring() ? far > size / 2 || far * 2 == size && side > 0 : j < 0 || j >= size)) continue; int i = Math.floorMod(j, size); Home.Item it = q.get(i); if (Float.isNaN(it.slot)) it.slot = i + 1.2f; float s0 = it.slot; it.slot = to(it.slot, i, dt, 8); it.in = to(it.in, 1, dt, 5); sum += Math.abs(it.slot - i) + (1 - it.in);
                float d = it.slot - l.pos; if (l.ring()) d -= size * Math.round(d / size); float e = Math.min(Math.abs(d), 4.99f), near = Math.max(0, 1 - e), sc = 1 + .335f * near, x = Math.signum(d) * at(X, e), y = .6f + 2.7f * k + .025f * (float) Math.sin(time * .8 + i * 1.7) * (1 - .6f * near), z = -at(Z, e) - 3.3f * k - (1 - up) * (6 + e * 4) - (1 - it.in) * 3; Pic p = it.art == null ? null : pic(it.art); boolean ok = p != null && have(p, i == chose && k == level - 2); if (ok) { p.ready = to(p.ready, 1, dt, 5); sum += 1 - p.ready; }
                boolean chosen = k == level - 2 && i == chose; float br = lb * it.in * up * (chosen ? 1 : .64f - .10f * e) * (dv > 0 && !chosen ? 1 - dv : 1) * (level == 1 ? .8f : 1); if (br < .01f) continue; float[] m = stand(x, y, z, -Math.signum(d) * at(A, e), 2 * sc, 1.125f * sc, true);
                pane(m, 0, ok ? p : null, br, ok ? p.ready : 0, it.t != null && it.t.length > 0 && it.t.place > 0 ? it.t.place / (float) it.t.length : 0, 0, 0, 0, 0); if (chosen) { front = m; fw = near; } }
        }
        if (front != null && dv < .5f) corners(front, 1.035f, 1.06f, fw * up * (1 - 2 * dv));

        // the evening along the edge of the planet
        float ev = up * (1 - board) * (1 - dv) * Math.max(0, 1 - high * .35f); if (ev > .02f) {
            long ms = System.currentTimeMillis(), step = 15 * Home.MIN; for (long t = (ms / step + 1) * step; t < ms + Home.SPAN; t += step) { float f = (t - ms) / (float) Home.SPAN; boolean full = (t + TimeZone.getDefault().getOffset(t)) % (4 * step) == 0; float[] a = edge(f, 0), b = edge(f, (full ? -.017f : -.009f)); color(full ? Home.MIST : Home.FOG, ev * (full ? .95f : .5f)); line(a[0], a[1], b[0], b[1], full ? 3 : 2); if (full) { float[] w = edge(f, -.036f); spill(); word(h.hourName(t), w[0], w[1], 22, Home.MIST, ev * .9f); } }
            if (level <= 2) for (Home.Item i : rings.isEmpty() ? new ArrayList<Home.Item>() : rings.get(0).items) if (i.t.left() > 0 && i.t.left() < Home.SPAN && i != pick) { float[] a = edge(i.t.left() / (float) Home.SPAN, .008f); color(Home.MIST, ev * .55f); line(a[0] - 3f / W, a[1], a[0] + 3f / W, a[1], 5); }
            color(Home.GOLD, ev); if (reach > .002f) { float[] a = edge(0, .001f); for (int i = 1; i <= 40; i++) { float[] b = edge(reach * i / 40, .001f); line(a[0], a[1], b[0], b[1], 5); a = b; } float[] b = edge(reach, .012f); if (dial > .02f) { float rr = 15 * dial; for (int i = 0; i < 28; i++) { double p = i / 28.0 * 2 * Math.PI, q = (i + 1) / 28.0 * 2 * Math.PI; color(Home.PAPER, ev * dial); line(a[0] + (float) Math.cos(p) * 2 * rr / 1920, a[1] + (float) Math.sin(p) * 2 * rr / 1080, a[0] + (float) Math.cos(q) * 2 * rr / 1920, a[1] + (float) Math.sin(q) * 2 * rr / 1080, 3); } } else line(a[0], a[1], b[0], b[1], 4); String s = h.ends; if (!s.isEmpty()) { spill(); float[] w = edge(reach, .038f); word(s, Math.min(w[0], .88f), w[1], 24, Home.GOLD, ev); } }
            color(Home.GOLD, ev); float[] a = edge(0, 0); float gx = 18f / 1920, gy = 24f / 1080; dot(a[0] - gx, a[1]); dot(a[0], a[1] + gy); dot(a[0] + gx, a[1]); dot(a[0] - gx, a[1]); dot(a[0], a[1] - gy); dot(a[0] + gx, a[1]);
        } spill();

        // what the chosen place on the console holds, as a picture above it
        if (board > .02f && pick != null && level == 0) { float b = board * board * up * (1 - dv); if (deck) world(b, h.m.out != null); else { boolean ok = hero != null && have(hero, true); if (ok || pick.kind == Home.INPUT) { float[] m = stand(0, 1.02f, -4.3f - (1 - board) * 2, 0, 2.1f, 1.18f, false); if (ok) pane(m, 0, hero, b, hero.ready, 0, 0, 0, 0, 0); else pane(m, 3, null, b, 1, 0, pick.on ? 1 : .25f, 0, 0, time); corners(m, 1.045f, 1.08f, b * .8f); spill(); } } }

        // the console
        GLES30.glEnable(GLES30.GL_DEPTH_TEST); GLES30.glDisable(GLES30.GL_BLEND); float rise = -1.02f * (1 - board) - (1 - up) * .8f - (level == 0 ? 0 : dv); int rows = 0; for (Home.Item t : tiles) rows = Math.max(rows, t.row); float roll = 0; if (level == 0 && pick != null) roll = Math.max(0, pick.row - 1); rolled = to(rolled, roll, dt, 8);
        for (Home.Item t : tiles) { boolean on = level == 0 && t == pick; t.slot = Float.isNaN(t.slot) ? 0 : to(t.slot, on ? 1 : 0, dt, 12); sum += Math.abs(t.slot - (on ? 1 : 0)); float row = t.row - rolled + (((t.col - Home.MID) & 1) == 1 ? .5f : 0), x = (t.col - Home.MID) * .50f, y = -.46f - .37f * row + rise, z = -3.95f + .50f * row, lift = .13f * t.slot; y += .82f * lift; z += .57f * lift; float br = (.35f + .65f * board) * up * (on ? 1 : .72f + .1f * (1 - board)) * (dv > 0 && !on ? 1 - dv : 1) * (row < -.9f ? 0 : 1), s = .315f * (1 + .1f * t.slot); if (on && dv > 0) { x *= 1 - dv; y += (-y) * dv; z += (-.62f - z) * dv; } if (br < .02f) continue; Pic p = pic(t.key); if (p.tex == 0 && t.icon != null) p.tex = load(t.icon, 0); p.used = now; prism(x, y, z, -55 * (on ? 1 - dv : 1), 0, s, .16f + lift, p, br, t.slot, 0, 0, 0, 0, false);
            if (t.kind == Home.DECK && h.m.out != null) prism(x + .235f, y + .16f, z - .2f, -55, time * 40, .035f, .03f, null, br, 1, .85f, .71f, .42f, 1, false); }
        GLES30.glDisable(GLES30.GL_DEPTH_TEST); forget();
        boolean moving = sum > .02f || alive < 1 || Math.abs(high - h0) + Math.abs(board - b0) + Math.abs(dive - d0) + Math.abs(reach - r0) + Math.abs(turn - t0) > .0004f; h.drawn(moving);
    }
    float rolled;
    /** The chosen thing is held by four corners. */
    void corners(float[] m, float kx, float ky, float a) { color(Home.PAPER, a); for (int i = 0; i < 4; i++) { float sx = i % 2 == 0 ? -1 : 1, sy = i < 2 ? -1 : 1; float[] p = put(m, sx * kx, sy * ky), q = put(m, sx * (kx - .13f), sy * ky), r = put(m, sx * kx, sy * (ky - .22f)); line(p[0], p[1], q[0], q[1], 3.5f); line(p[0], p[1], r[0], r[1], 3.5f); } }
    static float[] put(float[] m, float x, float y) { float w = m[3] * x + m[7] * y + m[15]; return new float[]{(m[0] * x + m[4] * y + m[12]) / w, (m[1] * x + m[5] * y + m[13]) / w}; }
    /** The deck in small: a turning piece of its world. */
    void world(float b, boolean on) {
        GLES30.glEnable(GLES30.GL_DEPTH_TEST); GLES30.glDisable(GLES30.GL_BLEND); float a = time * 14 * RAD, c = (float) Math.cos(a), s = (float) Math.sin(a); for (int q = -5; q <= 5; q++) for (int r = -5; r <= 5; r++) { if (Math.abs(q + r) > 5) continue; float x = 1.5f * q * .118f, y = 1.732f * (r + q / 2f) * .118f, k = (float) Math.sqrt(x * x + y * y), n = (float) Math.abs(Math.sin(q * 12.9 + r * 78.2) * 43758.5) % 1, t = .05f + .62f * n * n * (float) Math.exp(-k * 1.3) * (1 + .12f * (float) Math.sin(time * 1.6 + n * 20)), px = x * c - y * s, py = x * s + y * c; float[] col = n > .86f ? new float[]{.85f, .71f, .42f} : n > .6f ? new float[]{.86f, .36f, .62f} : new float[]{.42f, .60f, .95f}; if (!on) col = new float[]{.36f, .38f, .44f};
            float tl = -68 * RAD, z = t; prism(px * 1.25f, .62f + (float) (py * 1.25f * Math.cos(tl) - z * Math.sin(tl)), -4.3f + (float) (py * 1.25f * Math.sin(tl) + z * Math.cos(tl)), -68, a / RAD, .132f, t, null, b * (on ? 1 : .8f), 0, col[0], col[1], col[2], n, false); }
        GLES30.glDisable(GLES30.GL_DEPTH_TEST); GLES30.glEnable(GLES30.GL_BLEND);
    }
}
