VARYING vec4 tint;
VARYING vec2 edge;
VARYING vec3 at;
VARYING float age;
void MAIN() {
    // UV0: when it was found, and the height it grows from
    age = now - UV0.x;
    vec3 p = VERTEX;
    float g = clamp(age / (pace * 0.8), 0.0, 1.0);
    if (style < 5.5) p.y = UV0.y + (p.y - UV0.y) * (1.0 - pow(1.0 - g, 3.0));   // buildings were there before
    if (age < 0.0 && style < 5.5) p.y = UV0.y;   // not found yet: flat, and left out by the painter
    at = (MODEL_MATRIX * vec4(p, 1.0)).xyz; tint = COLOR; edge = UV1;
    POSITION = MODELVIEWPROJECTION_MATRIX * vec4(p, 1.0);
}
