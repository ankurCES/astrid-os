#version 440
// One cell = 10 columns of a GridMesh strip: 4 for the top (a hexagon), 6 for its three front sides. North stays up, so the front sides are always the same three.
// The cells lie from north to south. Opaque they are drawn the other way round (`last`): all have one depth, the first one wins, and nothing is painted twice. That is three to five times less work. While one ground fades into the next they are drawn in their order (last = 0)
layout(location=0) in vec4 qt_Vertex; layout(location=1) in vec2 qt_MultiTexCoord0; layout(location=0) out vec4 ink; layout(location=1) out vec2 c; layout(location=2) out float top; layout(location=3) out float down;
layout(std140, binding=0) uniform buf { mat4 qt_Matrix; float qt_Opacity; float count; float wide; float mpp; float tilt; float last; vec2 at; vec2 mid; vec4 ends; vec4 plain; vec4 few; vec4 much; };
layout(binding=1) uniform sampler2D data;
void main() {
  float col = floor(qt_MultiTexCoord0.x * (count * 10. - 1.) + .5), k = floor(col / 10.), s = col - k * 10.; k = abs(last - k); bool low = qt_MultiTexCoord0.y > .5;
  ivec2 t = ivec2(int(mod(k, wide)) * 3, int(floor(k / wide))); vec3 a = texelFetch(data, t, 0).rgb * 255., b = texelFetch(data, t + ivec2(1, 0), 0).rgb * 255.;
  vec2 p = vec2(a.r * 256. + a.g, a.b * 256. + b.r) - 32768.; float h = b.g, lum = b.b / 255.;
  // corners of a hexagon with a point to the east, by angle: 0 east, 1 south-east, 2 south-west, 3 west, 4 north-west, 5 north-east (y grows to the south)
  float n; float z = h; top = 1.;
  if (s < 4.) { n = s < .5 ? 0. : s < 1.5 ? (low ? 1. : 5.) : s < 2.5 ? (low ? 2. : 4.) : 3.; }
  else { float e = clamp(s - 5., 0., 3.); n = e; z = low ? 0. : h; if (s < 4.5 || s > 8.5) z = h; top = 0.; }
  // 44 metres from the middle to a corner, 1.5 metres high for each step, both on the lowest ground. From above it has no height, or its sides would lie on its top
  float w = n * 1.0471976; c = s < 4. ? vec2(cos(w), sin(w)) : vec2(s - 5., low ? 0. : 1.); vec2 g = p + vec2(cos(w), sin(w)) * 44. * .93 * step(.5, h) - at; z *= 1.5 * smoothstep(.25, .6, tilt);
  float y = g.y * cos(tilt) - z * sin(tilt), q = g.y * sin(tilt) + z * cos(tilt), f = 1500. * mpp, m = f / max(f - q, f * .12);
  float side = s < 4. ? 1. : s < 6.5 ? .30 : .42; vec2 o = mid + vec2(g.x, y) * m / mpp;
  // far away it is thinner. Everything goes out of the color of the ground, so by day it is dark on light
  float air = (f - q) < f * .15 ? 0. : clamp(1.6 / max(1., (f - q) / f), 0., 1.); down = o.y;
  top *= air; ink = vec4(mix(plain.rgb, mix(few.rgb, much.rgb, lum), side * air), 1.); gl_Position = qt_Matrix * vec4(o, 0., 1.);
}
