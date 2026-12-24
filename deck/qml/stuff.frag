VARYING vec4 tint;
VARYING vec2 edge;
VARYING vec3 at;
VARYING float age;
float ruled(float v, float w) { float f = fwidth(v); return (1.0 - smoothstep(0.0, f * w, abs(fract(v - 0.5) - 0.5))) * (1.0 - smoothstep(0.15, 0.45, f)); }
void MAIN() {
    if (age < 0.0 && style < 5.5) discard;
    float away = distance(CAMERA_POSITION, at);
    if ((style > 0.5 && style < 1.5 || style > 5.5) && away < 42.0) discard;   // nothing stands in front of the camera
    float close = smoothstep(30.0, 120.0, away);
    float fade = 1.0 - smoothstep(range * 0.3, range, away);
    float fresh = age < 0.0 ? 0.0 : exp(-age / (pace * 1.1));
    vec3 c = tint.rgb;
    float a = tint.a;
    if (style < 0.5) {                      // streets: a dark bed between two lit kerbs
        float rim = min(edge.x, 1.0 - edge.x); float w = max(fwidth(edge.x), 0.03);
        c *= 0.35 + 1.5 * (1.0 - smoothstep(w * 0.5, w * 2.0, rim));
    } else if (style < 1.5) {               // towers of glass: grey bodies, their kind only in the edges and the roof
        float up = clamp(edge.y, 0.0, 1.0); vec3 n = normalize(cross(dFdx(at), dFdy(at))); float side = 0.45 + 0.55 * abs(n.x * 0.8 + n.z * 0.3);
        vec3 grey = vec3(0.60, 0.63, 0.70);
        if (edge.y > 1.5) c = mix(grey, c, 0.8) * 0.95;
        else {
            float w = fwidth(edge.x); float rim = 1.0 - smoothstep(w * 0.4, w * 1.6, min(edge.x, 1.0 - edge.x));
            vec3 body = mix(vec3(0.012), mix(grey, c, 0.35) * 0.34 * side, up * up);
            c = body + grey * ruled(at.y / 3.6, 1.1) * 0.10 * up + mix(grey, c, 0.75) * rim * (0.18 + 0.62 * up);
        }
        c += (tint.rgb * 0.8 + 0.2) * fresh * 0.55; if (mode > 0.5) a *= 0.5 * smoothstep(42.0, 160.0, away);   // masts are thin air next to the towers
    } else if (style < 2.5) {               // the landscape of noise, with lines of equal height
        vec3 n = normalize(cross(dFdx(at), dFdy(at))); float light = 0.42 + 0.58 * clamp(abs(n.y) * 0.55 + 0.45 * (n.x * 0.6 - n.z * 0.4) * sign(n.y) + 0.1, 0.0, 1.0);
        float line = ruled(at.y / 2.0, 1.3) * 0.55 + ruled(at.y / 8.0, 1.8) * 0.8; float net = max(ruled(edge.x * 0.5, 1.0), ruled(edge.y * 0.5, 1.0)) * 0.10;
        c = c * light * 0.55 + c * line * 0.85 + c * net * 2.0 + c * fresh * 0.4; a *= 0.50 + 0.45 * clamp(line, 0.0, 1.0);
    } else if (style < 3.5) {               // small lights
        c = c * 1.05 + fresh * 0.8; a *= close;
    } else if (style > 5.5) {               // buildings: dark blocks, drawn by their edges; lit in the colour of the signals that came from them
        float lit = age < 0.0 ? 0.0 : a; vec3 n = normalize(cross(dFdx(at), dFdy(at))); float side = 0.5 + 0.5 * abs(n.x * 0.8 + n.z * 0.3); vec3 line = mix(vec3(0.50, 0.56, 0.68), c, 0.75 * lit); float far = smoothstep(500.0, 2200.0, away);
        if (edge.y > 1.5) c = mix(vec3(0.075, 0.083, 0.105), tint.rgb * 0.30, lit) + tint.rgb * fresh * lit * 0.35;
        else {
            float w = fwidth(edge.x), h = fwidth(edge.y); float rim = 1.0 - smoothstep(w * 0.4, w * 1.6, min(edge.x, 1.0 - edge.x)); float top = 1.0 - smoothstep(h * 0.6, h * 2.0, 1.0 - edge.y);
            c = vec3(0.030, 0.034, 0.046) * side + tint.rgb * lit * (0.06 + 0.26 * edge.y * edge.y) * side + line * (ruled(at.y / 3.2, 1.0) * 0.12 * (1.0 - far) + max(rim * 0.45, top * 0.85) * (0.60 + 0.60 * lit) * (1.0 - 0.6 * far)) + tint.rgb * fresh * lit * 0.45 * edge.y;
        }
    } else if (style > 4.5) {               // the sky; the whole part of edge.x says what it is (intel.py craft and sky)
        float part = floor(edge.x);
        if (part < 1.5) {                   // a satellite's signal on its way down to you
            float p = fract((edge.y + beat * 190.0) / 130.0); float pulse = smoothstep(0.0, 0.04, p) * exp(-p * 7.0); c = mix(c, vec3(1.0), pulse * 0.6); a *= 0.20 + 1.0 * pulse;
        } else if (part < 2.5) {            // wings of solar cells
            vec2 q = vec2(fract(edge.x) * 4.0, edge.y * 2.0); vec2 w = fwidth(q); vec2 l = 1.0 - smoothstep(vec2(0.0), w * 1.4, min(fract(q), 1.0 - fract(q))); c *= 0.30 + 0.9 * max(l.x, l.y);
        } else if (part < 3.5) { vec3 n = normalize(cross(dFdx(at), dFdy(at))); c = mix(c, vec3(0.92), 0.55) * (0.45 + 0.55 * abs(n.y * 0.7 + n.x * 0.5));
        } else if (part < 4.5) { c = mix(c, vec3(1.0), 0.5) * (0.35 + 0.65 * edge.y);
        } else if (part < 5.5) {            // the waves it sends, one after the other
            float k = floor((fract(edge.x) + 0.05) / 0.3); float p = fract(beat * 0.7 + edge.y) * 4.0 - k; a *= 0.9 * step(0.0, p) * exp(-p * 1.6) * (1.0 - k * 0.22);
        } else if (part > 6.5 && part < 7.5) { a *= 0.10 + 0.9 * ruled(edge.y * 5.0, 1.2) + 0.25 * edge.y * edge.y * edge.y;   // the sky that is covered
        } else if (part > 7.5) {            // where the signals arrive
            float p = fract(beat * 0.7); float w = max(fwidth(edge.y), 0.02); a *= 0.8 * (1.0 - smoothstep(w, w * 2.5, abs(edge.y - p))) * (1.0 - p);
        }
        fade = 1.0;
    } else {                                // the way: brightest where you are
        float near = exp(-age / (pace * 7.0)); c = c * (0.38 + 0.75 * near); a = 0.5 + 0.4 * near;
    }
    FRAGCOLOR = mode > 0.5 ? vec4(c * a * fade, a * fade) : vec4(c * fade, 1.0);
}
