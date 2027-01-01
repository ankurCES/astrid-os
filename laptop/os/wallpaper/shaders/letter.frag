#version 440
// The letters themselves, as faint as `much` says, over the color of the ground. On a light ground the same color, deeper
layout(location=0) in vec2 qt_TexCoord0; layout(location=0) out vec4 o;
layout(std140, binding=0) uniform buf { mat4 qt_Matrix; float qt_Opacity; float light; float much; vec2 cells; vec2 size; };
layout(binding=1) uniform sampler2D made; layout(binding=2) uniform sampler2D letters;
void main() {
  vec2 q = qt_TexCoord0 * cells, f = fract(q); vec4 a = texelFetch(made, ivec2(q), 0); int g = int(a.a * 255. + .5); if (g < 1) { o = vec4(0.); return; }
  float ink = textureLod(letters, (vec2(g % 16, g / 16) + f) / vec2(16., 6.), max(0., log2(32. * cells.x / size.x) - .5)).a; float m = max(a.r, max(a.g, a.b)) + .001; vec3 h = a.rgb / m, c = mix(a.rgb, h * h * (.34 + .42 * m), light); ink *= much * qt_Opacity; o = vec4(c * ink, ink);
}
