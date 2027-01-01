#version 440
// One piece of a street or a way = 4 columns: a line as wide as it is in metres, but never thinner than `least`, on the same ground as the cells
layout(location=0) in vec4 qt_Vertex; layout(location=1) in vec2 qt_MultiTexCoord0; layout(location=0) out vec4 ink; layout(location=1) out float down;
layout(std140, binding=0) uniform buf { mat4 qt_Matrix; float qt_Opacity; float count; float wide; float mpp; float tilt; float least; vec2 at; vec2 mid; vec4 ends; vec4 tint; };
layout(binding=1) uniform sampler2D data;
vec2 far(vec2 p, out float a) { vec2 g = p - at; float q = g.y * sin(tilt), f = 1500. * mpp, m = f / max(f - q, f * .12); a = (f - q) < f * .15 ? 0. : clamp(1.4 / max(1., (f - q) / f), 0., 1.); return mid + vec2(g.x, g.y * cos(tilt)) * m / mpp; }
void main() {
  float col = floor(qt_MultiTexCoord0.x * (count * 4. - 1.) + .5), k = floor(col / 4.), s = col - k * 4.; float row = qt_MultiTexCoord0.y > .5 ? 1. : -1.;
  ivec2 t = ivec2(int(mod(k, wide)) * 3, int(floor(k / wide))); vec3 a = texelFetch(data, t, 0).rgb * 255., b = texelFetch(data, t + ivec2(1, 0), 0).rgb * 255., d = texelFetch(data, t + ivec2(2, 0), 0).rgb * 255.;
  vec2 p = vec2(a.r * 256. + a.g, a.b * 256. + b.r) - 32768., r = vec2(b.g * 256. + b.b, d.r * 256. + d.g) - 32768.; float x, y; vec2 u = far(p, x), v = far(r, y), w = normalize(v - u + .0001), n = vec2(-w.y, w.x) * max(least, d.b / mpp * .5);
  vec2 z = s < 1.5 ? u : v; if (s > .5 && s < 2.5) z += n * row; ink = tint * (s < 1.5 ? x : y) * qt_Opacity; down = z.y; gl_Position = qt_Matrix * vec4(z, 0., 1.);
}
