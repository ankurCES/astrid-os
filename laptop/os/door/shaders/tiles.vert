#version 440
// The face in front of the camera, out of small tiles. One tile = 3 columns of a GridMesh strip: one corner, two, one. a and b are the last two pictures of the infrared camera around the face, one point of light for each tile (face/faced.py), and eyes and low say where eyes, nose and mouth are in them, so the grid lies on that face and turns with it.
// Before there is a picture, a head that is nobody's is being looked for: head.png (make-head.py) has one small face of it for each tile, and the camera comes from above to the front, as if it was measured
layout(location=0) in vec4 qt_Vertex; layout(location=1) in vec2 qt_MultiTexCoord0; layout(location=0) out vec4 ink;
layout(std140, binding=0) uniform buf { mat4 qt_Matrix; float qt_Opacity; float t; float form; float real; float fresh; float yes; float no; float light; float gem; float from; float way; float pad; vec2 size; vec2 mid; vec4 eyes; vec4 low; };
layout(binding=1) uniform sampler2D a; layout(binding=2) uniform sampler2D b; layout(binding=3) uniform sampler2D head;
const vec2 N = vec2(128., 152.); const float M = 9728.;        // tiles; and how many one mesh has
float h(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
float bump(vec2 p, vec2 at, vec2 wide) { vec2 d = (p - at) / wide; return exp(-dot(d, d)); }
// How far the head comes forward at a place. In eye distances: the eyes lie at +-.5, 0
float ball(vec2 p) { vec2 q = (p - vec2(0., .36)) / vec2(1.16, 1.62); return dot(q, q); }
float deep(vec2 p) {
  vec2 s = vec2(abs(p.x), p.y); float z = 1.05 * sqrt(max(0., 1. - ball(p)));
  z += .40 * exp(-p.x * p.x / (.014 + .03 * smoothstep(.1, .6, p.y))) * smoothstep(-.25, .56, p.y) * (1. - smoothstep(.56, .74, p.y)) + .10 * bump(s, vec2(.17, .6), vec2(.1, .09));
  z += -.17 * bump(s, vec2(.48, .02), vec2(.25, .15)) + .07 * bump(s, vec2(.5, .03), vec2(.15, .07)) + .09 * bump(s, vec2(.45, -.28), vec2(.36, .1)) + .07 * bump(s, vec2(.72, .5), vec2(.26, .22));
  return z + .09 * bump(s, vec2(.0, 1.04), vec2(.3, .07)) + .09 * bump(s, vec2(.0, 1.24), vec2(.24, .08)) - .07 * bump(s, vec2(.0, 1.14), vec2(.36, .03)) + .12 * bump(s, vec2(.0, 1.66), vec2(.26, .16));
}
vec3 stop_(float f) {        // the colors of the tiles, round and round
  const vec3 k[6] = vec3[6](vec3(.93, .17, .55), vec3(.56, .25, .86), vec3(.30, .44, .97), vec3(.34, .86, .93), vec3(.96, .93, .36), vec3(.93, .17, .55));
  f = fract(f) * 5.; int i = int(f); return mix(k[i], k[i + 1], smoothstep(.15, .85, f - float(i)));
}
void main() {
  float col = floor(qt_MultiTexCoord0.x * (M * 3. - 1.) + .5), k = floor(col / 3.), s = col - k * 3.; k += from; bool under = qt_MultiTexCoord0.y > .5;
  ivec2 c = ivec2(int(mod(k, N.x)), int(floor(k / N.x))); vec2 uv = (vec2(c) + .5) / N; float r = h(vec2(c)), q = h(vec2(c) + 7.3);
  // where this tile is on the face
  vec2 m = (eyes.xy + eyes.zw) * .5 * N, along = (eyes.zw - eyes.xy) * N; float e = length(along); along /= e; vec2 down = vec2(-along.y, along.x), d = uv * N - m, p = vec2(dot(d, along), dot(d, down)) / e;
  // the same face as everybody's, made to fit: how far down the mouth is, and how far the nose stands to one side, which is how far the head is turned
  vec2 nose = low.xy * N - m, mouth = low.zw * N - m; float tall = clamp(dot(mouth, down) / e / 1.15, .75, 1.35), turn = clamp(dot(nose, along) / e, -.5, .5); vec2 raw = p; p.y /= tall; p.x -= turn * .62 * sqrt(max(0., 1. - ball(p))) * (p.y < 1.7 ? 1. : .5);
  float z = deep(p), ring = ball(p), far = length(p - vec2(0., .45)), hh = .06; vec3 n = normalize(vec3(deep(p - vec2(hh, 0.)) - deep(p + vec2(hh, 0.)), deep(p - vec2(0., hh)) - deep(p + vec2(0., hh)), 2. * hh));
  // how bright it is: what the camera sees, or the made-up head in a light that moves. Neck and shoulders belong to it too
  vec4 f0 = texelFetch(head, c, 0), f1 = texelFetch(head, c + ivec2(0, 152), 0), f5 = texelFetch(head, c + ivec2(0, 760), 0); bool has = f5.g <= f5.b; vec3 spot = (f0.rgb * 65280. + f1.rgb * 255.) / 65535. * 8. - 4., su = (texelFetch(head, c + ivec2(0, 304), 0).rgb - .50196) * .5, sv = (texelFetch(head, c + ivec2(0, 456), 0).rgb - .50196) * .5, sn = normalize(texelFetch(head, c + ivec2(0, 608), 0).rgb * 2. - 1.);
  // the camera: above at 0, in front at 1 (make-head.py has the same two lines, for what stands before what), and then it only sways
  float up = radians(84. * (1. - way)) + .05 * sin(t * .63) * way, aside = radians(-34. * (1. - way)) + .20 * sin(t * .8) * way; vec3 Z = vec3(sin(aside) * cos(up), -sin(up), cos(aside) * cos(up)), X = vec3(cos(aside), 0., -sin(aside)), Y = cross(Z, X);
  // a line of light goes down over it with the camera, and again and again once it is in front
  float line = mix(-2.1, 2.6, way < 1. ? way : fract((t - pad) * .42)), scan = exp(-pow((spot.y - line) * 5.5, 2.)) * (1. - max(yes, no)) * smoothstep(.6, 1., form), face = dot(sn, Z), open_ = f5.r;
  vec3 key = normalize(X * -.45 + Y * -.55 + Z * .72), rim = normalize(X * .9 + Y * .1 - Z * .35); float made = pow(open_, 1.5) * (.10 + .78 * pow(max(0., dot(sn, key)), 1.1) + .30 * max(0., dot(sn, rim))) + .25 * open_ * pow(max(0., dot(sn, normalize(key + Z))), 30.), shows = has ? smoothstep(-.02, .10, face) * smoothstep(-.05, -.01, way - f5.g) * smoothstep(-.05, -.01, f5.b - way) : 0.;
  float out_ = ring - .9 * smoothstep(1.3, 1.9, p.y) * (1. - smoothstep(.55, 1.25, abs(p.x))), cut = mix(1., 1. - smoothstep(1.35, 2.3, out_ + .5 * (q - .5)), real), lum = mix(made, max(mix(texelFetch(a, c, 0).a, texelFetch(b, c, 0).a, fresh), .10 * (1. + light) * (1. - smoothstep(.75, 1., ring))), real) * cut;        // the grid lies on the whole face, also where it is dark. The room behind it stays away
  // it frays at the edge: some tiles around it stay in the air, and a few are missing
  float edge = smoothstep(.80, 2.6, ring), seen_ = smoothstep(.035, .13, lum) * step(r, 1.04 - .7 * smoothstep(1.1, 3.2, ring)), dust = step(.72, ring) * step(r, .34 * (1. - smoothstep(.9, 2.5, ring))) * (.45 + .4 * q);
  float there = max(seen_, dust), melt = smoothstep(0., 1., clamp(real * 1.5 - r * .5, 0., 1.)), hem = smoothstep(0., .07, uv.x) * smoothstep(0., .07, 1. - uv.x) * smoothstep(0., .05, uv.y) * smoothstep(0., .10, 1. - uv.y); there *= step(.02 + q * .9, hem); there = mix(has ? shows : dust, there, melt);
  // waves of light from the nose outwards, as if something measured it. Gone once it is decided
  float busy = 1. - max(yes, no), w = mix(scan, exp(-pow((far - fract(t * .62) * 3.1) * 4.6, 2.)) * busy * smoothstep(.55, 1., form), melt), tick = step(.985, fract(r * 91. + t * .23)) * busy;
  // from the diamond to its place: the middle first
  float g = smoothstep(0., 1., clamp(form * 2.1 - min(far, 2.1) * .33 - r * .38, 0., 1.)), side = (mix(.30 + .46 * sqrt(clamp(lum, 0., 1.)), mix(.88, .74, lum) * seen_ + .3 * (1. - seen_), light) + .14 * w + .2 * tick) * there; side = mix(.5, side, g);
  vec2 corner = s < .5 ? vec2(-1.) : s > 1.5 ? vec2(1.) : under ? vec2(-1., 1.) : vec2(1., -1.), bend = vec2(dot(corner, along), dot(corner, down)) * side * .5 / e, pc = raw + bend, on = p + bend;
  // it turns a little, so that it can be seen that it is round
  float yaw = mix(.26 * sin(t * .8), .16 * sin(t * .9), real) * (1. - .6 * max(yes, no)), pitch = .05 * sin(t * .63), zc = deep(on) + .12 * real * (lum - .4) * step(ring, 1.) + .10 * w + edge * (q - .5) * .5 * (1. - real * .5); vec3 v = vec3(pc.x * cos(yaw) + zc * sin(yaw), 0., zc * cos(yaw) - pc.x * sin(yaw)); v.y = pc.y * cos(pitch) - v.z * sin(pitch); v.xy *= 1. + (v.z - .6) * .09;
  float one = size.y / N.y; vec2 at = mid + ((m + along * v.x * e + down * v.y * e) / N - .5) * N * one;
  at += edge * step(seen_, .5) * vec2(sin(t * .5 + r * 40.), cos(t * .43 + q * 40.)) * one * .7;        // what floats, floats
  // on the head that is nobody's: a real place in space, seen through a lens
  vec3 on3 = spot + sn * (.07 * scan + .05 * (1. - smoothstep(.0, 1., g)) * q) + (mix(mix(.50, .94, sqrt(clamp(lum, 0., 1.))), .94 - .12 * lum, light) + .2 * tick) * there * (corner.x * su + corner.y * sv) * .5 - vec3(0., .35, -1.35); float lens = 9. / (9. - dot(on3, Z));
  if (has) at = mix(mid + vec2(dot(on3, X), dot(on3, Y)) * lens * 27. * one, at, melt) + melt * (1. - melt) * 4. * vec2(sin(r * 6.28), cos(q * 6.28)) * one * 5.;
  at.x += no * (step(.82, h(vec2(floor(float(c.y) / 3.), floor(t * 14.)))) * (q - .3) * 9. * (1. - smoothstep(.5, 1., no))) * one;        // a fault runs through its rows
  vec2 x = uv * 2. - 1. + corner / N, home = mid + vec2(x.x - x.y, x.x + x.y) * .5 * gem, mix_ = mix(home, at, g) + (1. - g) * g * 4. * vec2(sin(r * 6.28 + t), cos(q * 6.28 - t)) * gem * (.25 + .5 * q);
  gl_Position = qt_Matrix * vec4(mix_, 0., 1.);
  // many colors while it looks. Green or red runs over it from the middle
  vec2 o = floor(vec2(c) / 2.) * 2. / N * 2. - 1.; if (has) o = mix(vec2(spot.x * .5, spot.y * .42 - .2), o, melt); float f = .30 + .34 * o.x + .19 * sin(o.y * 3.1 + t * .35 + 1.3 * sin(o.x * 2.7 + t * .21)) + .13 * sin(o.x * 5.3 - o.y * 4.1 - t * .27) + .05 * (q - .5); vec3 tone = stop_(f);
  float run = 3.2, ok = smoothstep(0., .5, yes * (run + .5) - far), bad = smoothstep(0., .5, no * (run + .5) - far); tone = mix(tone, mix(vec3(.10, .66, .38), vec3(.45, .98, .62), q * .6 + .2), ok); tone = mix(tone, mix(vec3(.80, .07, .15), vec3(1., .33, .33), q * .6 + .2), bad);
  float l = max(lum, dust * .5 * (has ? melt : 1.)); vec3 night = tone * (.20 + 1.0 * l) + pow(l, 3.) * .28 + vec3(.96, .80, .34) * w * (.10 + .40 * l) + .5 * tick * (.3 + l), day = mix(tone * .26 + .02, mix(tone, vec3(1.), .30), smoothstep(.08, .80, l)) + vec3(.30, .20, -.10) * w * .5;
  ink = vec4(mix(mix(vec3(.886, .741, .424), vec3(.77, .58, .165), light) * (.75 + .5 * r), min(mix(night, day, light), 1.), smoothstep(.1, .8, g)), mix(smoothstep(0., .12, form), there > .01 ? 1. : 0., g));
}
