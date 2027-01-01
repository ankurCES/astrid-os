#version 440
// One pixel here is one letter: the color of what lies in it, and the letter whose ink has the same shape, by 2 x 4 places. Carried over from the engine gen-ascii-game (MIT)
layout(location=0) in vec2 qt_TexCoord0; layout(location=0) out vec4 o;
layout(std140, binding=0) uniform buf { mat4 qt_Matrix; float qt_Opacity; float light; vec2 cells; };
layout(binding=1) uniform sampler2D points; layout(binding=2) uniform sampler2D letters;
void main() {
  ivec2 c = ivec2(qt_TexCoord0 * cells), b = c * ivec2(2, 4); float v[8]; float k[8]; vec3 f = vec3(0.); float w = 0., n = 0., m = 0.;
  for (int i = 0; i < 8; i++) { vec4 p = texelFetch(points, b + ivec2(i % 2, i / 2), 0); float l = dot(p.rgb, vec3(.3, .59, .11)); l = mix(l, 1.12 - l, light); k[i] = p.a; v[i] = l * p.a; f += p.rgb * p.a * (l + .05); w += p.a * (l + .05); n += p.a; m = max(m, v[i]); }
  if (n < .5) { o = vec4(0.); return; }
  float d = clamp(pow(m, .55) * 1.05, 0., 1.), best = 1e9; int g = 0;
  for (int i = 0; i < 8; i++) v[i] = (n < 7.5 ? k[i] * mix(.55, 1., v[i] / m) : pow(v[i] / m, 1.8)) * d;
  for (int i = 0; i < 95; i++) { ivec2 a = ivec2(i % 16, i / 16) * ivec2(2, 4); float e = 0.; for (int j = 0; j < 8; j++) { float q = v[j] - min(1., texelFetch(letters, a + ivec2(j % 2, j / 2), 4).a * 1.9); e += q * q; } if (e < best) { best = e; g = i; } }
  o = vec4(f / w, float(g) / 255.);
}
