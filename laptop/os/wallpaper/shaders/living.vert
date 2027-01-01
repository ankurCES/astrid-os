#version 440
// One point of a thing = 3 columns of a GridMesh strip: a small square on its corner. What it reads are 5 pixels: place, color, side, what it is, how loosely it sits
layout(location=0) in vec4 qt_Vertex; layout(location=1) in vec2 qt_MultiTexCoord0; layout(location=0) out vec3 ink;
layout(std140, binding=0) uniform buf { mat4 qt_Matrix; float qt_Opacity; float from; float count; float t; float turn; float lean; float there; float loose; float sway; float light; float big; vec2 mid; float tall;
  vec4 at1; vec4 by1; vec4 at2; vec4 by2; vec4 at3; vec4 by3; vec4 at4; vec4 by4; };
layout(binding=1) uniform sampler2D data;
float h(float n) { return fract(sin(n * 12.9898) * 43758.5453); }
vec3 about(vec3 v, vec3 a, float w) { float c = cos(w); return v * c + cross(a, v) * sin(w) + a * dot(a, v) * (1. - c); }
// currents without an end to run into, so that nothing bunches up
vec3 flow(vec3 p, float t) { return vec3(sin(p.y * 2.6 + t) + .6 * sin(p.z * 4.2 - t * .7), sin(p.z * 2.2 + t * .8) + .5 * sin(p.x * 3.8 + t * .6), sin(p.x * 2.8 - t * .9) + .6 * sin(p.y * 4.6 + t * .5)); }
void main() {
  float col = floor(qt_MultiTexCoord0.x * (count * 3. - 1.) + .5), k = floor(col / 3.), s = col - k * 3., i = k + from; bool low = qt_MultiTexCoord0.y > .5; ivec2 o = ivec2(int(mod(i, 400.)) * 5, int(floor(i / 400.)));
  vec3 a = texelFetch(data, o, 0).rgb * 255., b = texelFetch(data, o + ivec2(1, 0), 0).rgb * 255., c = texelFetch(data, o + ivec2(2, 0), 0).rgb, n = texelFetch(data, o + ivec2(3, 0), 0).rgb * 2. - 1., e = texelFetch(data, o + ivec2(4, 0), 0).rgb * 255.;
  vec3 p = vec3(a.r * 256. + a.g, a.b * 256. + b.r, b.g * 256. + b.b) / 16384. - 2.; float r = h(i), q = h(i + .37), fade = 1., kind = mod(e.r, 4.), part = floor(e.r / 4.);
  // the parts that move: turned or pushed about a place of their own. by.w: how fast. at.w: how far, 0 for round and round, below 0 a push
  if (part > .5) {
    vec4 at = part < 1.5 ? at1 : part < 2.5 ? at2 : part < 3.5 ? at3 : at4, by = part < 1.5 ? by1 : part < 2.5 ? by2 : part < 3.5 ? by3 : by4; float u = t * by.w + e.b * .41;
    if (at.w < 0.) { float y = e.b > 0. ? pow(max(0., sin(u) * sin(u * .37 + e.b)), 6.) : sin(u) + .25 * sin(u * 2.3); p += by.xyz * y * -at.w; }
    else { float w = at.w > 0. ? at.w * sin(u) : u; p = at.xyz + about(p - at.xyz, by.xyz, w); n = about(n, by.xyz, w); }
  }
  float up = clamp(p.y, 0., 1.2);
  if (kind < 1.5) { float w = up * up * sway; p.x += w * (sin(t * .5 + p.z * 1.5) + .4 * sin(t * 1.1 + p.y * 3.)); p.z += w * .6 * cos(t * .42 + p.x * 1.2); if (kind > .5) p += flow(p * 1.5 + r, t * .9) * .006 * (.4 + sway * 30.); }
  else if (kind < 2.5) { float l = fract(t * (.028 + .02 * q) + r); p.y *= 1. - l; p.x += l * (.25 + .3 * q) + .05 * sin(t * .9 + r * 40.) * l; p.z += .06 * cos(t * .8 + q * 40.) * l; fade = smoothstep(0., .06, l) * (1. - smoothstep(.93, 1., l)); n = normalize(vec3(sin(t + r * 30.), 1., cos(t * 1.3 + q * 30.))); }
  // it breathes where it sits loosely, and some points let go, travel on the wind and begin again at home
  float L = loose * e.g / 255.; if (L > 0.) { p += flow(p * 1.1, t * .35) * L * .035; if (r < L * .26) { float l = fract(t * (.03 + .03 * q) + q * 7.); p += (vec3(.22, .42, .1) * l * (.25 + l * .9) + flow(p + vec3(0., l, 0.), t * .25) * l * .07); fade *= smoothstep(0., .08, l) * (1. - smoothstep(.5, 1., l)); } }
  // coming and going: from the foot to the top it gathers out of the air
  float g = smoothstep(0., .35, there * 1.5 - up * .55 - r * .5); p += (1. - g) * (flow(p * .8 + r, t * .3) * .16 + vec3(.5, .5, .2) * (1. - g) * (.3 + q)); fade *= g;
  vec3 lamp = vec3(.16 * sin(t * .31), .5 + .36 * sin(t * .23), .16 * cos(t * .27)); float glow = loose * .9 * exp(-dot(p - lamp, p - lamp) * 42.);      // a light that wanders through what is loose
  p = about(p, vec3(0., 1., 0.), turn); n = about(n, vec3(0., 1., 0.), turn); p.y -= .5; p = about(p, vec3(1., 0., 0.), lean); n = about(n, vec3(1., 0., 0.), lean);
  float far = 3.4 - p.z, m = tall * 3.4 / far; vec2 v = mid + vec2(p.x, -p.y) * m;
  // a light from above on the left, a little from behind, and what faces nowhere stays dim
  vec3 w = normalize(n); float l = max(0., dot(w, normalize(vec3(-.5, .68, .62)))), rim = pow(1. - abs(w.z), 3.) * max(0., w.y); ink = c * mix(vec3(.42, .33, .42), vec3(1.05), smoothstep(.0, .95, l)) * (.9 + .2 * q) + c * (.3 * rim + glow) * mix(1.08, .72, smoothstep(2.9, 4.1, far));
  float z = fade < .03 ? 0. : big * m / tall * (.75 + .6 * q) * (.4 + .6 * fade); v += s < .5 ? vec2(-z, 0.) : s > 1.5 ? vec2(z, 0.) : vec2(0., low ? z : -z);
  gl_Position = qt_Matrix * vec4(v, 0., 1.); gl_Position.z = clamp((far - 3.4) / 3., -.95, .95) * gl_Position.w;
}
