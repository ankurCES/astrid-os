VARYING vec4 tint;
VARYING vec2 q;
VARYING float on;
void MAIN() {
    if (on < 0.01) discard;
    if (style > 0.5) { float rim = min(q.x, 1.0 - q.x), w = max(fwidth(q.x), 0.03); vec3 c = tint.rgb * (0.30 + 0.9 * (1.0 - smoothstep(w * 0.5, w * 2.0, rim))) * on; FRAGCOLOR = vec4(c, 0.8 * on); }
    else {
        float d = abs(q.x) + abs(q.y), w = max(fwidth(d), 0.001), core = 1.0 - smoothstep(0.385 - w, 0.385 + w * 0.5, d), glow = exp(-6.0 * (q.x * q.x + q.y * q.y)) * 0.20;   // a gem with a little light around it
        FRAGCOLOR = vec4(tint.rgb * (core + glow) * on, core * on);
    }
}
