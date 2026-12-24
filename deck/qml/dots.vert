VARYING vec4 tint;
VARYING vec2 q;
VARYING float on;
void MAIN() {
    // Everything ends in pixels of the screen. style 0: points, on their way from one arrangement to the next; style 1: the streets under the map.
    vec2 p, c = vec2(0.0); tint = COLOR;
    if (style > 0.5) { p = (VERTEX.xz - ground.xy) * ground.z; q = UV1; on = there; }
    else {
        float k = clamp(view.w * 1.35 - UV1.y * 0.35, 0.0, 1.0); k = k * k * (3.0 - 2.0 * k); vec2 d = VERTEX.xy - UV0; p = UV0 + d * k + vec2(-d.y, d.x) * sin(k * 3.14159265) * 0.16;   // the same as Explore.where
        on = mix(mod(UV1.x, 2.0), floor(UV1.x / 2.0), k); c = vec2(mod(VERTEX.z, 2.0) * 2.0 - 1.0, floor(VERTEX.z / 2.0) * 2.0 - 1.0); q = c;
    }
    vec2 s = area * 0.5 + (p - view.xy) * view.z, o = s - lens.xy; float t = length(o) / lens.z, big = 1.0;
    if (t < 1.0) { s = lens.xy + o * (lens.w + 1.0) / (lens.w * t + 1.0); big = 1.0 + lens.w * 0.4 * (1.0 - t); }   // the same as bend
    s += c * grain * big * 2.6;
    POSITION = VIEWPROJECTION_MATRIX * vec4(s.x - area.x * 0.5, area.y * 0.5 - s.y, 0.0, 1.0);
}
